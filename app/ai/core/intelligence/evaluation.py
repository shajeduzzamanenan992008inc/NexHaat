"""Compact, evidence-backed records for significant intelligence tasks.

The record deliberately stores observable decisions and results, never hidden
model reasoning. A model answer is ``completed_unverified`` until an actual
verification procedure reports success.
"""
from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class TaskEvaluation:
    task_id: str
    objective: str
    plan: list[dict] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    evidence: list[dict] = field(default_factory=list)
    executed_operations: list[dict] = field(default_factory=list)
    execution_results: list[dict] = field(default_factory=list)
    verification_results: list[dict] = field(default_factory=list)
    confidence: float | None = None
    known_limitations: list[str] = field(default_factory=list)
    final_status: str = "unverified"
    created_at: float = field(default_factory=time.time)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def from_result(task_id: str, objective: str, result: dict) -> TaskEvaluation:
    """Summarise an observable result without treating model assertions as proof."""
    result = result if isinstance(result, dict) else {"text": str(result)}
    ok = bool(result.get("ok"))
    chosen = str(result.get("chosen") or "")
    verification = result.get("verified")
    if verification is None:
        verification = result.get("verification")
    if isinstance(verification, dict):
        checks = [dict(verification)]
        actually_verified = verification.get("ok") is True
    elif verification is True:
        checks = [dict(ok=True, method="capability verifier")]
        actually_verified = True
    elif verification is False:
        checks = [dict(ok=False, method="capability verifier",
                       detail=str(result.get("error") or "failed"))]
        actually_verified = False
    else:
        checks, actually_verified = [], False
    operations = []
    if chosen in {"capability", "tool"}:
        operations.append(dict(name=str(result.get("capability") or result.get("tool") or ""),
                               status="succeeded" if ok else "failed"))
    if result.get("task_id"):
        operations.append(dict(name="background_task", task_id=str(result["task_id"]),
                               status="submitted" if ok else "failed"))
    limitations = []
    if not actually_verified and ok:
        limitations.append("No independent result verification was reported.")
    if result.get("error"):
        limitations.append(str(result["error"])[:500])
    route = result.get("routing") or {}
    evidence = ([dict(kind="routing", provider=str(route.get("provider") or ""),
                      tier=str(route.get("tier") or ""),
                      local_only=bool(route.get("local_only", False)))] if route else [])
    status = ("verified" if ok and actually_verified else
              "completed_unverified" if ok else "failed")
    return TaskEvaluation(
        task_id=str(task_id), objective=str(objective or "")[:1200], evidence=evidence,
        executed_operations=operations,
        execution_results=[dict(ok=ok, error=str(result.get("error") or "")[:500])],
        verification_results=checks, known_limitations=limitations,
        final_status=status)


class EvaluationLedger:
    """Bounded local JSONL ledger; callers can inject a temporary path in tests."""

    MAX_BYTES = 1_000_000
    MAX_RECORDS = 1000
    _lock = threading.RLock()

    def __init__(self, path: str | Path | None = None):
        if path is None:
            from app.ai.core.user_paths import get_user_data_dir
            path = get_user_data_dir() / "intelligence" / "task_evaluations.jsonl"
        self.path = Path(path)

    def append(self, record: TaskEvaluation | dict) -> dict:
        try:
            data = record.as_dict() if isinstance(record, TaskEvaluation) else dict(record)
            payload = (json.dumps(data, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
            with self._lock:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                previous = self.path.read_bytes() if self.path.exists() else b""
                if len(previous) + len(payload) > self.MAX_BYTES:
                    lines = previous.decode("utf-8", errors="replace").splitlines()
                    kept = lines[-(self.MAX_RECORDS - 1):]
                    previous = ("\n".join(kept) + ("\n" if kept else "")).encode("utf-8")
                    while previous and len(previous) + len(payload) > self.MAX_BYTES:
                        lines = previous.decode("utf-8", errors="replace").splitlines()[1:]
                        previous = ("\n".join(lines) + ("\n" if lines else "")).encode("utf-8")
                temp = self.path.with_name(self.path.name + ".tmp")
                temp.write_bytes(previous + payload)
                os.replace(temp, self.path)
            return {"ok": True, "path": str(self.path)}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    def read(self, limit: int = 100) -> list[dict]:
        if not self.path.exists():
            return []
        rows = []
        with self._lock:
            for line in self.path.read_text(encoding="utf-8").splitlines()[-max(1, int(limit)):]:
                try:
                    value = json.loads(line)
                    if isinstance(value, dict):
                        rows.append(value)
                except ValueError:
                    continue
        return rows
