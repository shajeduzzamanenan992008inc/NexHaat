"""Local snapshots of the two existing memory stores.

Recovery writes to a new directory for inspection. It never replaces the
running application's stores. SQLite's backup API includes committed WAL data.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import tempfile
from contextlib import closing, nullcontext
from datetime import datetime, timezone
from pathlib import Path

FILES = ("memory/long_term.json", "config/memory_cortex.db")


def _digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _validate_file(path: Path, name: str) -> None:
    if name.endswith(".json"):
        if not isinstance(json.loads(path.read_text(encoding="utf-8")), dict):
            raise ValueError("The JSON memory store must contain an object.")
    else:
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise ValueError("The SQLite memory store failed its integrity check.")


def create_backup(json_store: str | Path, sqlite_store: str | Path, destination: str | Path,
                  *, json_lock=None) -> dict:
    """Snapshot existing stores into a new directory. Missing stores are recorded."""
    destination = Path(destination)
    try:
        if destination.exists():
            raise ValueError("Backup destination already exists.")
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="omega-memory-", dir=destination.parent) as temp:
            stage = Path(temp) / "snapshot"
            stage.mkdir()
            entries = []
            for source, name in zip((Path(json_store), Path(sqlite_store)), FILES):
                if not source.exists():
                    continue
                if not source.is_file():
                    raise ValueError(f"Memory source is not a file: {name}.")
                target = stage / name
                target.parent.mkdir(parents=True, exist_ok=True)
                if name.endswith(".db"):
                    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as src:
                        with closing(sqlite3.connect(target)) as dst:
                            src.backup(dst)
                else:
                    with json_lock if json_lock is not None else nullcontext():
                        shutil.copyfile(source, target)
                _validate_file(target, name)
                entries.append({"name": name, "sha256": _digest(target), "size_bytes": target.stat().st_size})
            if not entries:
                raise ValueError("No memory stores were found.")
            manifest = {"version": 1, "created_at": datetime.now(timezone.utc).isoformat(), "files": entries}
            (stage / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
            stage.rename(destination)
        return {"ok": True, "destination": str(destination), "files": len(entries)}
    except (OSError, ValueError, sqlite3.Error) as exc:
        return {"ok": False, "error": str(exc)}


def recover_backup(backup: str | Path, destination: str | Path) -> dict:
    """Verify and recover into a new directory, leaving live stores untouched."""
    backup, destination = Path(backup), Path(destination)
    try:
        if destination.exists():
            raise ValueError("Recovery destination already exists.")
        manifest = json.loads((backup / "manifest.json").read_text(encoding="utf-8"))
        if not isinstance(manifest, dict) or manifest.get("version") != 1:
            raise ValueError("Unsupported memory backup manifest.")
        entries = manifest.get("files")
        if not isinstance(entries, list) or not 1 <= len(entries) <= len(FILES):
            raise ValueError("Invalid memory backup file list.")
        seen = set()
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="omega-recovery-", dir=destination.parent) as temp:
            stage = Path(temp) / "recovered"
            stage.mkdir()
            for entry in entries:
                if not isinstance(entry, dict) or entry.get("name") not in FILES or entry["name"] in seen:
                    raise ValueError("Invalid memory backup file name.")
                name = entry["name"]
                seen.add(name)
                target = stage / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(backup / name, target)
                if target.stat().st_size != entry.get("size_bytes") or _digest(target) != entry.get("sha256"):
                    raise ValueError(f"Memory backup checksum mismatch for {name}.")
                _validate_file(target, name)
            stage.rename(destination)
        return {"ok": True, "destination": str(destination), "files": len(seen)}
    except (OSError, ValueError, sqlite3.Error) as exc:
        return {"ok": False, "error": str(exc)}
