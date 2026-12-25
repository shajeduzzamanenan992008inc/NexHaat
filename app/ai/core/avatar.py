"""
Holographic AI head for the HUD centre — the thing that used to be a ring stack
with the assistant's name in the middle.

Design notes
------------
* **The face is real human geometry.** `core.avatar_mesh` builds the head around
  MediaPipe's canonical face model, so eyelids, nostrils, lips and cheekbones
  are measured anatomy rather than fitted curves. This renderer's whole job is
  to light it, pose it and animate it.
* **Software rendered, on purpose.** Everything is QPainter, so there is no
  OpenGL context, no shader compile, no GPU driver to disagree with us and no
  new pip dependency. It looks the same on a gaming rig, a 2013 laptop, a VM
  and a remote desktop session.
* **Lip-sync comes from the audio pipeline, not from the avatar.** `main.py`
  already computes a real RMS level off the PCM (`_pcm_level`) for both the mic
  and OMEGA NEXUS PRIME's own output. The avatar just consumes that number, so there is no
  second audio path to fall out of sync. The mouth only tracks the level while
  OMEGA NEXUS PRIME is *speaking* — during listening the same level drives the aura, so the
  head never lip-syncs to the user's voice.

The renderer is theme-agnostic: `paint()` takes its colours as arguments, which
is what lets the HueWheel accent picker retint the avatar for free.
"""
from __future__ import annotations

import math
import random
import time

import numpy as np
from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QImage, QPainter, QRadialGradient
from app.ai.core.avatar_mesh import UltraHead
from app.ai.core.avatar_render import FrameState, Look, Renderer, flatten

# How much of the figure the software renderer rasterises, in head-half-heights
# around the head centre. The bust reaches y = -2.86 head-half-heights, the crown
# y = +1.0, and the bloom needs room past the silhouette.
_VIEW_W = 3.2
_VIEW_H = 4.2
_HEAD_UP = 1.15          # crown margin above the head centre, in head-half-heights
# Render scale per quality level, as a fraction of the layout size. Level 3 is
# the full-resolution figure; lower levels trade pixels for frame time and are
# drawn scaled up, which is invisible at HUD size.
LEVEL_SCALE = (0.30, 0.45, 0.60, 0.80)
# Mouth timing, as time constants in seconds rather than per-frame fractions.
# A fixed per-frame lerp silently changes speed with the frame rate: the HUD
# runs at 60 Hz here, throttles its paint to 30, and drops to 20 when idle, so
# the same constant meant three different mouths. These do not.
#
# Shutting is the fastest of the three, and it is measured rather than chosen.
# A short closure occupies a single 20 ms schedule frame, so the mouth has one
# step to reach it: at 20 ms the jaw got a third of the way and the closure
# vanished, at 12 ms it arrives, and going below that changes nothing because
# the analysis window is then the limit, not the smoothing. Halving it doubled
# the closures the mouth visibly makes across a test paragraph, 5 of 21 to 10,
# with no loss of opening on the vowels. Only the return to rest, once talking
# has actually stopped, is leisurely.
_TAU_OPEN = 0.022     # jaw dropping toward a vowel
_TAU_SHUT = 0.012     # lips closing on a consonant, mid-word
_TAU_REST = 0.055     # settling back to rest after speech ends
_TAU_SHAPE = 0.018    # viseme openness following the schedule
# Only the microphone path needs a level floor: it has one coarse RMS and no way
# to tell speech from room tone. OMEGA NEXUS PRIME's own voice arrives as a per-20 ms
# schedule whose silences are already silent, so it needs no floor and must not
# have one — a floor there swallows the gaps between words.
_MIC_FLOOR = 0.14
# How far below this voice's own loud level counts as a closure: -20 dB, which
# is what a stop consonant actually drops to. Expressed as a ratio so it holds
# at any speaker volume.
_CLOSE_FRAC = 0.10
def _rate(dt: float, tau: float) -> float:
    """Per-frame lerp factor for an exponential approach with time constant
    `tau`. Frame-rate independent: the motion takes the same wall-clock time at
    20, 30 or 60 fps, and a long frame catches up instead of stalling."""
    return 1.0 - math.exp(-dt / tau)
def _c(col: QColor, a: float) -> QColor:
    """Copy of `col` at alpha `a` (0-255, clamped)."""
    q = QColor(col)
    q.setAlpha(int(max(0.0, min(255.0, a))))
    return q
def _blend(bg: QColor, col: QColor, a: float) -> QColor:
    """`col` at alpha `a` pre-mixed onto `bg`, returned fully **opaque**.
    Qt's raster engine has a fast path for opaque antialiased lines and a much
    slower blended path for everything else — measured at 1.0 ms versus 2.9 ms
    for the same 780 lines. The HUD paints a flat background behind the avatar,
    so mixing the alpha in by hand is visually equivalent and three times cheaper.
    """
    f = max(0.0, min(1.0, a / 255.0))
    return QColor(int(bg.red() + (col.red() - bg.red()) * f),
                  int(bg.green() + (col.green() - bg.green()) * f),
                  int(bg.blue() + (col.blue() - bg.blue()) * f))
class HoloAvatar:
    """Animated holographic head. One instance per HUD canvas.

    Lifecycle:
        av = HoloAvatar()
        av.step(dt, amp, speaking=..., muted=...)          # once per tick
        av.paint(painter, cx, cy, r, primary, accent, bg)  # once per frame

    The pose and animation live here; the pixels come from
    `core.avatar_render.Renderer` (numpy, no Qt), which this class wraps in a
    QImage. `snapshot()` is the same render without Qt, for previews and tests.
    """
    # Highest quality level: the "auto" cap, and the last entry of LEVEL_SCALE.
    LEVEL_MAX = len(LEVEL_SCALE) - 1
    # Per-frame paint budget in milliseconds; "auto" quality steps toward it.
    FRAME_BUDGET_MS = 5.0

    def __init__(self, bust: bool = True, threads: int = 1, quality: int | str | None = None) -> None:
        self._head = UltraHead()
        self._bust = bool(bust)
        self._threads = max(1, int(threads or 1))
        self._renderer = Renderer(head=self._head, bust=self._bust, threads=self._threads)
        # Crown to the bottom of the neck, in head-half-heights: the HUD sizes the
        # head to the room it has with this.
        self.SPAN = 3.3 if self._bust else 2.4
        # A QRectF the figure is clipped to, or None to use the whole canvas.
        self.clip_rect: QRectF | None = None
        # Pinned quality never moves; "auto" (or None) tracks FRAME_BUDGET_MS.
        self._pinned = quality if isinstance(quality, int) else None
        self._level = max(0, min(self.LEVEL_MAX,
                                 self._pinned if self._pinned is not None else 2))
        self.stats = {"level": self._level, "scale": LEVEL_SCALE[self._level]}
        self._look_obj: Look | None = None
        self._look_key: tuple = ()
        self._t = 0.0
        self._paint_args: tuple = ()
        self._sway = 0.0           # integrated sway phase — see step()
        self._yaw = 0.0
        self._pitch = 0.0
        self._mouth = 0.0          # 0..1 smoothed jaw opening
        self._glow = 0.0           # 0..1 smoothed overall energy
        self._scan = -1.6          # vertical position of the energy sweep
        self._blink = 0.0          # 0 = open, 1 = shut
        self._blink_at = 3.0
        # ── expression ──────────────────────────────────────────────────────────
        # Speech is not just a moving jaw. Brows ride the loudness envelope,
        # eyes widen with the brows, and the gaze flicks between fixation
        # points — those three are what make it read as talking rather than as
        # a puppet chewing.
        self._amp_slow = 0.0
        self._expr = 0.0
        self._expr_tgt = 0.0
        self._expr_at = 0.0
        self._brow = 0.0           # smoothed brow lift, -0.4 .. 1.2
        self._emph = 0.0           # syllable emphasis, drives the head nod
        self._gaze = [0.0, 0.0]
        self._gaze_tgt = [0.0, 0.0]
        self._gaze_at = 0.0
        # ── state expression ───────────────────────────────────────────────────────
        # The face is the fastest status indicator in the app: you read a gaze
        # before you read a word. Saccades orbit a bias that the assistant's
        # state moves — eyes off to the side while it thinks, back on you while
        # it listens, lids low while it sleeps.
        self._gaze_bias = [0.0, 0.0]
        self._bias_tgt = [0.0, 0.0]
        self._bias_at = 0.0
        self._lids = 1.0           # 1 = wide, 0 = shut; low while asleep
        self._brow_bias = 0.0      # concentration pulls the brows down
        self._glance = None        # (dx, dy, until_t) — a deliberate look
        # ── viseme ────────────────────────────────────────────────────────────
        # Loudness alone only answers "how far open", which is why an RMS-driven
        # mouth flaps rather than speaks. These two carry the *shape*: how open
        # the jaw is for this sound, and whether the lips are spread (/i/) or
        # rounded (/u/). They come from a formant read of the audio actually
        # being played — see `_pcm_visemes` in main.py.
        self._v_open = 1.0
        self._v_wide = 0.0
        self._wide = 0.0           # smoothed lip spread, -1 round .. +1 spread
        self._v_peak = 0.18        # running estimate of this voice's loud level

    # ── animation ───────────────────────────────────────────────────────────
    def _mouth_step(self, dt: float, amp: float, live: bool,
                    v_open: float | None, v_level: float | None) -> None:
        """One increment of the jaw. Called once per viseme frame while OMEGA NEXUS PRIME
        speaks, once per rendered frame otherwise."""
        if v_open is None:
            shape = 1.0
        else:
            self._v_open += (v_open - self._v_open) * _rate(dt, _TAU_SHAPE)
            shape = self._v_open
        if v_level is None:
            gated = max(0.0, (amp - _MIC_FLOOR) / (1.0 - _MIC_FLOOR))
            drive = (gated ** 0.6) * (shape ** 0.75)
        else:
            # Speech RMS spends most of its time well below full scale, so the
            # raw value alone would only ever half-open the jaw. Normalise it
            # against a running estimate of this voice's own loud level rather
            # than a constant: it then reads the same whether the user has the
            # volume low or the model happens to be speaking softly.
            self._v_peak = max(v_level, self._v_peak - dt * 0.55)
            ref = max(0.18, self._v_peak)
            # The floor is a fraction of this voice's own loud level, not a
            # fixed number, so it means the same thing at any volume and in any
            # language. A stop consonant drops 20 dB or more below the vowels
            # around it, which is this ratio — so a real closure lands at
            # exactly zero rather than at some small positive value the curve
            # would otherwise lift back up. That lift is what kept the mouth
            # from ever quite shutting between words.
            q = (v_level - _CLOSE_FRAC * ref) / (ref * (1.0 - _CLOSE_FRAC))
            drive = max(0.0, min(1.0, q)) ** 0.85 * (shape ** 0.75)
        target = min(1.0, drive) if live else 0.0
        if target > self._mouth:
            tau = _TAU_OPEN
        elif live:
            tau = _TAU_SHUT      # mid-word: a consonant, and it must shut now
        else:
            tau = _TAU_REST      # speech is over; settle, don't snap
        self._mouth += (target - self._mouth) * _rate(dt, tau)
        if self._mouth < 0.002:
            self._mouth = 0.0
    def step(self, dt: float, amp: float, speaking: bool = False,
             muted: bool = False, state: str = "",
             v_open: float | None = None, v_wide: float = 0.0,
             v_level: float | None = None,
             v_seq: list | None = None, v_hop: float = 0.02) -> None:
        """Advance the animation.
        `amp` is the 0..1 display audio level. `v_open` / `v_wide` / `v_level`
        are the viseme schedule's shape and true level for this instant; passing
        None falls back to loudness-only articulation, which is what the
        microphone path uses. `v_seq` is every schedule frame the last rendered
        frame spanned, so no closure is lost when the paint rate drops.
        """
        dt = max(0.001, min(0.10, float(dt)))
        self._t += dt
        t = self._t
        amp = max(0.0, min(1.0, float(amp)))
        live = speaking and not muted
        # Idle sway. The phase is *integrated* rather than taken as
        # sin(t * rate * speed): multiplying absolute time by a speed that
        # changes when OMEGA NEXUS PRIME starts or stops talking jumps the phase by
        # t * rate * delta, which after a minute of uptime is several radians
        # and visibly teleports the head the instant a sentence ends.
        speed = (1.0 if not muted else 0.55) * (1.25 if live else 1.0)
        self._sway += dt * speed
        s = self._sway
        self._yaw = 0.26 * math.sin(s * 0.31) + 0.09 * math.sin(s * 0.73 + 1.3)
        self._pitch = (0.060 * math.sin(s * 0.23 + 0.7)
                       + 0.024 * math.sin(s * 0.61))
        # Mouth. Which level is driving it matters more than any rate here.
        #
        # `v_level` is this 20 ms frame's own RMS, taken from the very audio
        # about to be heard, so its silences are real silences. `amp` is the
        # waveform display's level, and that one is a *peak hold*: it keeps the
        # loudest value it has seen and decays gently, on purpose, so the bars
        # do not stutter between audio chunks. Driving a mouth from a peak hold
        # is why the gaps between words never closed — the hold spans exactly
        # the consonant it was supposed to reveal. So the schedule drives the
        # jaw whenever there is one, and `amp` is left to the microphone path,
        # which has nothing better.
        # Advance the mouth once per *schedule* frame rather than once per
        # rendered frame. A bilabial closure lasts around 40 ms — two frames of
        # a 50 Hz schedule — and the HUD throttles its paint to 30 fps and to 20
        # when idle. Point-sampling at 20 fps steps 50 ms at a time, so a whole
        # closure can fall between two samples and simply never be seen; that is
        # information loss no smoothing constant can recover. Sub-stepping costs
        # a few float operations per frame and makes the mouth identical at 20,
        # 30 and 60 fps.
        # An empty list is meaningful and is not the same as None: it says a
        # schedule is playing but this tick landed inside a frame already
        # spoken. The mouth's clock is the schedule's, so the right thing then
        # is to do nothing. Re-stepping the same frame — which is what a
        # truthiness test here would do — advances the jaw twice for one 20 ms
        # of audio, and at 60 fps that alone made the mouth behave differently
        # than at 20.
        if v_seq is not None:
            for lv, op, _wd in v_seq:
                self._mouth_step(v_hop, amp, live, op, lv)
        else:
            self._mouth_step(dt, amp, live, v_open, v_level)
        # Syllable emphasis. Applied unconditionally: `_emph` decays to zero on
        # its own once the mouth closes, whereas gating it on `live` deleted the
        # whole offset in a single frame and snapped the head at sentence end.
        self._emph += (self._mouth - self._emph) * _rate(
            dt, 0.055 if self._mouth > self._emph else 0.32)
        self._pitch -= self._emph * 0.028
        self._yaw += 0.018 * math.sin(t * 1.7) * self._emph
        # Loudness envelope, deliberately lazier than the mouth: brows track the
        # shape of a phrase, not individual syllables.
        env = amp if live else 0.0
        self._amp_slow += (env - self._amp_slow) * _rate(
            dt, 0.16 if env > self._amp_slow else 0.36)
        if live:
            if t >= self._expr_at:
                self._expr_tgt = random.uniform(-0.35, 1.0)
                self._expr_at = t + 1.1 + 2.0 * random.random()
        else:
            self._expr_tgt = 0.0
            self._expr_at = t + 0.8
        self._expr += (self._expr_tgt - self._expr) * 0.075
        brow_t = 0.55 * self._amp_slow + 0.60 * self._expr + self._brow_bias
        self._brow += (max(-0.4, min(1.2, brow_t)) - self._brow) * 0.20
        # ── what the state does to the face ─────────────────────────────────
        st = (state or "").upper()
        thinking = st in ("THINKING", "PROCESSING")
        asleep = st in ("SLEEPING", "STANDBY", "OFFLINE")
        if thinking:
            # People look away to think, and hold it. The direction re-rolls
            # slowly so it reads as thought rather than as scanning.
            if t >= self._bias_at:
                self._bias_tgt = [random.choice((-1.0, 1.0)) * random.uniform(0.45, 0.8),
                                  random.uniform(0.25, 0.55)]
                self._bias_at = t + 1.4 + 1.6 * random.random()
            brow_bias, lid_tgt = -0.28, 0.94
        elif asleep:
            self._bias_tgt = [0.0, -0.25]
            brow_bias, lid_tgt = -0.05, 0.22
        else:
            # LISTENING / idle / speaking: eyes come back to the user.
            self._bias_tgt = [0.0, 0.0]
            self._bias_at = 0.0
            brow_bias = 0.10 if st == "LISTENING" else 0.0
            lid_tgt = 1.0
        for i in (0, 1):
            self._gaze_bias[i] += (self._bias_tgt[i] - self._gaze_bias[i]) * 0.06
        self._lids += (lid_tgt - self._lids) * 0.08
        self._brow_bias += (brow_bias - self._brow_bias) * 0.06
        # Gaze: saccades are near-instant jumps between fixations, and they get
        # more frequent when there is something to say. While thinking they slow
        # right down — a darting eye reads as nervous, not thoughtful.
        if t >= self._gaze_at:
            reach = 0.9 if live else (0.35 if thinking else 0.55)
            self._gaze_tgt = [random.uniform(-1.0, 1.0) * reach,
                              random.uniform(-1.0, 1.0) * reach * 0.55]
            if live:
                self._gaze_at = t + 0.55 + 1.7 * random.random()
            elif thinking:
                self._gaze_at = t + 1.8 + 2.4 * random.random()
            else:
                self._gaze_at = t + 1.3 + 2.8 * random.random()
        # A deliberate glance (something appeared on screen) overrides the
        # wandering for a moment, then hands control back.
        if self._glance is not None:
            gx, gy, until = self._glance
            if t < until:
                self._gaze_tgt = [gx, gy]
            else:
                self._glance = None
        for i, b in enumerate(self._gaze_bias):
            tgt = max(-1.0, min(1.0, self._gaze_tgt[i] + b))
            self._gaze[i] += (tgt - self._gaze[i]) * 0.30
        # Lips lead the jaw slightly in real speech, so they track a touch
        # faster; they also relax to neutral the moment the voice stops.
        wide_t = v_wide if (live and v_open is not None) else 0.0
        self._wide += (max(-1.0, min(1.0, wide_t)) - self._wide) * _rate(dt, 0.030)
        self._glow += ((0.0 if muted else amp) - self._glow) * (
            0.35 if (0.0 if muted else amp) > self._glow else 0.10)
        self._scan += dt * (0.55 + 1.5 * self._glow)
        if self._scan > 1.35:
            self._scan = -1.75
        if self._blink > 0.0:
            self._blink = max(0.0, self._blink - dt * 8.5)
        elif t >= self._blink_at:
            # Concentration suppresses blinking; a sleeping face has no need of
            # it at all, since the lids are already down.
            if asleep:
                self._blink_at = t + 6.0
            else:
                self._blink = 1.0
                gap = 5.5 if thinking else 3.4
                self._blink_at = t + gap + 3.1 * random.random()
    def glance(self, dx: float, dy: float, hold: float = 1.1) -> None:
        """Look deliberately somewhere for `hold` seconds, then wander again.
        Used when something appears on screen: a face that looks at what just
        showed up tells the user it landed, without a word being spoken.
        """
        self._glance = (max(-1.0, min(1.0, float(dx))),
                        max(-1.0, min(1.0, float(dy))),
                        self._t + max(0.1, float(hold)))
    # ── frame state ─────────────────────────────────────────────────────────
    def _frame_state(self) -> FrameState:
        """The animation state, in the form the software renderer consumes."""
        return FrameState(yaw=self._yaw, pitch=self._pitch, mouth=self._mouth,
                          wide=self._wide, brow=self._brow, blink=self._blink,
                          lids=self._lids, gaze=(self._gaze[0], self._gaze[1]),
                          amp=self._glow, scan=self._scan, t=self._t)

    def _theme_look(self, primary: QColor, accent: QColor) -> Look:
        """Cached theme colours, so the matcaps are only re-baked on a retint."""
        key = (primary.rgb(), accent.rgb())
        if self._look_obj is None or self._look_key != key:
            self._look_obj = Look(
                primary=(primary.red() / 255.0, primary.green() / 255.0, primary.blue() / 255.0),
                accent=(accent.red() / 255.0, accent.green() / 255.0, accent.blue() / 255.0))
            self._look_key = key
        return self._look_obj

    # ── quality ─────────────────────────────────────────────────────────────
    def _adapt(self, ms: float) -> None:
        """Step the render scale to hold the frame budget.

        Pinned quality (`quality=0..3`) never moves; `"auto"` (the default)
        drops a level when a frame overruns the budget and climbs back when it
        has room to spare.
        """
        if self._pinned is None:
            if ms > self.FRAME_BUDGET_MS * 1.25 and self._level > 0:
                self._level -= 1
            elif ms < self.FRAME_BUDGET_MS * 0.60 and self._level < self.LEVEL_MAX:
                self._level += 1
        else:
            self._level = self._pinned
        self.stats["level"] = self._level
        self.stats["scale"] = LEVEL_SCALE[self._level]

    def _size(self, r: float, scale: float):
        """Render-buffer size, head centre inside it, and pixels per head-half-height."""
        s = max(0.05, float(scale))
        W = max(24, int(round(_VIEW_W * r * s)))
        H = max(24, int(round(_VIEW_H * r * s)))
        return W, H, W * 0.5, H * (_HEAD_UP / _VIEW_H), s

    # ── rendering ───────────────────────────────────────────────────────────
    def paint(self, p: QPainter, cx: float, cy: float, r: float,
              primary: QColor, accent: QColor, bg: QColor | None = None) -> None:
        """Draw the avatar with its head centre at (cx, cy).

        `r` is the head's half-height in pixels — the caller owns the layout, so
        the HUD can fit the head to whatever room the status line leaves it.
        """
        self._paint_args = (p, cx, cy, r, primary, accent, bg)
        t0 = time.perf_counter()
        amp = self._glow
        # ── aura ────────────────────────────────────────────────────────────
        ar = r * 1.95
        grad = QRadialGradient(cx, cy, ar)
        grad.setColorAt(0.00, _c(primary, 34 + 66 * amp))
        grad.setColorAt(0.38, _c(primary, 20 + 40 * amp))
        grad.setColorAt(1.00, _c(primary, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(grad))
        p.drawEllipse(QRectF(cx - ar, cy - ar, ar * 2, ar * 2))
        # ── the figure ──────────────────────────────────────────────────────
        W, H, bx, by, s = self._size(r, LEVEL_SCALE[self._level])
        res = self._renderer.render(self._frame_state(), W, H, bx, by, r * s,
                                    self._theme_look(primary, accent))
        rect = QRectF(cx - _VIEW_W * r * 0.5, cy - _HEAD_UP * r,
                      _VIEW_W * r, _VIEW_H * r)
        p.save()
        if self.clip_rect is not None:
            p.setClipRect(self.clip_rect)
        # The figure itself: normal alpha blending over the background.
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        p.drawImage(rect, self._image(res.body, premultiplied=True))
        # Light is *added* on top, so the bloom can bleed past the silhouette the
        # way real light does — exactly what the HUD would do with two pixmaps.
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        for layer, gain in ((res.glow, 1.0), (res.glow_static, res.pulse)):
            if layer is None:
                continue
            img = self._glow_image(layer * gain)
            if img is not None:
                p.drawImage(rect, img)
        p.restore()
        self._adapt((time.perf_counter() - t0) * 1e3)

    # ── numpy-only render (previews, tests, thumbnails) ─────────────────────
    def snapshot(self, r: float = 96.0, background=None) -> np.ndarray:
        """Render one full-quality frame to a numpy image (H, W, 3) uint8."""
        W, H, bx, by, s = self._size(r, LEVEL_SCALE[self.LEVEL_MAX])
        res = self._renderer.render(self._frame_state(), W, H, bx, by, r * s,
                                    self._theme_look(QColor(0, 224, 255), QColor(0, 224, 255)))
        return (flatten(res, background) * 255.0 + 0.5).astype(np.uint8)

    @staticmethod
    def _image(arr: np.ndarray, premultiplied: bool = False) -> QImage:
        """Wrap an RGBA uint8 array as a QImage. Qt does not own the buffer, so a
        private copy is attached to the image and lives as long as it does."""
        h, w = arr.shape[:2]
        buf = np.ascontiguousarray(arr, dtype=np.uint8).tobytes()
        fmt = (QImage.Format.Format_RGBA8888_Premultiplied if premultiplied
               else QImage.Format.Format_RGBA8888)
        img = QImage(buf, w, h, w * 4, fmt)
        img._omega_buf = buf
        return img

    @staticmethod
    def _glow_image(g: np.ndarray) -> QImage | None:
        """Low-res bloom -> an opaque RGBA image Qt scales up into the Plus layer."""
        if g is None:
            return None
        h, w = g.shape[:2]
        rgba = np.empty((h, w, 4), np.uint8)
        rgba[..., :3] = np.clip(g * 255.0, 0.0, 255.0).astype(np.uint8)
        rgba[..., 3] = 255
        return HoloAvatar._image(rgba)
