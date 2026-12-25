"""One conflict-aware configuration point for Qt WebEngine flags."""
from __future__ import annotations

import os
import sys


_BASE_FLAGS = (
    "--enable-gpu-rasterization",
    "--enable-zero-copy",
    "--ignore-gpu-blocklist",
    "--enable-accelerated-2d-canvas",
    "--enable-webgl",
    "--enable-webgl2-compute-context",
    "--disable-frame-rate-limit",
    "--disable-gpu-vsync",
    "--num-raster-threads=4",
    "--disable-gpu-driver-bug-workarounds",
)


def build_webengine_flags(existing: str = "", system: str | None = None) -> str:
    """Keep caller flags, then add only defaults that do not conflict."""
    system = (system or sys.platform).lower()
    defaults = list(_BASE_FLAGS)
    if system == "win32" or system.startswith("windows"):
        defaults.append("--use-angle=d3d11")
    elif system.startswith("linux"):
        defaults.extend(("--no-sandbox", "--disable-dev-shm-usage"))

    flags = existing.split()
    keys = {flag.split("=", 1)[0] for flag in flags}
    for flag in defaults:
        key = flag.split("=", 1)[0]
        if key not in keys:
            flags.append(flag)
            keys.add(key)
    return " ".join(flags)


def configure_webengine_flags() -> str:
    """Merge platform defaults into the environment before Qt WebEngine loads."""
    merged = build_webengine_flags(os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", ""))
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = merged
    return merged
