"""Frame-time benchmark for core/avatar.py on the real Qt raster engine.

Run from the project root, once with the old avatar.py and once with the new:

    QT_QPA_PLATFORM=offscreen python bench_avatar.py

It paints a speaking head into an off-screen image and reports the time spent
inside HoloAvatar.paint(). At 30 fps the whole frame budget is about 33 ms.
"""
import math
import os
import statistics
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtGui import QColor, QGuiApplication, QImage, QPainter

from app.ai.core.avatar import HoloAvatar


def main(frames: int = 600) -> None:
    app = QGuiApplication(sys.argv)          # noqa: F841  (keeps Qt initialised)
    w, h = 440, 520
    img = QImage(w, h, QImage.Format.Format_RGB32)
    bg, primary, accent = QColor(5, 9, 16), QColor(0, 205, 255), QColor(255, 160, 70)
    av = HoloAvatar()

    ms = []
    for i in range(frames + 60):
        level = 0.5 + 0.45 * math.sin(i * 0.7)
        av.step(1 / 30, 0.6, speaking=True, v_open=0.5 + 0.5 * math.sin(i * 0.45),
                v_wide=math.sin(i * 0.2), v_level=level)
        img.fill(bg)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        t = time.perf_counter()
        av.paint(p, w / 2, h * 0.40, h * 0.255, primary, accent, bg)
        dt = (time.perf_counter() - t) * 1e3
        p.end()
        if i >= 60:                          # skip warm-up (mesh build, brush table)
            ms.append(dt)

    ms.sort()
    print(f"paint() over {len(ms)} frames: mean {statistics.fmean(ms):.2f} ms, "
          f"median {statistics.median(ms):.2f} ms, p95 {ms[int(len(ms) * 0.95)]:.2f} ms")


if __name__ == "__main__":
    main()
