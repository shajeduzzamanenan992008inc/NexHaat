"""
Software renderer for the ultra avatar — numpy only, no Qt in this file.

It turns the posed head into an RGBA image: a deferred, per-pixel-lit render with
studio-style metal reflections, panel seams and light strips read from a baked
texture, animated glowing eyes, a speaking mouth, coloured bounce light from the
android's own lamps, and a soft bloom. `HoloAvatar` (avatar.py) wraps the result in a
QImage; `tools/render_preview.py` writes it to a PNG — the same code path, so the
preview shows what the HUD shows.

Layers
------
static   chest / shoulders / lower neck. Rasterised and lit ONCE per (size, theme),
         then kept as a finished 8-bit image plus its depth buffer.
dynamic  head, ear cups, upper neck. Re-posed, rasterised against the cached depth
         and shaded every frame; only these pixels are touched on the cached image.

What `render()` returns
-----------------------
    body        uint8 (H, W, 4)   premultiplied RGBA of the finished figure, no halo
    glow        float32 (h, w, 3) bloom of the animated lights, at 1/4 resolution
    glow_static float32 (h, w, 3) bloom of the chest lamps (cached; scale by `pulse`)
Glow is *added* on top of the HUD (Qt: CompositionMode_Plus), so it can bleed past the
silhouette like real light does. `flatten()` does the same in numpy for previews.

Colour model: linear light inside, a soft filmic shoulder + gamma on the way out.
"""

from __future__ import annotations

import math
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np

try:                                    # inside the app: core.avatar_*
    from .avatar_mesh import UltraHead
    from .avatar_raster import CAM_D, project, rasterize
except ImportError:                     # flat import (tools/, tests)
    from avatar_mesh import UltraHead
    from avatar_raster import CAM_D, project, rasterize

GLOW_DOWN = 4            # glow is computed at 1/GLOW_DOWN resolution


# ── small helpers ─────────────────────────────────────────────────────────────

def _ss(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _mix(a, b, t):
    return a + (b - a) * t


def _tonemap(c):
    """linear -> display (0..1): gentle shoulder, then gamma 2."""
    c = c / (1.0 + 0.18 * c)
    np.clip(c, 0.0, 1.0, out=c)
    return np.sqrt(c, out=c)


def _box(a, k):
    """Separable box blur of width 2k+1 over axes 0 and 1 (edge-clamped), via cumsum."""
    for ax in (0, 1):
        pad = [(0, 0)] * a.ndim
        pad[ax] = (k + 1, k)
        ap = np.pad(a, pad, mode="edge")
        cs = np.cumsum(ap, axis=ax, dtype=np.float32)
        hi = [slice(None)] * a.ndim
        lo = [slice(None)] * a.ndim
        hi[ax] = slice(2 * k + 1, None)
        lo[ax] = slice(0, a.shape[ax])
        a = (cs[tuple(hi)] - cs[tuple(lo)]) * (1.0 / (2 * k + 1))
    return a


# ── studio environment, baked into three small lookup tables ("matcaps") ──────

def _env_lights(primary):
    """(direction, rgb, intensity, cos_inner, cos_outer) — a soft studio rig."""
    pr = np.asarray(primary, np.float32)
    rim = 0.35 * np.ones(3, np.float32) + 0.65 * pr
    L = [
        ((-0.52, 0.60, 0.60), (0.90, 0.95, 1.00), 4.2, 0.975, 0.860),   # key softbox, upper left
        ((0.04, 0.97, 0.24), (0.80, 0.90, 1.00), 2.4, 0.965, 0.800),    # big overhead box: lights dome & shoulders
        ((0.80, 0.14, 0.58), (0.60, 0.74, 1.00), 0.55, 0.950, 0.700),   # cool fill, right
        ((-0.30, 0.52, 0.80), (1.00, 1.00, 1.00), 7.0, 0.9990, 0.9930), # tiny hot spot (nose tip, lips)
        ((0.34, 0.42, 0.84), (0.85, 0.92, 1.00), 4.0, 0.9985, 0.9920),  # second glint
        ((-0.92, 0.22, -0.30), tuple(rim), 1.1, 0.975, 0.860),          # rim L
        ((0.92, 0.22, -0.30), tuple(rim), 1.1, 0.975, 0.860),           # rim R
        ((0.00, -0.55, 0.83), (0.80, 0.78, 0.76), 0.35, 0.920, 0.550),  # low bounce
    ]
    return [(np.array(d, np.float32) / np.linalg.norm(d), np.array(c, np.float32), i, ci, co)
            for d, c, i, ci, co in L]


def _env(r, primary):
    """Radiance arriving from direction r (..., 3): dark studio, a few bright softboxes."""
    ry = r[..., 1]
    top = np.array([0.130, 0.185, 0.290], np.float32)
    mid = np.array([0.024, 0.038, 0.072], np.float32)
    bot = np.array([0.008, 0.010, 0.016], np.float32)
    t1 = _ss(-1.0, 0.10, ry)[..., None]
    t2 = _ss(0.05, 1.0, ry)[..., None]
    c = _mix(_mix(bot, mid, t1), top, t2)
    c = c * (1.0 - 0.55 * np.exp(-(ry / 0.16) ** 2))[..., None]        # dark horizon line
    for d, col, inten, ci, co in _env_lights(primary):
        dd = (r * d).sum(-1)
        c = c + (col * inten) * _ss(co, ci, dd)[..., None]
    return c


def make_matcaps(primary, size=192):
    """(size, size, 9) float32: [0:3] mirror reflection, [3:6] blurred reflection (satin), [6:9] diffuse."""
    u = (np.arange(size, dtype=np.float32) + 0.5) / size * 2.0 - 1.0
    X, Y = np.meshgrid(u, -u)
    r2 = np.minimum(X * X + Y * Y, 0.9999)
    nz = np.sqrt(1.0 - r2)
    n = np.stack([X, Y, nz], axis=-1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    rf = np.stack([2 * n[..., 2] * n[..., 0], 2 * n[..., 2] * n[..., 1], 2 * n[..., 2] ** 2 - 1.0], axis=-1)
    spec = _env(rf, primary)
    sky = _mix(np.array([0.012, 0.015, 0.022], np.float32), np.array([0.075, 0.095, 0.130], np.float32),
               (n[..., 1:2] * 0.5 + 0.5))
    dif = sky.copy()
    for d, col, inten, ci, co in _env_lights(primary):
        # irradiance scales with the light's solid angle, so tiny hot spots add ~nothing
        dif = dif + col * (0.55 * inten * (1.0 - co)) * np.clip((n * d).sum(-1), 0.0, 1.0)[..., None]
    rough = _box(_box(spec, 9), 9)
    return np.concatenate([spec, rough, dif], axis=-1).astype(np.float32)


def _lookup(mc, nx, ny):
    S = mc.shape[0]
    fx = np.clip((nx * 0.5 + 0.5) * (S - 1), 0.0, S - 1.001)
    fy = np.clip((0.5 - ny * 0.5) * (S - 1), 0.0, S - 1.001)
    ix = fx.astype(np.int32)
    iy = fy.astype(np.int32)
    tx = (fx - ix)[:, None]
    ty = (fy - iy)[:, None]
    c00 = mc[iy, ix]
    c10 = mc[iy, ix + 1]
    c01 = mc[iy + 1, ix]
    c11 = mc[iy + 1, ix + 1]
    c10 -= c00
    c11 -= c01
    c10 *= tx
    c11 *= tx
    c00 += c10
    c01 += c11
    c01 -= c00
    c01 *= ty
    c00 += c01
    return c00


def _tex(tex, box, u, v, bilinear=True):
    x0, x1, y0, y1, res = box
    H, W = tex.shape[:2]
    fx = np.clip((u - x0) / res, 0.0, W - 1.001)
    fy = np.clip((y1 - v) / res, 0.0, H - 1.001)
    if not bilinear:                       # a pixel covers >= a texel: nearest is indistinguishable and 4x cheaper
        return tex[(fy + 0.5).astype(np.int32), (fx + 0.5).astype(np.int32)]
    ix = fx.astype(np.int32)
    iy = fy.astype(np.int32)
    tx = (fx - ix)[:, None]
    ty = (fy - iy)[:, None]
    c00 = tex[iy, ix]
    c10 = tex[iy, ix + 1]
    c01 = tex[iy + 1, ix]
    c11 = tex[iy + 1, ix + 1]
    c10 -= c00
    c11 -= c01
    c10 *= tx
    c11 *= tx
    c00 += c10
    c01 += c11
    c01 -= c00
    c01 *= ty
    c00 += c01
    return c00


# ── look & frame state ────────────────────────────────────────────────────────

class Look:
    """Theme colours (0..1 RGB)."""
    def __init__(self, primary=(0.0, 0.85, 1.0), accent=None):
        self.primary = tuple(float(c) for c in primary)
        self.accent = tuple(float(c) for c in (accent if accent is not None else primary))

    def key(self):
        return tuple(round(c, 3) for c in self.primary)


class FrameState:
    __slots__ = ("yaw", "pitch", "mouth", "wide", "brow", "blink", "lids", "gaze", "amp", "scan", "t")

    def __init__(self, yaw=0.0, pitch=0.0, mouth=0.0, wide=0.0, brow=0.0, blink=0.0, lids=1.0,
                 gaze=(0.0, 0.0), amp=0.0, scan=-9.0, t=0.0):
        self.yaw, self.pitch, self.mouth, self.wide, self.brow = yaw, pitch, mouth, wide, brow
        self.blink, self.lids, self.gaze, self.amp, self.scan, self.t = blink, lids, gaze, amp, scan, t


Frame = FrameState        # short alias used by the preview tools


class Result:
    __slots__ = ("body", "glow", "glow_static", "pulse", "down")

    def __init__(self, body, glow, glow_static, pulse):
        self.body, self.glow, self.glow_static, self.pulse, self.down = body, glow, glow_static, pulse, GLOW_DOWN


_UPSAMPLE_GRIDS: dict = {}


def _upsample_grids(h, w, H, W, f):
    """Cached sample positions for :func:`_upsample`.

    The glow buffer and the output size are stable for a whole session, so the
    floor/clip/astype work is done once instead of on every frame.
    """
    key = (h, w, H, W, round(float(f), 6))
    grid = _UPSAMPLE_GRIDS.get(key)
    if grid is not None:
        return grid
    yi = (np.arange(H) + 0.5) / f - 0.5
    xi = (np.arange(W) + 0.5) / f - 0.5
    y0 = np.clip(np.floor(yi).astype(np.int32), 0, h - 1)
    y1 = np.clip(y0 + 1, 0, h - 1)
    x0 = np.clip(np.floor(xi).astype(np.int32), 0, w - 1)
    x1 = np.clip(x0 + 1, 0, w - 1)
    ty = np.clip(yi - y0, 0, 1).astype(np.float32)[:, None, None]
    tx = np.clip(xi - x0, 0, 1).astype(np.float32)[None, :, None]
    grid = (y0, y1, x0, x1, ty, tx)
    _UPSAMPLE_GRIDS[key] = grid
    return grid


def _upsample(g, H, W, f=GLOW_DOWN):
    """Bilinear up-sample of a (h, w, 3) low-res image to (H, W, 3).

    Bilinear interpolation is separable, so the horizontal blend runs on the
    low-resolution rows first and only the two vertical gathers produce the
    full-size image. That is four full-size gathers fewer than sampling each
    corner of the source cell, and the arithmetic is identical.
    """
    h, w = g.shape[:2]
    y0, y1, x0, x1, ty, tx = _upsample_grids(h, w, H, W, f)
    tmp = g[:, x0] * (1.0 - tx) + g[:, x1] * tx
    return tmp[y0] * (1.0 - ty) + tmp[y1] * ty


def flatten(res: Result, background=None):
    """numpy equivalent of what the HUD does with Qt: body over background, glow added."""
    body = res.body
    H, W = body.shape[:2]
    a = body[..., 3:4].astype(np.float32) / 255.0
    rgb = body[..., :3].astype(np.float32) / 255.0
    bg = np.zeros((H, W, 3), np.float32) if background is None else background
    out = rgb + bg * (1.0 - a)
    for g, k in ((res.glow, 1.0), (res.glow_static, res.pulse)):
        if g is not None:
            out = out + _upsample(g, H, W) * k
    return np.clip(out, 0.0, 1.0)


# ── the renderer ──────────────────────────────────────────────────────────────

class Renderer:
    EYE_A = 0.168            # eye half-width (head units)
    EYE_UP = 0.096           # upper-lid height at full open
    EYE_LO = 0.064
    EYE_TILT = 0.15          # outer corner raised, radians
    IRIS = 0.088

    def __init__(self, head: UltraHead | None = None, bust: bool = True, threads: int | None = None):
        self.head = head or UltraHead()
        self.bust = bust
        self.look = Look()
        self._mc = None
        self._mc_key = None
        self._static_cache: dict = {}
        nt = threads if threads is not None else min(4, os.cpu_count() or 1)
        self.threads = max(1, nt)
        self._pool = ThreadPoolExecutor(self.threads) if self.threads > 1 else None
        h = self.head
        # per-vertex attributes: [N(3) | p0(3) | n0(3) | ao]
        self._A = np.empty((h.n_head, 10), np.float32)
        self._A[:, 3:6] = h.v0
        self._A[:, 6:9] = h.n0
        self._A[:, 9] = h.ao
        self._Ab = np.empty((len(h.v0_b), 10), np.float32)
        self._Ab[:, 0:3] = h.n0_b
        self._Ab[:, 3:6] = h.v0_b
        self._Ab[:, 6:9] = h.n0_b
        self._Ab[:, 9] = h.ao_b
        self.last_ms: dict = {}

    # ------------------------------------------------------------------ setup
    def set_look(self, look: Look):
        if self._mc_key != look.key():
            self._mc = make_matcaps(look.primary)
            self._mc_key = look.key()
            self._static_cache.clear()
        self.look = look

    # ---------------------------------------------------------------- shading
    def _shade(self, vb, A, faces, W, cx, cy, r, fr, dynamic, vscr=None):
        """Shade every visible pixel. Returns (colour (n,3) linear incl. emission, emission (n,3))."""
        n_px = vb["pix"].size
        if n_px == 0:
            z = np.zeros((0, 3), np.float32)
            return z, z
        if self._pool is None or n_px < 8000:
            return self._shade_chunk(vb, slice(0, n_px), A, faces, W, cx, cy, r, fr, dynamic, vscr)
        bounds = np.linspace(0, n_px, self.threads + 1).astype(int)
        futs = [self._pool.submit(self._shade_chunk, vb, slice(int(a), int(b)), A, faces, W, cx, cy, r, fr, dynamic, vscr)
                for a, b in zip(bounds[:-1], bounds[1:])]
        parts = [f.result() for f in futs]
        return np.concatenate([p[0] for p in parts]), np.concatenate([p[1] for p in parts])

    def _shade_chunk(self, vb, sl, A, faces, W, cx, cy, r, fr, dynamic, vscr):
        pix = vb["pix"][sl]
        t = vb["tri"][sl]
        a, b, c = faces[t, 0], faces[t, 1], faces[t, 2]
        att = (A[a] * vb["b0"][sl, None] + A[b] * vb["b1"][sl, None] + A[c] * vb["b2"][sl, None])

        n = att[:, 0:3]
        n /= np.maximum(np.sqrt((n * n).sum(1, keepdims=True)), 1e-9)
        p0 = att[:, 3:6]
        n0 = att[:, 6:9]
        ao = att[:, 9]
        px = (pix % W).astype(np.float32)
        py = (pix // W).astype(np.float32)
        w = 1.0 / vb["iw"][sl]
        kx = w * (1.0 / (CAM_D * r))
        X = (px - cx) * kx
        Y = -(py - cy) * kx
        Z = CAM_D - w

        prim = np.asarray(self.look.primary, np.float32)
        acc = np.asarray(self.look.accent, np.float32)
        pulse = 0.78 + 0.45 * fr.amp

        # ---- texture: front (x,y) for everything, side (z,y) only where the surface faces sideways
        wf = np.clip(n0[:, 2] + 0.25, 0.0, 1.25)
        ws = np.clip(np.abs(n0[:, 0]) - 0.45, 0.0, 1.0) ** 1.5 * 6.0
        bil = (1.0 / r) < 0.8 * self.head.texF_box[4]          # pixel smaller than a texel -> interpolate
        tx = _tex(self.head.texF, self.head.texF_box, p0[:, 0], p0[:, 1], bil)
        tx *= wf[:, None]
        den = wf + 0.004
        iS = np.flatnonzero(ws > 0.01)
        if iS.size:
            tx[iS] += _tex(self.head.texS, self.head.texS_box, p0[iS, 2], p0[iS, 1], bil) * ws[iS, None]
            den[iS] += ws[iS]
        tx += np.array([0.40, 0.0, 0.0, 0.0], np.float32) * 0.004
        tx /= den[:, None]
        tone, groove, glow, core = tx[:, 0], tx[:, 1], tx[:, 2], tx[:, 3]

        # ---- surface lighting ----------------------------------------------------
        m = _lookup(self._mc, n[:, 0], n[:, 1])
        gloss = _ss(0.30, 0.80, tone)[:, None]
        spec = m[:, 3:6] + (m[:, 0:3] - m[:, 3:6]) * gloss
        dif = m[:, 6:9]
        vz = np.sqrt(X * X + Y * Y + w * w)
        ndv = np.clip(n[:, 2] * (w / vz) - n[:, 0] * (X / vz) - n[:, 1] * (Y / vz), 0.0, 1.0)
        fres = (1.0 - ndv) ** 4
        aoc = 0.22 + 0.78 * ao
        refl = 0.012 + 0.988 * tone ** 1.35
        col = dif * (0.34 * tone * aoc)[:, None] + spec * (refl * (0.60 + 0.70 * fres) * aoc)[:, None]
        col *= np.array([0.93, 1.0, 1.10], np.float32)
        col *= (1.0 - 0.96 * groove)[:, None]

        if dynamic and fr.scan > -5.0:                                       # the old holographic scan band
            band = np.exp(-((Y - fr.scan) / 0.10) ** 2) * (0.10 * (0.6 + fr.amp))
            col += (prim * 0.9 + 0.1)[None, :] * (band * tone)[:, None]

        emit = prim[None, :] * (glow * pulse)[:, None] + np.array([0.85, 1.0, 1.0], np.float32) * (core * glow * 0.9 * pulse)[:, None]
        col += emit

        # ---- coloured bounce from the android's own lamps -------------------------------
        for (L, strength, rad) in self._lights(vscr, dynamic):
            self._add_light(col, X, Y, Z, n, px, py, L, strength, rad, prim, tone, aoc, cx, cy, r)

        if dynamic:
            self._eyes(col, emit, p0, px, py, fr, vscr, acc)
            self._mouth(col, emit, px, py, fr, vscr, prim)
        return col, emit

    # ------------------------------------------------------------------ lights
    def _lights(self, vscr, dynamic):
        h = self.head
        if dynamic:
            P = vscr["P"]
            return [(P[h.n_head + h.i_eye[0]], 0.95, 0.78), (P[h.n_head + h.i_eye[1]], 0.95, 0.78),
                    (P[h.n_head + h.i_hex], 0.50, 0.60)]
        return [(np.array([0.0, -2.16, 0.30], np.float32), 0.95, 0.95),
                (np.array([-0.62, -1.95, 0.30], np.float32), 0.60, 0.70),
                (np.array([0.62, -1.95, 0.30], np.float32), 0.60, 0.70)]

    @staticmethod
    def _add_light(col, X, Y, Z, n, px, py, L, strength, rad, prim, tone, aoc, cx, cy, r):
        k = CAM_D / (CAM_D - L[2])
        sx, sy = L[0] * k * r + cx, cy - L[1] * k * r
        rp = rad * r * 1.25
        sel = np.flatnonzero((px > sx - rp) & (px < sx + rp) & (py > sy - rp) & (py < sy + rp))
        if sel.size == 0:
            return
        dx = L[0] - X[sel]
        dy = L[1] - Y[sel]
        dz = (L[2] + 0.06) - Z[sel]
        d2 = dx * dx + dy * dy + dz * dz + 1e-4
        dist = np.sqrt(d2)
        ndl = n[sel, 0] * dx + n[sel, 1] * dy + n[sel, 2] * dz
        lam = np.maximum(ndl, 0.0) / dist
        q = 1.0 / (1.0 + d2 * (1.0 / (rad * rad * 0.18)))
        fall = q * q * np.clip((rad * 1.2 - dist) * (1.0 / (rad * 0.85)), 0.0, 1.0)
        kk = (strength * lam * fall * (0.10 + 0.90 * tone[sel]) * aoc[sel]).astype(np.float32)
        col[sel] += np.outer(kk, prim + 0.04).astype(np.float32)

    # -------------------------------------------------------------------- eyes
    def _eyes(self, col, emit, p0, px, py, fr, vscr, acc):
        h = self.head
        P2 = vscr["xy"]
        open_k = max(0.0, 1.0 - fr.blink) * (0.42 + 0.58 * fr.lids)
        for side_i, (iv, sgn) in enumerate(((h.n_head + h.i_eye[0], -1.0), (h.n_head + h.i_eye[1], 1.0))):
            ex, ey = h.eye_c[side_i, 0], h.eye_c[side_i, 1]
            scx, scy = P2[iv]
            rpx = vscr["k_eye"] * 0.26
            sel = np.flatnonzero((px > scx - rpx) & (px < scx + rpx) & (py > scy - rpx * 0.8) & (py < scy + rpx * 0.8))
            if sel.size == 0:
                continue
            dx = p0[sel, 0] - ex
            dy = p0[sel, 1] - ey
            th = self.EYE_TILT
            ct, st = math.cos(th), math.sin(th)
            u = sgn * dx * ct + dy * st
            v = -sgn * dx * st + dy * ct
            un = np.clip(u / self.EYE_A, -1.0, 1.0)
            lens = np.clip(1.0 - un * un, 0.0, 1.0)
            b_up = self.EYE_UP * open_k * lens ** 0.78
            b_lo = self.EYE_LO * max(open_k, 0.25) * lens ** 0.9
            d_in = np.where(v > 0.0, v - b_up, -v - b_lo)
            d_tip = np.hypot(np.abs(u) - self.EYE_A, v)                       # beyond the corners: distance to the corner
            d = np.where(np.abs(u) > self.EYE_A, d_tip, d_in)
            inside = 1.0 - _ss(-0.0035, 0.0035, d)
            frame = (1.0 - _ss(0.0, 0.016, d)) * (d > -0.0035)               # dark lid line
            col[sel] *= (1.0 - 0.80 * frame)[:, None]
            gx, gy = fr.gaze
            cu = gx * 0.34 * self.EYE_A * sgn
            cv = gy * 0.40 * self.EYE_UP
            rr = np.sqrt(((u - cu) / self.IRIS) ** 2 + ((v - cv) / self.IRIS) ** 2)
            rings = np.clip(0.5 + 0.9 * np.cos(rr * 2.0 * math.pi * 2.2 - fr.t * 0.9), 0.0, 1.0)
            iris = 1.0 - _ss(0.82, 1.0, rr)
            coreg = np.exp(-(rr / 0.34) ** 2)
            lid_shade = 1.0 - 0.50 * _ss(0.30, 1.0, np.clip(v, 0.0, None) / (b_up + 1e-4))
            pulse = 0.82 + 0.40 * fr.amp
            pup = np.exp(-((rr - 0.56) / 0.05) ** 2)                          # thin dark ring round the pupil
            e = (0.22 + 0.95 * iris * (0.16 + 0.84 * rings)) * (1.0 - 0.55 * pup) * lid_shade * inside * pulse
            ecol = (acc[None, :] * (1.35 * e)[:, None]
                    + np.array([0.9, 1.0, 1.0], np.float32)[None, :] * (coreg * inside * 0.80 * pulse)[:, None])
            col[sel] = col[sel] * (1.0 - 0.9 * inside)[:, None] + ecol
            emit[sel] += ecol

    # ------------------------------------------------------------------- mouth
    def _mouth(self, col, emit, px, py, fr, vscr, prim):
        if fr.mouth < 0.025:
            return
        h = self.head
        P2 = vscr["xy"]
        up = P2[h.n_head + h.sl_up.start: h.n_head + h.sl_up.stop]
        lo = P2[h.n_head + h.sl_lo.start: h.n_head + h.sl_lo.stop]
        poly = np.vstack([up, lo[::-1]]).astype(np.float32)
        x0, x1 = poly[:, 0].min() - 2, poly[:, 0].max() + 2
        y0, y1 = poly[:, 1].min() - 2, poly[:, 1].max() + 2
        sel = np.flatnonzero((px > x0) & (px < x1) & (py > y0) & (py < y1))
        if sel.size == 0:
            return
        X = px[sel]
        Y = py[sel]
        inside = np.zeros(sel.size, bool)
        dmin = np.full(sel.size, 1e9, np.float32)
        n = len(poly)
        for i in range(n):
            a, c = poly[i], poly[(i + 1) % n]
            cond = ((a[1] > Y) != (c[1] > Y)) & (X < (c[0] - a[0]) * (Y - a[1]) / (c[1] - a[1] + 1e-9) + a[0])
            inside ^= cond
            ex, ey = c[0] - a[0], c[1] - a[1]
            tt = np.clip(((X - a[0]) * ex + (Y - a[1]) * ey) / (ex * ex + ey * ey + 1e-9), 0, 1)
            dmin = np.minimum(dmin, np.hypot(X - (a[0] + tt * ex), Y - (a[1] + tt * ey)))
        sd = np.where(inside, -dmin, dmin)
        m = 1.0 - _ss(-0.8, 0.8, sd)
        keep = m > 0.01
        s2 = sel[keep]
        m = m[keep]
        if s2.size == 0:
            return
        yy = (py[s2] - y0) / max(y1 - y0, 1.0)
        inner = prim[None, :] * (0.0035 + 0.011 * fr.mouth) * (np.sin(np.pi * np.clip(yy, 0, 1)) ** 0.8)[:, None]
        cav = 0.0012 + inner
        col[s2] = col[s2] * (1.0 - m)[:, None] + cav * m[:, None]
        emit[s2] += inner * m[:, None] * 0.5

    # ------------------------------------------------------------------- glow
    @staticmethod
    def _glow_lowres(pix, emit, W, H, gain=0.50):
        """Scatter emission into a 1/4-res buffer and blur it. Returns display-referred (h, w, 3)."""
        f = GLOW_DOWN
        h4, w4 = H // f, W // f
        if h4 < 4 or w4 < 4 or pix.size == 0:
            return None
        py = pix // W
        px = pix - py * W
        li = np.clip(py // f, 0, h4 - 1) * w4 + np.clip(px // f, 0, w4 - 1)
        s = np.stack([np.bincount(li, weights=emit[:, k], minlength=h4 * w4) for k in range(3)], axis=1)
        s = (s.reshape(h4, w4, 3) * (1.0 / (f * f))).astype(np.float32)
        if s.max() < 1e-4:
            return None
        g1 = _box(_box(s, 2), 2)
        g2 = _box(_box(g1, 4), 4)
        return _tonemap((g1 * 0.85 + g2 * 1.3) * gain)

    # ------------------------------------------------------------ static layer
    def _build_static(self, W, H, cx, cy, r):
        h = self.head
        xs, ys, iw = project(h.v0_b, cx, cy, r)
        vb = rasterize(xs, ys, iw, h.faces_b, W, H)
        fr = FrameState()
        rgb, emit = self._shade(vb, self._Ab, h.faces_b, W, cx, cy, r, fr, False)
        pix = vb["pix"]
        body = np.zeros((H * W, 4), np.uint8)
        body[pix, :3] = (_tonemap(rgb) * 255.0 + 0.5).astype(np.uint8)
        body[pix, 3] = 255
        body = body.reshape(H, W, 4)
        _edge_aa(body, (0, H, 0, W))
        body = body.reshape(-1, 4)
        # premultiply after AA
        a = body[:, 3:4].astype(np.float32) / 255.0
        body[:, :3] = (body[:, :3].astype(np.float32) * a + 0.5).astype(np.uint8)
        zc = np.zeros(H * W, np.float32)
        zc[pix] = vb["iw"]
        return {"body": body.reshape(H, W, 4), "zc": zc, "glow": self._glow_lowres(pix, emit, W, H, gain=0.34)}

    # --------------------------------------------------------------- the frame
    def render(self, fr: FrameState, W: int, H: int, cx: float, cy: float, r: float,
               look: Look | None = None) -> Result:
        import time
        t0 = time.perf_counter()
        if look is not None:
            self.set_look(look)
        h = self.head
        if self.bust:
            key = (W, H, round(cx, 1), round(cy, 1), round(r, 1))
            S = self._static_cache.get(key)
            if S is None:
                if len(self._static_cache) > 3:
                    self._static_cache.pop(next(iter(self._static_cache)))
                S = self._static_cache[key] = self._build_static(W, H, cx, cy, r)
        else:
            S = None
        t1 = time.perf_counter()

        P, N = h.pose(fr.yaw, fr.pitch, fr.mouth, fr.wide, fr.brow)
        xs, ys, iw = project(P, cx, cy, r)
        vb = rasterize(xs, ys, iw, h.faces, W, H, zcache=None if S is None else S["zc"])
        t2 = time.perf_counter()

        self._A[:, 0:3] = N
        vscr = {"P": P, "xy": np.stack([xs, ys], axis=1), "k_eye": (CAM_D / (CAM_D - 0.55)) * r}
        rgb, emit = self._shade(vb, self._A, h.faces, W, cx, cy, r, fr, True, vscr)
        t3 = time.perf_counter()

        pix = vb["pix"]
        body = S["body"].copy() if S is not None else np.zeros((H, W, 4), np.uint8)
        if pix.size:
            flat = body.reshape(-1, 4)
            flat[pix, :3] = (_tonemap(rgb) * 255.0 + 0.5).astype(np.uint8)
            flat[pix, 3] = 255
            y_a, y_b = int(pix.min() // W), int(pix.max() // W) + 1
            xs_ = pix % W
            x_a, x_b = int(xs_.min()), int(xs_.max()) + 1
            _edge_aa(body, (max(y_a - 1, 0), min(y_b + 1, H), max(x_a - 1, 0), min(x_b + 1, W)), premultiply=True,
                     only_pix=pix)
        if not self.bust:                                                    # bust-less: let the neck fade out
            y0 = int(cy + 1.00 * r)
            y1 = min(H, int(cy + 1.40 * r))
            if y1 > y0:
                k = (1.0 - _ss(y0, y1, np.arange(y0, y1, dtype=np.float32)))[:, None, None]
                body[y0:y1] = (body[y0:y1].astype(np.float32) * k).astype(np.uint8)
                body[y1:] = 0
        glow = self._glow_lowres(pix, emit, W, H)
        t4 = time.perf_counter()
        self.last_ms = {"static": (t1 - t0) * 1e3, "raster": (t2 - t1) * 1e3, "shade": (t3 - t2) * 1e3,
                        "composite": (t4 - t3) * 1e3, "total": (t4 - t0) * 1e3, "px": int(pix.size)}
        return Result(body, glow, None if S is None else S["glow"], (0.78 + 0.45 * fr.amp) / 0.78)


def _edge_aa(body, box, premultiply=False, only_pix=None):
    """Soften the silhouette: pixels with transparent neighbours get partial alpha.

    `body` is an (H, W, 4) uint8 image whose alpha is 0 or 255. Only the 1-pixel rim is touched,
    so the cost is proportional to the outline, not to the picture. With `premultiply` the colour
    of the softened pixels is scaled by their new alpha (the dynamic layer is drawn un-premultiplied
    first; the static layer is premultiplied by its caller).
    """
    y0, y1, x0, x1 = box
    a = body[y0:y1, x0:x1, 3] > 0
    pad = np.pad(a, 1).astype(np.uint8)
    nb = (pad[:-2, 1:-1] + pad[2:, 1:-1] + pad[1:-1, :-2] + pad[1:-1, 2:]
          + pad[:-2, :-2] + pad[:-2, 2:] + pad[2:, :-2] + pad[2:, 2:])
    edge = a & (nb < 8)
    if only_pix is not None:
        Wb = body.shape[1]
        m = np.zeros_like(a)
        yy_ = only_pix // Wb - y0
        xx_ = only_pix % Wb - x0
        ok = (yy_ >= 0) & (yy_ < m.shape[0]) & (xx_ >= 0) & (xx_ < m.shape[1])
        m[yy_[ok], xx_[ok]] = True
        edge &= m
    # image borders are not silhouettes
    if y0 == 0:
        edge[0, :] = False
    if x0 == 0:
        edge[:, 0] = False
    if y1 == body.shape[0]:
        edge[-1, :] = False
    if x1 == body.shape[1]:
        edge[:, -1] = False
    ey, ex = np.nonzero(edge)
    if ey.size == 0:
        return
    alpha = (nb[ey, ex].astype(np.float32) + 1.0) / 9.0
    yy, xx = ey + y0, ex + x0
    body[yy, xx, 3] = (alpha * 255.0 + 0.5).astype(np.uint8)
    if premultiply:
        body[yy, xx, :3] = (body[yy, xx, :3].astype(np.float32) * alpha[:, None] + 0.5).astype(np.uint8)
