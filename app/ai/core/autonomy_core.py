"""core/autonomy_core.py — the autonomous control core.

Every background intelligence in OMEGA NEXUS PRIME is optional and must not be
able to destabilise the application by itself. This core is the single place
that enforces that:

    * one bounded worker pool, one bounded queue, no unbounded thread creation;
    * duplicate task prevention by task key;
    * an explicit permission policy — research/report work is autonomous, any
      production integration needs human approval;
    * per-engine lifecycle with failure isolation: one engine failing to start or
      raising during stop never prevents the others from running;
    * a bounded audit trail of every action and refusal.

It does not import any engine at module load. Engines are registered lazily so a
missing optional dependency degrades that engine only.
"""

from __future__ import annotations

import json
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Set

from app.ai.core import security_gateway
from app.ai.core.user_paths import get_user_data_dir

AUDIT_PATH = get_user_data_dir() / "evolution" / "autonomy_audit.jsonl"
AUDIT_MAX_BYTES = 512 * 1024
AUDIT_KEEP_LINES = 800
DEFAULT_WORKERS = 2
DEFAULT_QUEUE_SIZE = 16


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class PermissionDenied(RuntimeError):
    """Raised when an action exceeds the current autonomy policy."""


class AutonomyPolicy:
    """Autonomous actions vs actions that always require the user."""

    AUTONOMOUS: Set[str] = {
        "diagnose",
        "research",
        "read_public_docs",
        "analyze_source",
        "evaluate",
        "propose",
        "lab_create",
        "lab_write",
        "lab_validate",
        "lab_test",
        "report",
        "backup_create",
        "backup_verify",
    }
    APPROVAL_REQUIRED: Set[str] = {
        "integrate",
        "deploy",
        "publish",
        "modify_security",
        "replace_credentials",
        "delete_user_data",
        "disable_security",
        "restore_production",
    }

    def check(self, action: str) -> tuple[bool, str]:
        name = str(action or "").strip().lower()
        if name in self.APPROVAL_REQUIRED:
            return False, f"'{name}' requires explicit user approval."
        if name in self.AUTONOMOUS:
            return True, "allowed autonomously"
        return False, f"Unknown action '{name}' is denied by default."

    def require(self, action: str) -> None:
        allowed, reason = self.check(action)
        if not allowed:
            raise PermissionDenied(reason)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "autonomous": sorted(self.AUTONOMOUS),
            "approval_required": sorted(self.APPROVAL_REQUIRED),
            "default_deny": True,
        }


@dataclass
class EngineRecord:
    name: str
    instance: Any = None
    priority: int = 50
    started: bool = False
    start_error: str = ""
    stop_error: str = ""
    last_error: str = ""
    started_at: float = 0.0

    def as_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "priority": self.priority,
            "started": self.started,
            "start_error": self.start_error,
            "stop_error": self.stop_error,
            "last_error": self.last_error,
            "started_at": self.started_at,
        }


@dataclass
class TaskRecord:
    key: str
    submitted_at: float
    state: str = "queued"
    error: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return {
            "key": self.key,
            "submitted_at": self.submitted_at,
            "state": self.state,
            "error": self.error,
        }


class AutonomousControlCore:
    """Bounded concurrency, deduplication, permissions and audit."""

    def __init__(
        self,
        *,
        policy: Optional[AutonomyPolicy] = None,
        max_workers: int = DEFAULT_WORKERS,
        queue_size: int = DEFAULT_QUEUE_SIZE,
        audit_path: Optional[Path] = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.policy = policy or AutonomyPolicy()
        self.max_workers = max(1, int(max_workers))
        self.queue_size = max(1, int(queue_size))
        self.audit_path = Path(audit_path) if audit_path else AUDIT_PATH
        self._clock = clock
        self._engines: Dict[str, EngineRecord] = {}
        self._tasks: Dict[str, TaskRecord] = {}
        self._active: Set[str] = set()
        self._lock = threading.RLock()
        self._slots = threading.BoundedSemaphore(self.queue_size)
        self._executor: Optional[ThreadPoolExecutor] = None
        self._started = False
        self._stopping = False

    # ── audit ───────────────────────────────────────────────────────────
    def _audit(self, event: str, payload: Optional[Dict[str, Any]] = None) -> None:
        record = {
            "at": self._clock(),
            "at_iso": _iso(self._clock()),
            "event": str(event)[:80],
            "payload": payload or {},
        }
        try:
            self.audit_path.parent.mkdir(parents=True, exist_ok=True)
            if self.audit_path.exists() and self.audit_path.stat().st_size > AUDIT_MAX_BYTES:
                try:
                    lines = self.audit_path.read_text(encoding="utf-8").splitlines()
                    self.audit_path.write_text(
                        "\n".join(lines[-AUDIT_KEEP_LINES:]) + "\n", encoding="utf-8"
                    )
                except OSError:
                    pass
            with self.audit_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, default=str) + "\n")
        except OSError:
            pass

    def audit_tail(self, limit: int = 20) -> List[Dict[str, Any]]:
        if not self.audit_path.exists():
            return []
        try:
            lines = self.audit_path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        if not lines:
            return []
        records = []
        for line in lines[-max(1, limit):]:
            try:
                records.append(json.loads(line))
            except ValueError:
                continue
        return records

    # ── engine lifecycle ────────────────────────────────────────────────
    def register_engine(
        self,
        name: str,
        instance: Any = None,
        *,
        priority: int = 50,
    ) -> EngineRecord:
        record = EngineRecord(name=str(name), instance=instance, priority=int(priority))
        with self._lock:
            self._engines[record.name] = record
        self._audit("engine_registered", {"name": record.name, "priority": record.priority})
        return record

    def start(self) -> Dict[str, Any]:
        with self._lock:
            if self._started:
                return self.snapshot()
            self._started = True
            self._stopping = False
            self._executor = ThreadPoolExecutor(
                max_workers=self.max_workers, thread_name_prefix="omega-autonomy"
            )
        ordered = sorted(self._engines.values(), key=lambda r: r.priority)
        for record in ordered:
            self._start_engine(record)
        self._audit("core_started", {"engines": [r.name for r in ordered]})
        return self.snapshot()

    def _start_engine(self, record: EngineRecord) -> None:
        starter = getattr(record.instance, "start", None)
        if not callable(starter):
            record.started = record.instance is not None
            return
        try:
            result = starter()
            record.started = result is not False
            record.started_at = self._clock()
        except Exception as exc:
            record.started = False
            record.start_error = f"{type(exc).__name__}: {exc}"
            self._audit("engine_start_failed", {"name": record.name, "error": record.start_error})

    def stop(self, timeout: float = 5.0) -> Dict[str, Any]:
        with self._lock:
            if not self._started:
                return self.snapshot()
            self._stopping = True
        ordered = sorted(self._engines.values(), key=lambda r: r.priority, reverse=True)
        for record in ordered:
            stopper = getattr(record.instance, "stop", None)
            if callable(stopper):
                try:
                    stopper()
                except Exception as exc:
                    record.stop_error = f"{type(exc).__name__}: {exc}"
                    self._audit("engine_stop_failed", {"name": record.name, "error": record.stop_error})
            record.started = False
        executor = self._executor
        if executor is not None:
            executor.shutdown(wait=True, cancel_futures=True)
        with self._lock:
            self._executor = None
            self._started = False
            self._active.clear()
        self._audit("core_stopped", {})
        return self.snapshot()

    # ── tasks ───────────────────────────────────────────────────────────
    def submit(
        self,
        task_key: str,
        fn: Callable[..., Any],
        *args: Any,
        action: str = "",
        **kwargs: Any,
    ) -> Optional[Future]:
        """Queue work once per key. Returns None when refused or duplicated."""
        key = str(task_key)
        if not key:
            raise ValueError("task_key is required")
        if action:
            allowed, reason = self.policy.check(action)
            if not allowed:
                self._audit("task_denied", {"key": key, "action": action, "reason": reason})
                raise PermissionDenied(reason)
            # The native security gateway is authoritative for the security-sensitive subset of
            # actions.  A denial cannot be overridden by the autonomy policy.
            decision = security_gateway.check_action(
                action, engine="autonomy_core", target=key
            )
            if not decision.allowed:
                self._audit(
                    "task_denied",
                    {
                        "key": key,
                        "action": action,
                        "reason": decision.reason,
                        "decision": decision.decision,
                        "operation_id": decision.operation_id,
                    },
                )
                raise security_gateway.SecurityDenied(decision)
        with self._lock:
            if self._stopping or self._executor is None:
                self._audit("task_rejected", {"key": key, "reason": "core not running"})
                return None
            if key in self._active:
                self._audit("task_duplicate", {"key": key})
                return None
            if not self._slots.acquire(blocking=False):
                self._audit("task_rejected", {"key": key, "reason": "queue full"})
                return None
            self._active.add(key)
            record = TaskRecord(key=key, submitted_at=self._clock())
            self._tasks[key] = record
            executor = self._executor

        future = executor.submit(self._run_task, key, fn, args, kwargs)
        future.add_done_callback(lambda _f: self._finish(key))
        return future

    def _run_task(self, key: str, fn: Callable[..., Any], args: tuple, kwargs: dict) -> Any:
        with self._lock:
            record = self._tasks.get(key)
            if record:
                record.state = "running"
        try:
            result = fn(*args, **kwargs)
            with self._lock:
                if record:
                    record.state = "done"
            return result
        except Exception as exc:
            with self._lock:
                if record:
                    record.state = "failed"
                    record.error = f"{type(exc).__name__}: {exc}"[:300]
            self._audit("task_failed", {"key": key, "error": f"{type(exc).__name__}"})
            return None
        finally:
            pass

    def _finish(self, key: str) -> None:
        with self._lock:
            self._active.discard(key)
            try:
                self._slots.release()
            except ValueError:
                pass

    def wait_for(self, future: Optional[Future], timeout: float = 30.0) -> Any:
        if future is None:
            return None
        try:
            return future.result(timeout=timeout)
        except Exception:
            return None

    def cancel(self, task_key: str) -> bool:
        with self._lock:
            record = self._tasks.get(task_key)
        if record and record.state == "queued":
            record.state = "cancelled"
            self._active.discard(task_key)
            self._audit("task_cancelled", {"key": task_key})
            return True
        return False

    def pending(self) -> List[str]:
        with self._lock:
            return [k for k, r in self._tasks.items() if r.state in {"queued", "running"}]

    # ── health ──────────────────────────────────────────────────────────
    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            engines = [r.as_dict() for r in self._engines.values()]
            active = sorted(self._active)
            tasks = [r.as_dict() for r in self._tasks.values() if r.state in {"queued", "running"}]
            return {
                "running": self._started,
                "workers": self.max_workers,
                "queue_size": self.queue_size,
                "engines": engines,
                "healthy_engines": sum(1 for e in engines if e["started"]),
                "active_tasks": active,
                "pending_tasks": tasks,
                "policy": self.policy.as_dict(),
            }


_CORE: Optional[AutonomousControlCore] = None
_LOCK = threading.Lock()


def get_control_core() -> AutonomousControlCore:
    global _CORE
    with _LOCK:
        if _CORE is None:
            _CORE = AutonomousControlCore()
        return _CORE


def set_control_core(core: Optional[AutonomousControlCore]) -> None:
    global _CORE
    with _LOCK:
        _CORE = core


def register_default_engines(core: Optional[AutonomousControlCore] = None) -> AutonomousControlCore:
    """Wire the shipping engines. Each import is guarded and additive."""
    core = core or get_control_core()
    try:
        from app.ai.core.heal_intelligence import get_heal_intelligence
    except Exception:
        pass
    else:
        core.register_engine("heal_intelligence", get_heal_intelligence(), priority=10)

    try:
        from app.ai.core.evolution.engine import get_evolution_engine
    except Exception:
        return core

    core.register_engine("evolution_engine", get_evolution_engine(), priority=30)
    return core
