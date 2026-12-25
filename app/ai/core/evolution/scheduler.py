"""core/evolution/scheduler.py — continuous, resource-aware research scheduling.

The scheduler is a single daemon thread with an Event-based wait. It never runs
research while paused, offline, or under resource pressure, and it persists the
last run so a restart does not re-research immediately.

Research is a background convenience: nothing here may block the UI or the voice
loop, and every failure is recorded as a skipped run instead of raised.
"""

from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

from app.ai.core import security_gateway
from app.ai.core.user_paths import get_user_data_dir

STATE_PATH = get_user_data_dir() / "evolution" / "scheduler_state.json"
DEFAULT_INTERVAL_SECONDS = 6 * 3600.0
MIN_INTERVAL_SECONDS = 300.0


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _resource_ok() -> bool:
    try:
        import psutil

        memory = psutil.virtual_memory()
        if memory.percent >= 85.0:
            return False
        battery = getattr(psutil, "sensors_battery", lambda: None)()
        if battery is not None and getattr(battery, "percent", 100) < 15 and not battery.power_plugged:
            return False
        return True
    except Exception:
        return True


@dataclass
class SchedulerState:
    paused: bool = False
    paused_reason: str = ""
    last_run: float = 0.0
    last_capability: str = ""
    runs: int = 0
    skips: int = 0

    def as_dict(self) -> Dict[str, Any]:
        return {
            "paused": self.paused,
            "paused_reason": self.paused_reason,
            "last_run": self.last_run,
            "last_run_iso": _iso(self.last_run) if self.last_run else "",
            "last_capability": self.last_capability,
            "runs": self.runs,
            "skips": self.skips,
        }


class EvolutionScheduler:
    """One worker, explicit intervals, no implicit network at construction."""

    def __init__(
        self,
        engine: Any,
        *,
        interval_seconds: float = DEFAULT_INTERVAL_SECONDS,
        capabilities: Optional[Sequence[str]] = None,
        state_path: Optional[Path] = None,
        clock: Callable[[], float] = time.time,
        resource_guard: Callable[[], bool] = _resource_ok,
        offline: Optional[bool] = None,
    ) -> None:
        self.engine = engine
        self.interval_seconds = max(MIN_INTERVAL_SECONDS, float(interval_seconds))
        self.capabilities: List[str] = list(capabilities or [])
        self.state_path = Path(state_path) if state_path else STATE_PATH
        self._clock = clock
        self._resource_guard = resource_guard
        self._offline = offline
        self._state = SchedulerState()
        self._lock = threading.RLock()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._load_state()

    # ── persistence ─────────────────────────────────────────────────────
    def _load_state(self) -> None:
        if not self.state_path.exists():
            return
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        self._state = SchedulerState(
            paused=bool(data.get("paused", False)),
            paused_reason=str(data.get("paused_reason", "")),
            last_run=float(data.get("last_run", 0.0) or 0.0),
            last_capability=str(data.get("last_capability", "")),
            runs=int(data.get("runs", 0) or 0),
            skips=int(data.get("skips", 0) or 0),
        )

    def _save_state(self) -> None:
        try:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            self.state_path.write_text(
                json.dumps(self._state.as_dict(), indent=2), encoding="utf-8"
            )
        except OSError:
            pass

    # ── controls ────────────────────────────────────────────────────────
    def set_capabilities(self, capabilities: Sequence[str]) -> None:
        with self._lock:
            self.capabilities = [str(c).strip() for c in capabilities if str(c).strip()]

    def pause(self, reason: str = "user requested") -> None:
        with self._lock:
            self._state.paused = True
            self._state.paused_reason = str(reason)[:200]
            self._save_state()

    def resume(self) -> None:
        with self._lock:
            self._state.paused = False
            self._state.paused_reason = ""
            self._save_state()
        self._wake.set()

    def stop(self, timeout: float = 3.0) -> None:
        self._stop.set()
        self._wake.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)

    def start(self) -> bool:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            self._stop.clear()
            self._thread = threading.Thread(
                target=self._loop, name="evolution-scheduler", daemon=True
            )
            self._thread.start()
            return True

    def trigger(self, reason: str = "manual") -> bool:
        """Wake the worker; research still respects pause/offline/resource gates."""
        self._wake.set()
        return not self._state.paused

    # ── execution ───────────────────────────────────────────────────────
    def _due(self, now: float) -> bool:
        return (now - self._state.last_run) >= self.interval_seconds

    def _offline_now(self) -> bool:
        if self._offline is not None:
            return bool(self._offline)
        return bool(getattr(getattr(self.engine, "researcher", None), "offline", False))

    def run_once(self, reason: str = "scheduled") -> Dict[str, Any]:
        """Execute one research cycle. Never raises for expected conditions."""
        with self._lock:
            if self._state.paused:
                self._state.skips += 1
                self._save_state()
                return {"ran": False, "reason": "paused"}
            if not self.capabilities:
                self._state.skips += 1
                self._save_state()
                return {"ran": False, "reason": "no capabilities configured"}
            if self._offline_now():
                self._state.skips += 1
                self._save_state()
                return {"ran": False, "reason": "offline"}
            try:
                if not self._resource_guard():
                    self._state.skips += 1
                    self._save_state()
                    return {"ran": False, "reason": "resource pressure"}
            except Exception:
                pass
            capability = self.capabilities[self._state.runs % len(self.capabilities)]
            # The scheduler owns a network boundary: a security-policy denial stops
            # the cycle before any provider adapter is invoked.
            try:
                security_gateway.require(
                    "network_research",
                    engine="evolution_scheduler",
                    target=capability,
                    evidence={"reason": reason},
                )
            except security_gateway.SecurityDenied as exc:
                self._state.skips += 1
                self._save_state()
                try:
                    self.engine.memory.record(
                        "scheduler_security_denied",
                        {
                            "capability": capability,
                            "decision": exc.decision.decision,
                            "reason": exc.decision.reason,
                            "operation_id": exc.decision.operation_id,
                        },
                    )
                except Exception:
                    pass
                return {
                    "ran": False,
                    "reason": "security denied",
                    "capability": capability,
                    "decision": exc.decision.decision,
                }
            self._state.last_run = self._clock()
            self._state.last_capability = capability
            self._state.runs += 1
            self._save_state()

        try:
            result = self.engine.research(capability)
            return {"ran": True, "reason": reason, "capability": capability, "result": result}
        except Exception as exc:
            try:
                self.engine.memory.record(
                    "scheduler_error",
                    {"capability": capability, "error": f"{type(exc).__name__}: {exc}"},
                )
            except Exception:
                pass
            return {"ran": False, "reason": f"error: {type(exc).__name__}", "capability": capability}

    def _loop(self) -> None:
        # Initial delay keeps startup responsive; the first scheduled research
        # happens after one interval (or immediately on an explicit trigger).
        while not self._stop.is_set():
            wait_for = max(1.0, min(self.interval_seconds, 300.0))
            self._wake.wait(timeout=wait_for)
            self._wake.clear()
            if self._stop.is_set():
                break
            now = self._clock()
            triggered = now - self._state.last_run < 1.0
            if self._due(now) or triggered:
                self.run_once("scheduled" if self._due(now) else "triggered")

    # ── status ──────────────────────────────────────────────────────────
    def snapshot(self) -> Dict[str, Any]:
        now = self._clock()
        with self._lock:
            state = self._state.as_dict()
            next_run = (
                state["last_run"] + self.interval_seconds
                if state["last_run"]
                else now + self.interval_seconds
            )
            return {
                **state,
                "running": bool(self._thread and self._thread.is_alive()),
                "interval_seconds": self.interval_seconds,
                "capabilities": list(self.capabilities),
                "next_run_in_seconds": max(0.0, round(next_run - now, 1)),
                "offline": self._offline_now(),
            }
