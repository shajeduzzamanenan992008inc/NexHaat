"""core/evolution — OMEGA NEXUS PRIME Self-Evolution subsystem.

Public surface:

    get_evolution_engine()   research → analyse → evaluate → propose
    get_scheduler()          optional continuous research worker
    start_background()       start the scheduler (idempotent)
    stop_background()        stop it and persist state
    status_snapshot()        a JSON-safe dictionary for UI/API surfaces
    capability_inventory()   what OMEGA already ships

Design boundary: this package may research, analyse, evaluate and prototype.
It may not integrate. Nothing here writes to the production tree, and every
proposal is returned with ``requires_approval=True``.
"""

from __future__ import annotations

import os
import threading
from typing import Any, Dict, List, Optional, Sequence

from app.ai.core.evolution.engine import (
    EvolutionEngine,
    Proposal,
    get_evolution_engine,
    set_evolution_engine,
)
from app.ai.core.evolution.gaps import (
    CapabilityRegistry,
    GapAssessment,
    get_capability_registry,
    inventory as capability_inventory,
)
from app.ai.core.evolution.lab import DevelopmentLab, get_development_lab
from app.ai.core.evolution.memory import EvolutionMemory, get_evolution_memory
from app.ai.core.evolution.scheduler import EvolutionScheduler

__all__ = [
    "EvolutionEngine",
    "EvolutionMemory",
    "EvolutionScheduler",
    "DevelopmentLab",
    "CapabilityRegistry",
    "GapAssessment",
    "Proposal",
    "get_evolution_engine",
    "set_evolution_engine",
    "get_evolution_memory",
    "get_development_lab",
    "get_capability_registry",
    "capability_inventory",
    "get_scheduler",
    "set_scheduler",
    "start_background",
    "stop_background",
    "status_snapshot",
    "default_capability_queue",
]

_SCHEDULER: Optional[EvolutionScheduler] = None
_LOCK = threading.RLock()


def default_capability_queue(limit: int = 5) -> List[str]:
    """Capabilities that are declared in the inventory but whose module is absent.

    Researching a gap OMEGA claims to ship is useful; researching a capability
    that is already present is not. When the inventory is complete this returns
    an empty list and the scheduler stays idle until configured.
    """
    registry = get_capability_registry()
    present = registry.present()
    missing = [
        f"{cap.name}: {cap.summary}"
        for cap in registry.capabilities
        if not present.get(cap.name, False)
    ]
    return missing[: max(1, limit)]


def get_scheduler(
    *,
    interval_seconds: Optional[float] = None,
    capabilities: Optional[Sequence[str]] = None,
) -> EvolutionScheduler:
    global _SCHEDULER
    with _LOCK:
        if _SCHEDULER is None:
            try:
                configured = float(
                    os.environ.get("OMEGA_EVOLUTION_INTERVAL_SECONDS", "0") or 0
                )
            except ValueError:
                configured = 0.0
            _SCHEDULER = EvolutionScheduler(
                get_evolution_engine(),
                interval_seconds=interval_seconds or configured or 6 * 3600.0,
                capabilities=list(capabilities or []),
            )
        return _SCHEDULER


def set_scheduler(scheduler: Optional[EvolutionScheduler]) -> None:
    global _SCHEDULER
    with _LOCK:
        _SCHEDULER = scheduler


def start_background(
    *,
    capabilities: Optional[Sequence[str]] = None,
    interval_seconds: Optional[float] = None,
) -> Dict[str, Any]:
    """Start the research worker once. Safe to call from startup."""
    scheduler = get_scheduler(interval_seconds=interval_seconds)
    if capabilities is not None:
        scheduler.set_capabilities(capabilities)
    elif not scheduler.capabilities:
        scheduler.set_capabilities(default_capability_queue())

    try:
        from app.ai.core.heal_intelligence import safe_mode_state

        if safe_mode_state().get("active"):
            scheduler.pause("safe mode active")
            return {"started": False, "reason": "safe mode active", **scheduler.snapshot()}
    except Exception:
        pass

    started = scheduler.start()
    return {"started": started, **scheduler.snapshot()}


def stop_background() -> None:
    with _LOCK:
        scheduler = _SCHEDULER
    if scheduler is not None:
        scheduler.stop()


def status_snapshot() -> Dict[str, Any]:
    """JSON-safe status for UI and dashboard consumers."""
    try:
        engine_status = get_evolution_engine().status()
    except Exception as exc:
        engine_status = {"error": f"{type(exc).__name__}: {exc}"}
    with _LOCK:
        scheduler = _SCHEDULER
    scheduler_status = scheduler.snapshot() if scheduler is not None else {
        "running": False,
        "paused": False,
        "reason": "not started",
    }
    try:
        from app.ai.core.heal_intelligence import safe_mode_state

        safe_mode = safe_mode_state()
    except Exception:
        safe_mode = {"active": False}
    return {
        "engine": engine_status,
        "scheduler": scheduler_status,
        "inventory": capability_inventory(),
        "safe_mode": safe_mode,
        "auto_integration": False,
        "requires_approval": True,
    }
