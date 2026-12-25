"""Portable lookup for project assets and importable package resources.

The source tree and frozen desktop builds share the same ``assets/`` layout.
Python package resources use ``importlib.resources`` so they also work when a
package is installed from a wheel or another non-filesystem importer.
"""
from __future__ import annotations

import importlib.resources
import hashlib
import logging
import sys
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Iterable

logger = logging.getLogger(__name__)
_missing_logged: set[str] = set()


def _relative_parts(name: str | Path) -> tuple[str, ...]:
    raw = str(name).replace("\\", "/")
    posix = PurePosixPath(raw)
    windows = PureWindowsPath(raw)
    if not raw or posix.is_absolute() or windows.is_absolute() or windows.drive:
        raise ValueError("resource name must be a non-empty relative path")
    parts = posix.parts
    if any(part in ("", ".", "..") for part in parts):
        raise ValueError("resource path may not contain empty, '.' or '..' parts")
    return parts


def _candidate_roots() -> tuple[Path, ...]:
    """Return bundle, executable and source roots in lookup order."""
    roots: list[Path] = []
    bundle_root = getattr(sys, "_MEIPASS", None)
    if bundle_root:
        roots.append(Path(bundle_root))
    if getattr(sys, "frozen", False):
        roots.append(Path(sys.executable).resolve().parent)
    roots.append(Path(__file__).resolve().parents[1])

    unique: list[Path] = []
    seen: set[str] = set()
    for root in roots:
        key = str(root.resolve()).casefold()
        if key not in seen:
            seen.add(key)
            unique.append(root)
    return tuple(unique)


def asset_root() -> Path:
    """Return the first existing canonical project ``assets/`` directory."""
    roots = _candidate_roots()
    for root in roots:
        candidate = root / "assets"
        if candidate.is_dir():
            return candidate
    # Keep the expected location useful to callers that want to report it.
    return (roots[0] if roots else Path(__file__).resolve().parents[1]) / "assets"


def asset_path(
    name: str | Path,
    *,
    required: bool = False,
    fallback: str | Path | None = None,
) -> Path:
    """Resolve a relative name inside the canonical root asset directory.

    A missing optional asset is logged once and its expected path is returned,
    allowing callers to choose their own visual fallback. ``fallback`` names a
    second file in the same root directory and is returned only when it exists.
    """
    parts = _relative_parts(name)
    candidates = tuple(root.joinpath("assets", *parts) for root in _candidate_roots())
    for candidate in candidates:
        if candidate.is_file():
            return candidate

    if fallback is not None:
        fallback_parts = _relative_parts(fallback)
        for root in _candidate_roots():
            candidate = root.joinpath("assets", *fallback_parts)
            if candidate.is_file():
                _log_missing(str(name), candidates)
                return candidate

    expected = candidates[0] if candidates else asset_root().joinpath(*parts)
    _log_missing(str(name), candidates)
    if required:
        raise FileNotFoundError(f"project asset not found: {name} (expected at {expected})")
    return expected


def resource_bytes(
    name: str | Path,
    *,
    package: str | object | None = None,
    required: bool = False,
) -> bytes | None:
    """Read a project or importable-package resource as bytes.

    ``package`` may be a package name or module object. Package resources are
    loaded through ``importlib.resources`` and therefore do not require a real
    on-disk path.
    """
    parts = _relative_parts(name)
    if package is not None:
        try:
            resource = importlib.resources.files(package).joinpath(*parts)
            if resource.is_file():
                return resource.read_bytes()
        except (FileNotFoundError, ModuleNotFoundError, TypeError, AttributeError) as exc:
            logger.debug("Could not resolve package resource %s: %s", name, exc)
        _log_missing(f"{package}:{name}", ())
        if required:
            raise FileNotFoundError(f"package resource not found: {package}:{name}")
        return None

    path = asset_path(Path(*parts))
    if path.is_file():
        return path.read_bytes()
    if required:
        raise FileNotFoundError(f"project asset not found: {name} (expected at {path})")
    return None


def resource_text(
    name: str | Path,
    *,
    package: str | object | None = None,
    encoding: str = "utf-8",
    required: bool = False,
) -> str | None:
    """Read a project or package resource as text."""
    data = resource_bytes(name, package=package, required=required)
    return data.decode(encoding) if data is not None else None


def validate_assets(names: Iterable[str | Path]) -> dict:
    """Check named root assets without opening image or media decoders."""
    rows = []
    for name in names:
        path = asset_path(name)
        rows.append({"name": str(name), "path": str(path), "exists": path.is_file()})
    missing = [row["name"] for row in rows if not row["exists"]]
    return {"ok": not missing, "checked": len(rows), "missing": missing, "assets": rows}


def asset_catalog(*, suffix: str = "", include_hash: bool = False) -> list[dict]:
    """List the canonical assets in stable order for interfaces and reports.

    Names are relative to ``asset_root`` and can be passed to ``asset_path``.
    Hashing is optional so interface browsing does not read every asset file.
    """
    root = asset_root()
    ending = suffix.lower()
    rows = []
    for path in sorted(root.rglob("*"), key=lambda p: p.as_posix().casefold()):
        if not path.is_file() or (ending and path.suffix.lower() != ending):
            continue
        row = {"name": path.relative_to(root).as_posix(), "suffix": path.suffix.lower(),
               "size_bytes": path.stat().st_size}
        if include_hash:
            digest = hashlib.sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(65536), b""):
                    digest.update(chunk)
            row["sha256"] = digest.hexdigest()
        rows.append(row)
    return rows


def _log_missing(name: str, candidates: tuple[Path, ...]) -> None:
    if name in _missing_logged:
        return
    _missing_logged.add(name)
    searched = ", ".join(str(path) for path in candidates) or "package importer"
    logger.warning("Bundled resource '%s' was not found (searched %s)", name, searched)
