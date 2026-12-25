"""core/self_backup.py — dedicated Self-Backup engine.

WHY THIS EXISTS
    ``SafetySandbox.create_backup`` in ``actions/auto_heal_engine.py`` copies a
    single file before a patch. That is enough to undo one code edit, and it is
    not a backup capability: there is no manifest, no integrity proof, no
    restore preview, no retention policy, and no protection against replacing a
    file the user edited after the copy was taken.

    This module is the standalone capability. It is deliberately dependency-free
    (stdlib only), bounded in memory (streaming SHA-256, never reads a whole
    file into RAM) and safe on a 4 GB Windows machine.

GUARANTEES
    * Atomic publication — a backup is copied into ``.staging-<id>`` and only
      renamed into place after every file and the manifest are written. An
      interrupted backup is never mistaken for a complete one.
    * Integrity — each file records size, SHA-256 and mtime; ``verify``
      distinguishes missing, truncated, tampered and extra files.
    * Restore safety — path traversal is refused, newer files are refused
      without an explicit ``force``, and an existing file is never replaced
      unless the caller asked for it.
    * Retention — pruning never deletes the last known-good backup.

The engine performs no network access and never executes backed-up code.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from app.ai.core import security_gateway
from app.ai.core.user_paths import get_user_data_dir

DEFAULT_BACKUP_ROOT = get_user_data_dir() / "backups" / "self_backup"
FORMAT_VERSION = 1
MANIFEST_NAME = "manifest.json"
INCOMPLETE_MARKER = ".incomplete"
DEFAULT_MAX_BACKUPS = 10
MIN_FREE_BYTES = 32 * 1024 * 1024          # never start a backup below 32 MB free
CHUNK_SIZE = 1024 * 1024
NEWER_TOLERANCE_SECONDS = 2.0


class BackupError(RuntimeError):
    """Base class for backup/restore failures."""


class BackupIntegrityError(BackupError):
    """The backup on disk does not match its manifest."""


class BackupSpaceError(BackupError):
    """Not enough free disk space to take the backup safely."""


class RestoreBlockedError(BackupError):
    """A restore was refused because it would clobber newer or unknown data."""


@dataclass
class BackupEntry:
    relpath: str
    size: int
    sha256: str
    mtime: float

    def as_dict(self) -> Dict[str, Any]:
        return {
            "relpath": self.relpath,
            "size": self.size,
            "sha256": self.sha256,
            "mtime": self.mtime,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "BackupEntry":
        return cls(
            relpath=str(data["relpath"]),
            size=int(data.get("size", 0)),
            sha256=str(data.get("sha256", "")),
            mtime=float(data.get("mtime", 0.0)),
        )


@dataclass
class BackupRecord:
    backup_id: str
    label: str
    created_at: float
    created_iso: str
    entries: List[BackupEntry] = field(default_factory=list)
    total_bytes: int = 0
    format_version: int = FORMAT_VERSION
    engine: str = "self_backup"
    _path: str = field(default="", init=False, repr=False)

    @property
    def path(self) -> str:
        return self._path

    def as_dict(self) -> Dict[str, Any]:
        return {
            "backup_id": self.backup_id,
            "label": self.label,
            "created_at": self.created_at,
            "created_iso": self.created_iso,
            "format_version": self.format_version,
            "engine": self.engine,
            "total_bytes": self.total_bytes,
            "file_count": len(self.entries),
            "entries": [e.as_dict() for e in self.entries],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "BackupRecord":
        entries = [BackupEntry.from_dict(e) for e in data.get("entries", [])]
        return cls(
            backup_id=str(data["backup_id"]),
            label=str(data.get("label", "")),
            created_at=float(data.get("created_at", 0.0)),
            created_iso=str(data.get("created_iso", "")),
            entries=entries,
            total_bytes=int(data.get("total_bytes", 0)),
            format_version=int(data.get("format_version", FORMAT_VERSION)),
            engine=str(data.get("engine", "self_backup")),
        )

    def _set_path(self, value: Path) -> None:
        self._path = str(value)


@dataclass
class VerificationResult:
    backup_id: str
    ok: bool
    checked: int
    missing: List[str] = field(default_factory=list)
    corrupt: List[str] = field(default_factory=list)
    size_mismatch: List[str] = field(default_factory=list)
    extra: List[str] = field(default_factory=list)
    manifest_ok: bool = True
    message: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return {
            "backup_id": self.backup_id,
            "ok": self.ok,
            "checked": self.checked,
            "missing": self.missing,
            "corrupt": self.corrupt,
            "size_mismatch": self.size_mismatch,
            "extra": self.extra,
            "manifest_ok": self.manifest_ok,
            "message": self.message,
        }


@dataclass
class RestorePlan:
    backup_id: str
    target: str
    files_to_write: List[str] = field(default_factory=list)
    identical: List[str] = field(default_factory=list)
    would_overwrite: List[str] = field(default_factory=list)
    newer_conflicts: List[str] = field(default_factory=list)
    unsafe_paths: List[str] = field(default_factory=list)
    total_bytes: int = 0

    @property
    def blocked(self) -> bool:
        return bool(self.newer_conflicts or self.unsafe_paths)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "backup_id": self.backup_id,
            "target": self.target,
            "files_to_write": list(self.files_to_write),
            "identical": list(self.identical),
            "would_overwrite": list(self.would_overwrite),
            "newer_conflicts": list(self.newer_conflicts),
            "unsafe_paths": list(self.unsafe_paths),
            "total_bytes": self.total_bytes,
            "blocked": self.blocked,
        }


def _sha256_file(path: Path) -> Tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(CHUNK_SIZE)
            if not chunk:
                break
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class SelfBackupEngine:
    """Atomic, integrity-verified, restore-aware backup engine."""

    def __init__(
        self,
        root: Optional[Path] = None,
        *,
        max_backups: int = DEFAULT_MAX_BACKUPS,
        min_free_bytes: int = MIN_FREE_BYTES,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.root = Path(root) if root is not None else DEFAULT_BACKUP_ROOT
        self.max_backups = max(1, int(max_backups))
        self.min_free_bytes = max(0, int(min_free_bytes))
        self._clock = clock
        self._lock = threading.RLock()

    # ── discovery ────────────────────────────────────────────────────────
    def list_backups(self, *, verify: bool = False) -> List[BackupRecord]:
        """Return complete backups, newest first. Incomplete staging is skipped."""
        records: List[BackupRecord] = []
        if not self.root.exists():
            return records
        for child in self.root.iterdir():
            if not child.is_dir() or child.name.startswith("."):
                continue
            if (child / INCOMPLETE_MARKER).exists():
                continue
            manifest = child / MANIFEST_NAME
            if not manifest.is_file():
                continue
            try:
                data = json.loads(manifest.read_text(encoding="utf-8"))
                record = BackupRecord.from_dict(data)
            except (OSError, ValueError, KeyError):
                continue
            record._set_path(child)
            if verify and not self.verify(record.backup_id).ok:
                continue
            records.append(record)
        records.sort(key=lambda r: r.created_at, reverse=True)
        return records

    def get(self, backup_id: str) -> Optional[BackupRecord]:
        for record in self.list_backups():
            if record.backup_id == backup_id:
                return record
        return None

    # ── creation ─────────────────────────────────────────────────────────
    def create(
        self,
        sources: Sequence[Path | str],
        label: str = "manual",
        *,
        exclude: Iterable[str] = (),
        on_progress: Optional[Callable[[str], None]] = None,
    ) -> BackupRecord:
        """Copy ``sources`` into a new backup and publish it atomically."""
        if not sources:
            raise BackupError("No backup sources were provided.")

        excluded = {str(item) for item in exclude}
        plan: List[Tuple[Path, str]] = []
        seen: set[str] = set()
        for source in sources:
            src = Path(source)
            if not src.exists():
                raise BackupError(f"Backup source does not exist: {src}")
            if src.is_symlink():
                raise BackupError(f"Refusing to follow a symlinked source: {src}")
            if src.is_dir():
                base = src.name
                files = sorted(p for p in src.rglob("*") if p.is_file())
                for path in files:
                    if path.is_symlink():
                        continue
                    rel = f"{base}/{path.relative_to(src).as_posix()}"
                    if rel in excluded or path.name in excluded:
                        continue
                    if rel in seen:
                        raise BackupError(f"Duplicate backup path: {rel}")
                    seen.add(rel)
                    plan.append((path, rel))
            elif src.is_file():
                rel = src.name
                if rel in excluded:
                    continue
                if rel in seen:
                    raise BackupError(f"Duplicate backup path: {rel}")
                seen.add(rel)
                plan.append((src, rel))
            else:
                raise BackupError(f"Unsupported backup source: {src}")

        if not plan:
            raise BackupError("Nothing to back up after applying exclusions.")

        total_bytes = sum(p.stat().st_size for p, _ in plan)
        self._require_space(total_bytes)
        security_gateway.require(
            "backup_create",
            engine="self_backup",
            target=str(self.root),
            evidence={"label": str(label)[:80], "files": len(plan), "bytes": total_bytes},
        )

        backup_id = self._new_id()
        staging = self.root / f".staging-{backup_id}"
        final = self.root / backup_id
        with self._lock:
            self.root.mkdir(parents=True, exist_ok=True)
            staging.mkdir(parents=True, exist_ok=False)
            try:
                (staging / INCOMPLETE_MARKER).write_text(
                    _iso(self._clock()), encoding="utf-8"
                )
                entries: List[BackupEntry] = []
                for source_path, rel in plan:
                    if on_progress:
                        try:
                            on_progress(rel)
                        except Exception:
                            pass
                    dest = staging / rel
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    digest = hashlib.sha256()
                    size = 0
                    with source_path.open("rb") as reader, dest.open("wb") as writer:
                        while True:
                            chunk = reader.read(CHUNK_SIZE)
                            if not chunk:
                                break
                            writer.write(chunk)
                            digest.update(chunk)
                            size += len(chunk)
                    stat = source_path.stat()
                    try:
                        os.utime(dest, (stat.st_atime, stat.st_mtime))
                    except OSError:
                        pass
                    entries.append(
                        BackupEntry(
                            relpath=rel,
                            size=size,
                            sha256=digest.hexdigest(),
                            mtime=stat.st_mtime,
                        )
                    )

                now = self._clock()
                record = BackupRecord(
                    backup_id=backup_id,
                    label=label,
                    created_at=now,
                    created_iso=_iso(now),
                    entries=entries,
                    total_bytes=total_bytes,
                )
                record._set_path(final)
                manifest = record.as_dict()
                (staging / MANIFEST_NAME).write_text(
                    json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8"
                )
                # Atomic publication: staging becomes the visible backup in one
                # rename, so a crash before this line leaves only a staging dir.
                os.replace(staging, final)
                try:
                    (final / INCOMPLETE_MARKER).unlink()
                except OSError:
                    pass
            except Exception:
                shutil.rmtree(staging, ignore_errors=True)
                raise

        self.prune()
        return record

    # ── integrity ────────────────────────────────────────────────────────
    def verify(self, backup_id: str) -> VerificationResult:
        record = self.get(backup_id)
        if record is None:
            return VerificationResult(
                backup_id=backup_id,
                ok=False,
                checked=0,
                manifest_ok=False,
                message="Backup not found.",
            )
        root = Path(record.path)
        result = VerificationResult(backup_id=backup_id, ok=True, checked=0)
        expected: set[str] = set()
        for entry in record.entries:
            expected.add(entry.relpath)
            target = root / entry.relpath
            if not target.is_file():
                result.missing.append(entry.relpath)
                continue
            actual_size = target.stat().st_size
            if actual_size != entry.size:
                result.size_mismatch.append(entry.relpath)
                continue
            actual_hash, _ = _sha256_file(target)
            if actual_hash != entry.sha256:
                result.corrupt.append(entry.relpath)
                continue
            result.checked += 1
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            if rel in {MANIFEST_NAME, INCOMPLETE_MARKER}:
                continue
            if rel not in expected:
                result.extra.append(rel)

        result.ok = not (result.missing or result.corrupt or result.size_mismatch)
        if not result.ok:
            result.message = "Backup integrity check failed."
        elif result.extra:
            result.message = "Backup matches its manifest; extra files are present."
        else:
            result.message = "Backup verified."
        return result

    # ── restore ──────────────────────────────────────────────────────────
    def preview_restore(self, backup_id: str, target_root: Path | str) -> RestorePlan:
        record = self.get(backup_id)
        if record is None:
            raise BackupError(f"Backup not found: {backup_id}")
        target = Path(target_root)
        plan = RestorePlan(backup_id=backup_id, target=str(target))
        root = Path(record.path)
        for entry in record.entries:
            dest = target / entry.relpath
            if not self._is_within(target, dest):
                plan.unsafe_paths.append(entry.relpath)
                continue
            source = root / entry.relpath
            if not source.is_file():
                plan.unsafe_paths.append(entry.relpath)
                continue
            if dest.exists():
                try:
                    if dest.stat().st_mtime > entry.mtime + NEWER_TOLERANCE_SECONDS:
                        plan.newer_conflicts.append(entry.relpath)
                        continue
                except OSError:
                    pass
                try:
                    same = (
                        dest.stat().st_size == entry.size
                        and _sha256_file(dest)[0] == entry.sha256
                    )
                except OSError:
                    same = False
                if same:
                    plan.identical.append(entry.relpath)
                    continue
                plan.would_overwrite.append(entry.relpath)
            plan.files_to_write.append(entry.relpath)
            plan.total_bytes += entry.size
        return plan

    def restore(
        self,
        backup_id: str,
        target_root: Path | str,
        *,
        allow_overwrite: bool = False,
        force: bool = False,
        dry_run: bool = False,
        approval_ref: str = "",
    ) -> Dict[str, Any]:
        """Restore a verified backup into ``target_root`` with safety checks."""
        record = self.get(backup_id)
        if record is None:
            raise BackupError(f"Backup not found: {backup_id}")

        verification = self.verify(backup_id)
        if not verification.ok:
            raise BackupIntegrityError(
                f"Refusing to restore an unverified backup: {verification.message}"
            )

        target = Path(target_root)
        if not self._is_within(target, target):
            raise RestoreBlockedError("Restore target is not a safe directory.")
        plan = self.preview_restore(backup_id, target)

        # The security gateway gates the restore.  A restore into the live project tree is
        # a production integration and needs a single-use approval; an isolated
        # preview or test directory is permitted by the project policy.
        security_gateway.require(
            "backup_restore",
            engine="self_backup",
            target=str(target),
            approval_ref=approval_ref,
            evidence={
                "backup_id": backup_id,
                "dry_run": bool(dry_run),
                "files": len(plan.files_to_write),
                "newer_conflicts": len(plan.newer_conflicts),
            },
        )

        if dry_run:
            return {"success": True, "dry_run": True, "plan": plan.as_dict()}

        if plan.unsafe_paths:
            raise RestoreBlockedError(
                "Restore refused: unsafe or missing paths: "
                + ", ".join(sorted(plan.unsafe_paths)[:5])
            )
        if plan.newer_conflicts and not force:
            raise RestoreBlockedError(
                "Restore refused: the target contains newer files ("
                + ", ".join(sorted(plan.newer_conflicts)[:5])
                + "). Pass force=True to replace them."
            )
        if plan.would_overwrite and not (allow_overwrite or force):
            raise RestoreBlockedError(
                "Restore refused: existing files would be replaced ("
                + ", ".join(sorted(plan.would_overwrite)[:5])
                + "). Pass allow_overwrite=True."
            )

        root = Path(record.path)
        restored = 0
        target.mkdir(parents=True, exist_ok=True)
        for entry in record.entries:
            dest = target / entry.relpath
            if not self._is_within(target, dest):
                raise RestoreBlockedError(f"Unsafe restore path: {entry.relpath}")
            source = root / entry.relpath
            dest.parent.mkdir(parents=True, exist_ok=True)
            temp = dest.with_name(f".{dest.name}.restore-{uuid.uuid4().hex[:8]}")
            try:
                shutil.copy2(source, temp)
                os.replace(temp, dest)
            finally:
                if temp.exists():
                    try:
                        temp.unlink()
                    except OSError:
                        pass
            try:
                os.utime(dest, (entry.mtime, entry.mtime))
            except OSError:
                pass
            restored += 1

        return {
            "success": True,
            "dry_run": False,
            "backup_id": backup_id,
            "target": str(target),
            "restored": restored,
            "skipped_identical": len(plan.identical),
        }

    # ── retention ────────────────────────────────────────────────────────
    def prune(self, keep: Optional[int] = None) -> List[str]:
        """Delete old backups, never the last verified one."""
        limit = self.max_backups if keep is None else max(1, int(keep))
        removed: List[str] = []
        records = self.list_backups()
        if len(records) <= limit:
            return removed
        security_gateway.require(
            "backup_prune",
            engine="self_backup",
            target=str(self.root),
            evidence={"records": len(records), "keep": limit},
        )
        keepers = records[:limit]
        keep_ids = {r.backup_id for r in keepers}
        for record in records[limit:]:
            if record.backup_id in keep_ids:
                continue
            if not any(self.verify(r.backup_id).ok for r in keepers):
                # No known-good backup remains; stop pruning immediately.
                break
            shutil.rmtree(Path(record.path), ignore_errors=True)
            removed.append(record.backup_id)
        return removed

    # ── interrupted operations ───────────────────────────────────────────
    def recover_interrupted(self) -> List[str]:
        """Remove abandoned staging directories left by a crash or power loss."""
        cleaned: List[str] = []
        if not self.root.exists():
            return cleaned
        security_gateway.require(
            "recovery",
            engine="self_backup",
            target=str(self.root),
            evidence={"operation": "recover_interrupted"},
        )
        for child in list(self.root.iterdir()):
            if not child.is_dir() or not child.name.startswith(".staging-"):
                continue
            backup_id = child.name[len(".staging-"):]
            shutil.rmtree(child, ignore_errors=True)
            cleaned.append(backup_id)
        if cleaned:
            try:
                log = self.root / "recovery.log"
                with log.open("a", encoding="utf-8") as handle:
                    handle.write(
                        json.dumps(
                            {"at": _iso(self._clock()), "cleaned_staging": cleaned}
                        )
                        + "\n"
                    )
            except OSError:
                pass
        return cleaned

    # ── status ───────────────────────────────────────────────────────────
    def status(self) -> Dict[str, Any]:
        records = self.list_backups()
        newest = records[0] if records else None
        try:
            usage = shutil.disk_usage(self.root if self.root.exists() else self.root.parent)
            free = int(usage.free)
        except OSError:
            free = -1
        return {
            "root": str(self.root),
            "count": len(records),
            "max_backups": self.max_backups,
            "total_bytes": sum(r.total_bytes for r in records),
            "newest": newest.as_dict() if newest else None,
            "age_seconds": (self._clock() - newest.created_at) if newest else None,
            "free_bytes": free,
        }

    # ── helpers ──────────────────────────────────────────────────────────
    def _new_id(self) -> str:
        stamp = datetime.fromtimestamp(self._clock(), tz=timezone.utc).strftime(
            "%Y%m%dT%H%M%SZ"
        )
        return f"{stamp}-{uuid.uuid4().hex[:8]}"

    def _require_space(self, total_bytes: int) -> None:
        parent = self.root if self.root.exists() else self.root.parent
        try:
            free = shutil.disk_usage(parent).free
        except OSError:
            return
        needed = int(total_bytes * 1.10) + self.min_free_bytes
        if free < needed:
            raise BackupSpaceError(
                f"Not enough free disk space: need {needed} bytes, have {free}."
            )

    @staticmethod
    def _is_within(base: Path, candidate: Path) -> bool:
        try:
            base_resolved = base.resolve()
            candidate_resolved = candidate.resolve()
        except OSError:
            return False
        try:
            candidate_resolved.relative_to(base_resolved)
            return True
        except ValueError:
            return False


_ENGINE: Optional[SelfBackupEngine] = None
_ENGINE_LOCK = threading.Lock()


def get_self_backup_engine() -> SelfBackupEngine:
    """Process-wide engine using the user data directory."""
    global _ENGINE
    with _ENGINE_LOCK:
        if _ENGINE is None:
            _ENGINE = SelfBackupEngine()
        return _ENGINE


def set_self_backup_engine(engine: Optional[SelfBackupEngine]) -> None:
    """Testing hook: replace the process-wide engine."""
    global _ENGINE
    with _ENGINE_LOCK:
        _ENGINE = engine
