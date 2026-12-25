"""Provider discovery, health and settings — behind one interface.

WHAT WAS ALREADY HERE, AND WHAT WAS MISSING
    `providers/registry.py` can list provider modules and build one.
    `memory/config_manager.py` can read and write the settings. `gui/providers_panel.py`
    can draw a form from a provider's declaration. All three are good, and all
    three are separate: nothing in the app could answer "which models are
    available, which one will be used, and is it working" without stitching
    those three together at the call site.

    That stitching is this file. It adds no new provider mechanism and no new
    configuration file. It is the read side of what already exists, shaped so
    the orchestrator and the settings panel ask the same question once.

THE HONESTY RULE
    `active` means "the user selected this and its required fields are filled".
    It does NOT mean the endpoint answered — that costs a network round trip
    and is what `AIHealthMonitor.probe()` exists for. The panel says
    "configured" and "last probe failed" separately, because collapsing them is
    how a settings screen ends up claiming a dead server is online.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any

# Kinds a provider can be, in the order the conversation uses them.
KINDS = ("stt", "llm", "tts", "engine")


@dataclass
class ProviderInfo:
    id: str
    kind: str
    label: str
    note: str = ""
    local: bool | None = None          # None = the provider does not say
    available: bool = True             # its dependencies are installed
    configured: bool = True            # required fields are filled
    missing: list[str] = field(default_factory=list)
    selected_for: list[str] = field(default_factory=list)   # slots it serves
    active: bool = False               # selected AND configured
    error: str = ""

    def as_dict(self) -> dict:
        return dict(id=self.id, kind=self.kind, label=self.label, note=self.note,
                    local=self.local, available=self.available,
                    configured=self.configured, missing=list(self.missing),
                    selected_for=list(self.selected_for), active=self.active,
                    error=self.error)


class ModelProviderRegistry:
    """Every model provider this install can see, with its real state.

    Discovery is lazy and cached: importing three TTS providers to draw a list
    costs hundreds of milliseconds and loads nothing anyone asked for, so the
    panel's first open pays it and later asks are free. `reset()` is what the
    panel calls after APPLY, which is also when `providers.registry.reset()`
    drops its built instances.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._infos: dict[tuple[str, str], ProviderInfo] = {}
        self._loaded = False

    def reset(self) -> None:
        with self._lock:
            self._infos.clear()
            self._loaded = False
        try:
            from providers import registry
            registry.reset()
        except Exception:
            pass

    # ── discovery ────────────────────────────────────────────────────────────
    def discover(self, kind: str = "", *, refresh: bool = False) -> list[ProviderInfo]:
        """Providers of one kind (or all), each with its configuration state."""
        with self._lock:
            if not self._loaded or refresh:
                self._infos.clear()
                self._loaded = True
                self._load_all()
            return [i for i in self._infos.values() if not kind or i.kind == kind]

    def get(self, provider_id: str, kind: str = "") -> ProviderInfo | None:
        for info in self.discover(kind):
            if info.id == provider_id:
                return info
        return None

    def _load_all(self) -> None:
        try:
            from providers import registry
        except Exception as e:                       # noqa: BLE001
            # The package failing to import is information, not a crash: the
            # panel then shows one row explaining it instead of an empty list.
            self._infos[("", "llm")] = ProviderInfo(
                id="", kind="llm", label="providers package",
                error=f"{type(e).__name__}: {e}", available=False,
                configured=False, active=False)
            return

        cfg = _settings()
        slots = _slot_map(cfg)
        for kind in KINDS:
            for decl in registry.discover(kind):
                pid = decl.get("id") or ""
                if not pid:
                    continue
                # A catalog entry is a separate service with its own address,
                # key and privacy boundary. Discover each saved id as the
                # router sees it (for example openai_compat@ollama), rather
                # than collapsing local Ollama and hosted OpenRouter into one
                # ambiguous openai_compat row.
                catalog = decl.get("catalog") or ()
                services = ([(f"{pid}@{entry.get('id')}", entry)
                             for entry in catalog if entry.get("id")]
                            if catalog else [(pid, {})])
                for service_id, entry in services:
                    info = ProviderInfo(
                        id=service_id, kind=kind,
                        label=entry.get("label") or decl.get("label") or service_id,
                        note=entry.get("note") or decl.get("note") or "",
                        local=entry.get("local"),
                        available=bool(decl.get("_available", True)),
                    )
                    if info.available:
                        try:
                            stored = cfg.get_provider_config(service_id)
                            info.missing = registry.missing_fields(service_id, stored)
                        except Exception as e:       # noqa: BLE001
                            info.missing = [f"settings unreadable ({type(e).__name__})"]
                    info.configured = not info.missing
                    info.selected_for = [slot for slot, sid in slots.items()
                                         if sid == service_id]
                    info.active = bool(info.selected_for) and info.configured and info.available
                    self._infos[(kind, service_id)] = info

    # ── what is running ──────────────────────────────────────────────────────
    def active_engine(self) -> dict:
        """A plain description of what holds the conversation right now.

        Three shapes exist and the user is entitled to know which one they have:
        Gemini Live, a pipeline assembled from three providers, or a half-built
        pipeline that will fall back to Live until it is finished.
        """
        try:
            cfg = _settings()
            mode = cfg.get_provider_mode()
        except Exception:                            # noqa: BLE001
            return dict(kind="gemini", label="Gemini Live", detail="settings unreadable")

        if mode != "pipeline":
            return dict(kind="gemini", label="Gemini Live",
                        detail="the Live API holds the conversation")

        pipeline = dict(getattr(cfg, "get_pipeline", lambda: {})() or {})
        missing = [k for k in ("stt", "llm", "tts") if not pipeline.get(k)]
        if missing:
            return dict(kind="pipeline", label="Pipeline (incomplete)",
                        detail="missing " + ", ".join(missing),
                        slots=pipeline, complete=False)
        return dict(kind="pipeline", label="Provider pipeline",
                    detail=" · ".join(f"{k}: {v}" for k, v in pipeline.items()),
                    slots=pipeline, complete=True)

    def sidebar_provider(self) -> str:
        try:
            return _settings().get_sidecar_provider() or ""
        except Exception:                            # noqa: BLE001
            return ""


# ─────────────────────────────────────────────────────────────────────────────
#  Health
# ─────────────────────────────────────────────────────────────────────────────
@dataclass
class HealthRecord:
    subject: str                 # a model name, or "prov:<id>"
    ok: bool
    at: float                    # monotonic
    latency: float = 0.0
    error: str = ""

    def as_dict(self) -> dict:
        return dict(subject=self.subject, ok=self.ok, latency=round(self.latency, 3),
                    error=self.error, age=round(time.monotonic() - self.at, 1))


class AIHealthMonitor:
    """What has actually happened, not what the configuration claims.

    Two sources are merged because they answer different halves of the question:

      * `core/gemini.py` already rests a rung after a 429, a 404 or a 504, and
        that cooldown is the only place the app knows a model is unwell. It is
        read here rather than duplicated.
      * Every call made through the orchestrator is recorded, so "the last thing
        that ran, and how long it took" survives for the panel.

    Bounded on purpose: the last N records per subject, no unbounded growth on
    a day-long voice session.
    """

    _MAX = 5

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._records: dict[str, list[HealthRecord]] = {}

    def record(self, subject: str, ok: bool, latency: float = 0.0,
               error: str = "") -> None:
        with self._lock:
            bucket = self._records.setdefault(subject, [])
            bucket.insert(0, HealthRecord(subject, ok, time.monotonic(), latency, error))
            del bucket[self._MAX:]

    def last(self, subject: str) -> HealthRecord | None:
        with self._lock:
            bucket = self._records.get(subject) or []
            return bucket[0] if bucket else None

    def gemini_resting(self) -> dict[str, float]:
        """Models `core/gemini.py` has set aside, and for how much longer."""
        try:
            from app.ai.core import gemini
            now = time.monotonic()
            out: dict[str, float] = {}
            with gemini._cool_lock:                  # noqa: SLF001 — its own state
                for model, until in gemini._cooldown.items():
                    if until > now:
                        out[model] = round(until - now, 1)
            return out
        except Exception:                            # noqa: BLE001
            return {}

    def snapshot(self) -> dict:
        with self._lock:
            recent = {k: [r.as_dict() for r in v] for k, v in self._records.items()}
        resting = self.gemini_resting()
        healthy = [k for k, v in recent.items() if v and v[0]["ok"]]
        failing = [k for k, v in recent.items() if v and not v[0]["ok"]]
        return dict(
            recent=recent,
            resting=resting,
            healthy=sorted(healthy),
            failing=sorted(failing),
            # Stated plainly so nobody reads an empty `failing` list as proof
            # that everything works: nothing has been tried yet.
            attempted=bool(recent),
        )

    def probe(self, provider_id: str, *, timeout: float = 20.0) -> dict:
        """Ask one configured provider to answer, and report what happened.

        This is the only operation here that touches the network. It builds the
        provider exactly the way the runtime does, sends one short prompt and
        measures it. It is deliberately not called by `status()`.
        """
        started = time.monotonic()
        try:
            from memory.config_manager import get_provider_config
            from providers import registry
            cfg = get_provider_config(provider_id)
            missing = registry.missing_fields(provider_id, cfg)
            if missing:
                elapsed = time.monotonic() - started
                self.record(provider_id, False, elapsed,
                            "missing " + ", ".join(missing))
                return dict(ok=False, error="missing " + ", ".join(missing),
                            latency=round(elapsed, 3))
            inst = registry.build(provider_id, cfg)
            text, _calls = inst.complete(
                [{"role": "user", "content": "Reply with the single word: ok"}],
                tools=None, timeout=timeout)
            elapsed = time.monotonic() - started
            ok = bool((text or "").strip())
            self.record(provider_id, ok, elapsed, "" if ok else "empty answer")
            return dict(ok=ok, latency=round(elapsed, 3),
                        reply=(text or "").strip()[:80],
                        error="" if ok else "the provider returned an empty answer")
        except Exception as e:                       # noqa: BLE001
            elapsed = time.monotonic() - started
            err = f"{type(e).__name__}: {e}"
            self.record(provider_id, False, elapsed, err)
            return dict(ok=False, latency=round(elapsed, 3), error=err)


# ─────────────────────────────────────────────────────────────────────────────
#  Settings
# ─────────────────────────────────────────────────────────────────────────────
class UnifiedAISettings:
    """One read of every AI setting, and one write path back.

    A view, not a store. `memory/config_manager.py` still owns the file; this
    exists so a caller that wants "how is this install configured" makes one
    call instead of nine, and so saving is validated in one place.
    """

    _WRITERS = {
        "mode": "save_provider_mode",
        "sidecar": "save_sidecar_provider",
        "coding": "save_coding_provider",
    }

    def as_dict(self) -> dict:
        out: dict[str, Any] = dict(mode="gemini", pipeline={}, sidecar="",
                                   coding="", gemini_key=False, error="")
        try:
            from app.ai.core import gemini
            out["gemini_key"] = bool(gemini.api_key())
        except Exception:                            # noqa: BLE001
            pass
        try:
            cfg = _settings()
            out["mode"] = cfg.get_provider_mode()
            out["pipeline"] = cfg.get_pipeline()
            out["sidecar"] = cfg.get_sidecar_provider()
            out["coding"] = cfg.get_coding_provider()
        except Exception as e:                       # noqa: BLE001
            out["error"] = f"{type(e).__name__}: {e}"
        return out

    def save(self, **changes) -> dict:
        """Write the settings that were named. Unknown keys are refused, not ignored.

        Refusing rather than ignoring matters: a typo in a settings key that
        silently does nothing is the kind of bug that takes an afternoon to find.
        """
        unknown = [k for k in changes if k not in (*self._WRITERS, "pipeline")]
        if unknown:
            raise ValueError(f"unknown setting(s): {', '.join(sorted(unknown))}")
        cfg = _settings()
        if "mode" in changes:
            getattr(cfg, self._WRITERS["mode"])(str(changes["mode"]))
        if "sidecar" in changes:
            getattr(cfg, self._WRITERS["sidecar"])(str(changes["sidecar"]))
        if "coding" in changes:
            getattr(cfg, self._WRITERS["coding"])(str(changes["coding"]))
        if "pipeline" in changes:
            cfg.save_pipeline(**(changes["pipeline"] or {}))
        try:
            from providers import registry
            registry.reset()
        except Exception:
            pass
        return self.as_dict()


# ─────────────────────────────────────────────────────────────────────────────
#  Helpers
# ─────────────────────────────────────────────────────────────────────────────
def _settings():
    """`memory.config_manager`, imported on use.

    Not at module scope: this module is imported by `core.intelligence` at
    startup, and config_manager touches the filesystem. Lazy keeps the import
    of the intelligence package free.
    """
    from memory import config_manager
    return config_manager


def _slot_map(cfg) -> dict[str, str]:
    try:
        pipeline = dict(cfg.get_pipeline() or {})
    except Exception:                                # noqa: BLE001
        pipeline = {}
    try:
        pipeline.setdefault("llm_sidecar", cfg.get_sidecar_provider() or "")
        pipeline.setdefault("llm_coding", cfg.get_coding_provider() or "")
    except Exception:                                # noqa: BLE001
        pass
    return pipeline


# Process-wide singletons, matching every other registry in this package.
providers = ModelProviderRegistry()
health = AIHealthMonitor()
settings = UnifiedAISettings()
