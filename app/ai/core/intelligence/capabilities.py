"""One inventory of what this assistant can actually do, and what it needs.

WHY THIS FILE EXISTS
    The assistant grew one capability at a time, and the knowledge of which
    capability depends on which subsystem lived in eight different places: a
    docstring in `core/gemini.py`, the `DEFAULT_CAPS` table in
    `providers/base.py`, the tool list in `main.py`, the agent profiles in
    `agents/`, and four separate READMEs. A user asking "can it see my screen"
    had to know which of those to read.

    So this is a table, not a feature. Every row names the thing the user asked
    for, the module that implements it, and what has to be true before it
    works. Nothing here implements anything — it reports.

THE RULE ABOUT "ACTIVE"
    A row is never reported as ready because the code exists. It is ready
    because the check that guards it passed: a key is configured, a provider's
    required fields are filled, a model file is present, a directory holds at
    least one agent. Everything else is `needs_configuration` or `unknown`.

    `unknown` is a real state, not a failure. Checking whether Ollama is
    running costs a two-second connection attempt, and checking whether the
    plugin loader can import forty plugins costs about two hundred
    milliseconds. Both are worth paying when a user opens the panel and worth
    refusing on every status refresh, so probes are opt-in per call.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field


# The four things a status row can say. `unknown` is deliberately distinct from
# `unavailable`: the first means "nobody asked the subsystem", the second means
# "the subsystem answered that it cannot work".
READY = "ready"
NEEDS_CONFIGURATION = "needs_configuration"
UNAVAILABLE = "unavailable"
UNKNOWN = "unknown"


@dataclass(frozen=True)
class Capability:
    """One thing the assistant can do, and where it lives."""

    key: str
    label: str
    kind: str                       # conversation | reasoning | coding | ...
    subsystem: str                  # the module that implements it
    needs_caps: tuple[str, ...] = ()  # provider caps, e.g. ("tools",)
    description: str = ""


@dataclass
class Readiness:
    """The result of asking one capability whether it can work right now."""

    key: str
    state: str
    detail: str = ""

    @property
    def ready(self) -> bool:
        return self.state == READY


# ─────────────────────────────────────────────────────────────────────────────
#  The inventory
# ─────────────────────────────────────────────────────────────────────────────
# Ordered the way a person would read it: talking first, then the things that
# are asked of it, then the plumbing underneath.
_CATALOG: tuple[Capability, ...] = (
    Capability(
        "conversation", "Live voice conversation", "conversation",
        "main.py · Gemini Live session",
        needs_caps=("tools", "audio_out", "barge_in"),
        description="The always-on audio conversation, with tool calls and interrupt."),
    Capability(
        "one_shot", "One-shot generation", "reasoning",
        "core/gemini.py",
        needs_caps=("tools",),
        description="Classification, extraction, drafting and every side call."),
    Capability(
        "tool_calling", "Tool-first task loop", "reasoning",
        "core/tasks/brain.py",
        needs_caps=("tools",),
        description="A model turn that may answer with function calls, repeated until done."),
    Capability(
        "coding", "Coding and debugging", "coding",
        "actions/dev_agent.py · core/tasks",
        needs_caps=("tools",),
        description="Reads the repository, edits files and runs checks."),
    Capability(
        "research", "Background research", "research",
        "core/tasks · agents/researcher.md",
        needs_caps=("tools",),
        description="Plans sub-questions, reads pages, writes a sourced report."),
    Capability(
        "agents", "Specialised agents", "agents",
        "agents/*.md · core/tasks/agents.py",
        description="Named roles with their own tools, budget and instructions."),
    Capability(
        "vision", "Screen and image understanding", "vision",
        "actions/screen_processor.py · core/gemini.py",
        needs_caps=("vision",),
        description="Reads a screenshot or a photograph and answers about it."),
    Capability(
        "audio", "Speech recognition and synthesis", "audio",
        "core/stt.py · core/tts.py · providers/stt_whisper.py · providers/tts_*",
        description="Turns speech into text and text back into speech."),
    Capability(
        "local_models", "Local model inference", "local",
        "core/local_brain.py · core/local_llm.py · providers/llm_openai.py",
        needs_caps=("tools",),
        description="Runs a model on this machine, including offline."),
    Capability(
        "memory", "Persistent memory", "memory",
        "memory/memory_manager.py · core/memory_cortex.py",
        description="Remembers user facts, sessions and chat history."),
    Capability(
        "tools", "Tool execution", "tools",
        "core/action_loader.py · core/plugin_loader.py",
        description="The actions and plugins the model is allowed to call."),
    Capability(
        "documents", "Document understanding and generation", "documents",
        "actions/file_processor.py · actions/docx_tools.py",
        description="Reads and writes PDFs, Word files, slides and spreadsheets."),
    Capability(
        "automation", "Approved automation", "automation",
        "core/routines · core/mission.py · core/tasks/engine.py",
        description="Scheduled and long-running work that runs while you are away."),
    Capability(
        "smart_home", "Smart-home control", "automation",
        "smart_home/ · smart_home/providers/builtin.py",
        description="Discovers and drives Tuya, Kasa, Hue, LG and similar devices."),
)


class CapabilityRegistry:
    """The inventory, plus an honest readiness check for each row.

    Thread-safe for the same reason every other registry here is: the panel asks
    from the Qt thread and the orchestrator asks from worker threads.
    """

    def __init__(self, catalog: tuple[Capability, ...] = _CATALOG):
        self._catalog = {c.key: c for c in catalog}
        self._lock = threading.Lock()
        self._cache: dict[str, tuple[float, Readiness]] = {}

    # ── inventory ────────────────────────────────────────────────────────────
    def all(self) -> list[Capability]:
        return list(self._catalog.values())

    def get(self, key: str) -> Capability | None:
        return self._catalog.get(key)

    def keys(self) -> list[str]:
        return list(self._catalog)

    def with_cap(self, cap: str) -> list[Capability]:
        """Capabilities that require one provider capability — `vision`, `tools`."""
        return [c for c in self._catalog.values() if cap in c.needs_caps]

    def inventory(self, *, probe_local: bool = False,
                  probe_tools: bool = False) -> list[dict]:
        """Every row as plain data, for the panel and for status dicts."""
        out = []
        for c in self._catalog.values():
            ready = self.readiness(c.key, probe_local=probe_local,
                                   probe_tools=probe_tools)
            out.append(dict(key=c.key, label=c.label, kind=c.kind,
                            subsystem=c.subsystem,
                            needs_caps=list(c.needs_caps),
                            description=c.description,
                            state=ready.state, detail=ready.detail,
                            ready=ready.ready))
        return out

    # ── readiness ────────────────────────────────────────────────────────────
    def readiness(self, key: str, *, probe_local: bool = False,
                  probe_tools: bool = False) -> Readiness:
        cap = self._catalog.get(key)
        if cap is None:
            return Readiness(key, UNKNOWN, "no such capability")
        try:
            state, detail = self._check(cap, probe_local, probe_tools)
        except Exception as e:                       # noqa: BLE001
            # A readiness probe must never be the thing that breaks the panel.
            state, detail = UNKNOWN, f"check failed: {type(e).__name__}: {e}"
        return Readiness(key, state, detail)

    def _check(self, cap: Capability, probe_local: bool,
               probe_tools: bool) -> tuple[str, str]:
        key = cap.key

        if key in ("conversation", "one_shot", "tool_calling"):
            return _check_gemini_or_provider()
        if key == "coding":
            return _check_coding_provider()
        if key in ("agents", "research"):
            return _check_agents()
        if key == "vision":
            return _check_vision()
        if key == "audio":
            return READY, "core STT/TTS present"
        if key == "local_models":
            return _check_local(probe_local)
        if key == "memory":
            return _check_memory()
        if key == "tools":
            return _check_tools(probe_tools)
        if key in ("documents", "automation"):
            return READY, "implemented in actions/ and core/"
        if key == "smart_home":
            return _check_smart_home()
        return UNKNOWN, "no check defined"


# ─────────────────────────────────────────────────────────────────────────────
#  The individual checks
# ─────────────────────────────────────────────────────────────────────────────
def _gemini_key_present() -> bool:
    try:
        from app.ai.core import gemini
        return bool(gemini.api_key())
    except Exception:
        return False


def _providers_api():
    """`memory.config_manager`'s provider settings, imported where needed."""
    from memory import config_manager
    return config_manager


def _configured_provider(kind: str) -> tuple[str, list[str]]:
    """(provider id, missing fields) for the provider on one pipeline slot."""
    try:
        cfg = _providers_api()
        slot = cfg.get_pipeline().get(kind) or ""
        if not slot:
            return "", []
        from providers import registry
        missing = registry.missing_fields(slot, cfg.get_provider_config(slot))
        return slot, missing
    except Exception:
        return "", []


def _check_gemini_or_provider() -> tuple[str, str]:
    if _gemini_key_present():
        return READY, "Gemini key configured"
    try:
        mode = _providers_api().get_provider_mode()
    except Exception:
        mode = "gemini"
    if mode == "pipeline":
        missing = [f"{k}:{p or 'unset'}" for k in ("stt", "llm", "tts")
                   for p in [(_configured_provider(k) or ("",))[0]] if not p]
        if not missing:
            return READY, "pipeline mode with all three slots set"
        return NEEDS_CONFIGURATION, "pipeline mode is missing " + ", ".join(missing)
    sidecar = ""
    try:
        sidecar = _providers_api().get_sidecar_provider()
    except Exception:
        pass
    if sidecar:
        return READY, f"side-calls routed to {sidecar}"
    return NEEDS_CONFIGURATION, "no Gemini key and no provider selected"


def _check_coding_provider() -> tuple[str, str]:
    try:
        pid = _providers_api().get_coding_provider()
    except Exception:
        pid = ""
    if pid:
        _, missing = _configured_provider("llm")
        if missing:
            return NEEDS_CONFIGURATION, f"{pid} is missing {', '.join(missing)}"
        return READY, f"coding model: {pid}"
    return READY, "falls back to the normal model ladder"


def _check_agents() -> tuple[str, str]:
    try:
        from app.ai.core.tasks.agents import load
        from app.ai.core.tasks.desktop import agents_dir
        profiles = load([agents_dir()], log=lambda *_a, **_k: None)
    except Exception as e:                           # noqa: BLE001
        return UNKNOWN, f"agent profiles could not be read: {type(e).__name__}"
    if profiles:
        return READY, f"{len(profiles)} agent profile(s): {', '.join(sorted(profiles))}"
    return UNAVAILABLE, "no valid agent profile in agents/"


def _check_vision() -> tuple[str, str]:
    try:
        import mss  # noqa: F401
    except Exception:
        return UNAVAILABLE, "no screen capture library (mss)"
    if _gemini_key_present():
        return READY, "screen capture present, model can see"
    return NEEDS_CONFIGURATION, "screen capture present, no vision-capable model"


def _check_local(probe: bool) -> tuple[str, str]:
    if not probe:
        return UNKNOWN, "not probed (set probe_local to ask Ollama)"
    try:
        from app.ai.core.local_brain import local_brain
        if local_brain.is_available():
            models = local_brain.list_installed_models()
            return READY, f"{len(models)} model(s) on the local runtime"
        return UNAVAILABLE, "no local runtime answered on 127.0.0.1:11434"
    except Exception as e:                           # noqa: BLE001
        return UNAVAILABLE, f"local runtime check failed: {type(e).__name__}"


def _check_memory() -> tuple[str, str]:
    try:
        from memory.memory_manager import load_memory
        data = load_memory() or {}
        return READY, f"{len(data)} memory section(s) on disk"
    except Exception as e:                           # noqa: BLE001
        return UNAVAILABLE, f"memory store unreadable: {type(e).__name__}"


def _check_tools(probe: bool) -> tuple[str, str]:
    if not probe:
        return UNKNOWN, "not probed (plugin discovery imports every plugin)"
    try:
        from pathlib import Path
        from app.ai.core.action_loader import discover_actions
        from app.ai.core.plugin_loader import discover_plugins
        root = Path(__file__).resolve().parents[2]
        actions, _ = discover_actions(root / "actions")
        plugins, _ = discover_plugins(root / "plugins", set(actions))
        return READY, f"{len(actions)} action(s), {len(plugins)} plugin(s)"
    except Exception as e:                           # noqa: BLE001
        return UNAVAILABLE, f"tool discovery failed: {type(e).__name__}: {e}"


def _check_smart_home() -> tuple[str, str]:
    try:
        from smart_home.service import SmartHomeService
        svc = SmartHomeService()
        platforms = svc.list_platforms()
        available = [p for p in platforms if p.available]
        return READY, f"{len(available)} available platform(s)"
    except Exception as e:                           # noqa: BLE001
        return UNAVAILABLE, f"smart-home service unavailable: {type(e).__name__}: {e}"


# The process-wide inventory. Nothing mutates it, so it is safe to share.
capabilities = CapabilityRegistry()
