"""
Tiny numpy triangle rasterizer for the HUD avatar.

Why this exists
---------------
The old avatar painted ~1000 flat-shaded triangles with QPainter, one Python call
each. That is fine for a wireframe hologram and hopeless for a *smooth, per-pixel
lit* head, which needs tens of thousands of facets and a lighting calculation per
pixel. Here the per-triangle Python loop is replaced by a handful of large numpy
operations, so the cost scales with array size instead of with interpreter calls,
and there is still no GPU, no OpenGL and no new dependency — numpy only.

Pipeline (all vectorised)
-------------------------
  1. project vertices, cull back-facing / off-screen / sub-pixel triangles;
  2. bucket the survivors by bounding-box size and test a small fixed pixel
     block per triangle (so a 4 px triangle never pays for a 40 px one);
  3. resolve visibility with a depth sort + "last write wins" scatter;
  4. hand back, per visible pixel, the triangle id and perspective-correct
     barycentric weights — attribute interpolation and shading happen later,
     on the *visible* pixels only (a deferred / visibility-buffer renderer).

Screen convention: pixel (i, j) is sampled at coordinate (i, j); x right, y down.
Depth is stored as 1/w (w = camera distance), which is affine in screen space,
so it interpolates exactly and a larger value is nearer.
"""

from __future__ import annotations

import numpy as np

CAM_D = 4.6          # perspective camera distance, in head-half-heights

# Bounding-box edge lengths a triangle can fall into. Anything bigger than the
# last class is rasterised with a block sized to that one triangle.
_CLASSES = (2, 3, 4, 6, 8, 12, 16, 24, 32, 48, 64)
_MAX_CANDIDATES = 1_600_000      # pixel tests per numpy batch (bounds peak memory)
_EPS = 1e-4


def _selfcheck_last_write_wins() -> bool:
    """The z-resolve below relies on repeated-index assignment keeping the *last*
    value. NumPy has behaved this way for 1-D integer indices for as long as the
    trick has been in use, but the docs do not promise it, so check once."""
    a = np.full(4, -1, dtype=np.int64)
    a[np.array([3, 1, 3, 3, 1, 0])] = np.arange(6)
    return a.tolist() == [5, 4, -1, 3]


_LAST_WINS = _selfcheck_last_write_wins()


def project(P: np.ndarray, cx: float, cy: float, r: float):
    """Perspective-project head-local points. Returns (xs, ys, 1/w)."""
    w = CAM_D - P[:, 2]
    np.maximum(w, 0.35, out=w)
    k = (CAM_D / w) * r
    return cx + P[:, 0] * k, cy - P[:, 1] * k, 1.0 / w


def rasterize(xs: np.ndarray, ys: np.ndarray, iw: np.ndarray, faces: np.ndarray,
              W: int, H: int, zcache: np.ndarray | None = None,
              cull: bool = True):
    """Rasterise triangles into a visibility buffer.

    Returns a dict with, for every *visible* pixel:
        pix   flat pixel index (y * W + x), sorted ascending
        tri   index into `faces`
        b0,b1,b2   perspective-correct barycentric weights
        iw    1/w at the pixel (larger = nearer)
    `zcache` (optional, flat W*H of 1/w) is an already-rendered layer; only
    fragments nearer than it survive.
    """
    f0, f1, f2 = faces[:, 0], faces[:, 1], faces[:, 2]
    x0, y0, x1, y1, x2, y2 = xs[f0], ys[f0], xs[f1], ys[f1], xs[f2], ys[f2]

    det = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
    # Outward-facing triangles wind counter-clockwise in head space, which the
    # y-down screen flips: they come out with det < 0.
    ok = (det < -0.02) if cull else (np.abs(det) > 0.02)       # sub-pixel slivers cannot cover a pixel centre

    ix0 = np.ceil(np.minimum(np.minimum(x0, x1), x2)).astype(np.int32)
    ix1 = np.floor(np.maximum(np.maximum(x0, x1), x2)).astype(np.int32)
    iy0 = np.ceil(np.minimum(np.minimum(y0, y1), y2)).astype(np.int32)
    iy1 = np.floor(np.maximum(np.maximum(y0, y1), y2)).astype(np.int32)
    ok &= (ix1 >= ix0) & (iy1 >= iy0) & (ix1 >= 0) & (ix0 < W) & (iy1 >= 0) & (iy0 < H)
    sel = np.flatnonzero(ok)
    empty = {"pix": np.empty(0, np.int64), "tri": np.empty(0, np.int64),
             "b0": np.empty(0, np.float32), "b1": np.empty(0, np.float32),
             "b2": np.empty(0, np.float32), "iw": np.empty(0, np.float32)}
    if sel.size == 0:
        return empty

    x0, y0, x1, y1, x2, y2 = (a[sel].astype(np.float64) for a in (x0, y0, x1, y1, x2, y2))
    det = det[sel].astype(np.float64)
    ix0, ix1, iy0, iy1 = ix0[sel], ix1[sel], iy0[sel], iy1[sel]
    iwa, iwb, iwc = iw[f0[sel]], iw[f1[sel]], iw[f2[sel]]

    # Barycentric weights are affine in screen space: l = base + a*i + b*j.
    a0 = (y1 - y2) / det
    c0 = (x2 - x1) / det
    a1 = (y2 - y0) / det
    c1 = (x0 - x2) / det
    # the per-triangle set-up stays float64; the (n, K, K) candidate tests below run in float32,
    # which halves memory traffic — they only need ~1e-4 of barycentric precision.
    base0 = (a0 * (ix0 - x2) + c0 * (iy0 - y2)).astype(np.float32)
    base1 = (a1 * (ix0 - x2) + c1 * (iy0 - y2)).astype(np.float32)
    a0, c0, a1, c1 = (v.astype(np.float32) for v in (a0, c0, a1, c1))

    size = np.maximum(ix1 - ix0, iy1 - iy0) + 1
    cls = np.searchsorted(np.asarray(_CLASSES), size)         # == len(_CLASSES) -> huge

    out_pix, out_tri, out_l0, out_l1, out_iw = [], [], [], [], []

    def do_block(idx: np.ndarray, K: int) -> None:
        if idx.size == 0:
            return
        step = max(1, _MAX_CANDIDATES // (K * K))
        r = np.arange(K, dtype=np.float32)
        for s in range(0, idx.size, step):
            t = idx[s:s + step]
            # (n,1,1) + (n,K,1) + (n,1,K) -> (n,K,K) with two big ops per lambda
            l0 = (base0[t][:, None, None] + (c0[t][:, None] * r[None, :])[:, :, None]) \
                 + (a0[t][:, None] * r[None, :])[:, None, :]
            l1 = (base1[t][:, None, None] + (c1[t][:, None] * r[None, :])[:, :, None]) \
                 + (a1[t][:, None] * r[None, :])[:, None, :]
            inside = (l0 >= -_EPS) & (l1 >= -_EPS) & ((l0 + l1) <= 1.0 + _EPS)
            hit = np.flatnonzero(inside)
            if hit.size == 0:
                continue
            ti = hit // (K * K)
            rem = hit - ti * (K * K)
            jj = rem // K
            ii = rem - jj * K
            tt = t[ti]
            px = ix0[tt] + ii
            py = iy0[tt] + jj
            inb = (px >= 0) & (px < W) & (py >= 0) & (py < H)
            if not inb.all():
                hit, tt, px, py = hit[inb], tt[inb], px[inb], py[inb]
            fl0 = l0.reshape(-1)[hit]
            fl1 = l1.reshape(-1)[hit]
            fl2 = 1.0 - fl0 - fl1
            fiw = fl0 * iwa[tt] + fl1 * iwb[tt] + fl2 * iwc[tt]
            out_pix.append(py.astype(np.int64) * W + px)
            out_tri.append(tt)
            out_l0.append(fl0.astype(np.float32))
            out_l1.append(fl1.astype(np.float32))
            out_iw.append(fiw.astype(np.float32))

    for ci, K in enumerate(_CLASSES):
        do_block(np.flatnonzero(cls == ci), K)
    big = np.flatnonzero(cls == len(_CLASSES))
    for t in big:                                              # rare: huge triangles
        do_block(np.array([t]), int(size[t]))

    if not out_pix:
        return empty
    pix = np.concatenate(out_pix)
    tri = np.concatenate(out_tri)
    l0 = np.concatenate(out_l0)
    l1 = np.concatenate(out_l1)
    fiw = np.concatenate(out_iw)

    if zcache is not None:
        keep = fiw > zcache[pix]
        pix, tri, l0, l1, fiw = pix[keep], tri[keep], l0[keep], l1[keep], fiw[keep]
        if pix.size == 0:
            return empty

    # ── visibility: draw far fragments first, nearest write wins ─────────────
    order = np.argsort(fiw, kind="stable")
    if _LAST_WINS:
        win = np.full(W * H, -1, dtype=np.int64)
        win[pix[order]] = order
        vis_pix = np.flatnonzero(win >= 0)
        frag = win[vis_pix]
    else:                                                      # paranoid fallback
        po = pix[order]
        last = np.r_[po[1:] != po[:-1], True]
        frag = order[last]
        vis_pix = po[last]

    l0, l1, tri, fiw = l0[frag], l1[frag], tri[frag], fiw[frag]
    l2 = 1.0 - l0 - l1
    # perspective-correct weights
    tt = sel[tri]
    wa = l0 * iw[f0[tt]]
    wb = l1 * iw[f1[tt]]
    wc = l2 * iw[f2[tt]]
    tot = np.maximum(wa + wb + wc, 1e-12)
    return {"pix": vis_pix, "tri": tt,
            "b0": (wa / tot).astype(np.float32),
            "b1": (wb / tot).astype(np.float32),
            "b2": (wc / tot).astype(np.float32),
            "iw": fiw}


def interpolate(attr: np.ndarray, faces: np.ndarray, vb: dict) -> np.ndarray:
    """Interpolate a per-vertex attribute (V, C) at every visible pixel -> (N, C)."""
    t = vb["tri"]
    A = attr[faces[t, 0]]
    B = attr[faces[t, 1]]
    C = attr[faces[t, 2]]
    return A * vb["b0"][:, None] + B * vb["b1"][:, None] + C * vb["b2"][:, None]
