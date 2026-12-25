"""core/evolution/memory.py — persistent, bounded evolution memory.

Records what OMEGA researched, what it rejected and why, what it built, and what
failed. The file is append-only JSONL with size-based rotation so a long-running
instance cannot grow it without bound. Credentials are stripped before writing:
the memory is a research log, not a secret store.
"""

from __future__ import annotations

import json
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional

from app.ai.core.user_paths import get_user_data_dir

DEFAULT_MEMORY_PATH = get_user_data_dir() / "evolution" / "evolution_memory.jsonl"
DEFAULT_MAX_BYTES = 1024 * 1024
DEFAULT_KEEP_LINES = 2000

_SECRET_KEY_RE = re.compile(
    r"(api[_-]?key|token|secret|password|passwd|authorization|credential|cookie)",
    re.IGNORECASE,
)
_SECRET_VALUE_RE = re.compile(
    r"(sk-[A-Za-z0-9]{8,}|ghp_[A-Za-z0-9]{8,}|AIza[0-9A-Za-z_\-]{8,})"
)


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def redact(value: Any, depth: int = 0) -> Any:
    """Recursively drop credential-shaped keys and values from a record."""
    if depth > 6:
        return "<depth-limit>"
    if isinstance(value, dict):
        cleaned: Dict[str, Any] = {}
        for key, item in value.items():
            if isinstance(key, str) and _SECRET_KEY_RE.search(key):
                cleaned[key] = "<redacted>"
            else:
                cleaned[str(key)] = redact(item, depth + 1)
        return cleaned
    if isinstance(value, (list, tuple, set)):
        return [redact(item, depth + 1) for item in value]
    if isinstance(value, str):
        return _SECRET_VALUE_RE.sub("<redacted>", value)[:4000]
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return str(value)[:4000]


@dataclass
class MemoryRecord:
    kind: str
    at: float
    at_iso: str
    payload: Dict[str, Any] = field(default_factory=dict)
    record_id: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return {
            "kind": self.kind,
            "at": self.at,
            "at_iso": self.at_iso,
            "payload": self.payload,
            "record_id": self.record_id,
        }


class EvolutionMemory:
    """Append-only, rotated, redacted research/engineering log."""

    def __init__(
        self,
        path: Optional[Path] = None,
        *,
        max_bytes: int = DEFAULT_MAX_BYTES,
        keep_lines: int = DEFAULT_KEEP_LINES,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.path = Path(path) if path is not None else DEFAULT_MEMORY_PATH
        self._max_bytes = int(max_bytes)
        self._keep_lines = max(50, int(keep_lines))
        self._clock = clock
        self._lock = threading.RLock()

    def record(self, kind: str, payload: Optional[Dict[str, Any]] = None) -> MemoryRecord:
        now = self._clock()
        record = MemoryRecord(
            kind=str(kind)[:60],
            at=now,
            at_iso=_iso(now),
            payload=redact(payload or {}),
            record_id=uuid.uuid4().hex[:12],
        )
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            try:
                if self.path.exists() and self.path.stat().st_size > self._max_bytes:
                    self._rotate_locked()
                with self.path.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(record.as_dict()) + "\n")
            except OSError:
                pass
        return record

    def _rotate_locked(self) -> None:
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return
        # A line cap alone does not bound file size; cap by bytes as well.
        limit = min(self._keep_lines, max(5, self._max_bytes // 256))
        try:
            self.path.write_text("\n".join(lines[-limit:]) + "\n", encoding="utf-8")
        except OSError:
            pass

    def query(self, kind: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        if not self.path.exists():
            return []
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        records: List[Dict[str, Any]] = []
        for line in lines[-max(1, limit * 4):]:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if kind is not None and entry.get("kind") != kind:
                continue
            records.append(entry)
        return records[-limit:]

    def rejected(self, limit: int = 25) -> List[Dict[str, Any]]:
        return self.query("rejected", limit)

    def lessons(self, limit: int = 20) -> List[str]:
        """Short, human-readable lessons accumulated from failures/rejections."""
        collected: List[str] = []
        for entry in self.query("lesson", limit):
            text = (entry.get("payload") or {}).get("text")
            if isinstance(text, str) and text.strip():
                collected.append(text.strip())
        for entry in self.query("rejected", limit):
            payload = entry.get("payload") or {}
            name = payload.get("candidate") or payload.get("name") or "candidate"
            reason = payload.get("reason") or "no reason recorded"
            collected.append(f"{name}: {reason}")
        return collected[:limit]

    def stats(self) -> Dict[str, Any]:
        counts: Dict[str, int] = {}
        for entry in self.query(None, limit=10000):
            counts[str(entry.get("kind"))] = counts.get(str(entry.get("kind")), 0) + 1
        return {
            "path": str(self.path),
            "exists": self.path.exists(),
            "bytes": self.path.stat().st_size if self.path.exists() else 0,
            "counts": counts,
            "total": sum(counts.values()),
        }


_MEMORY: Optional[EvolutionMemory] = None
_LOCK = threading.Lock()


def get_evolution_memory() -> EvolutionMemory:
    global _MEMORY
    with _LOCK:
        if _MEMORY is None:
            _MEMORY = EvolutionMemory()
        return _MEMORY


def set_evolution_memory(memory: Optional[EvolutionMemory]) -> None:
    global _MEMORY
    with _LOCK:
        _MEMORY = memory
