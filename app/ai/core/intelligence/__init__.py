"""One intelligence layer over every AI subsystem this assistant already has.

    from core import intelligence as ai

    ai.ask("Summarise this log", task="reasoning")       # routed model call
    ai.ask_json(prompt, default={})                      # routed, parsed
    ai.handle("research solid-state batteries", player=p) # tool / agent / answer
    ai.status()                                          # what is actually working

WHY IT LOOKS LIKE THIS
    The assistant has one conversation engine (Gemini Live), one ladder for
    side calls (`core/gemini.py`), one task engine with agent profiles
    (`core/tasks/`), one tool system with two loaders, and two existing memory
    backends behind one application bridge, plus a
    provider package for everything non-Google. Every one of them works. What
    did not exist was a way to ask which of them should serve a request, and
    what state they are in — so each caller decided, and each caller decided
    slightly differently.

    This package is that decision, once. It adds no model, no vendor, no
    dependency and no second implementation of anything: `ask` ends in
    `core.gemini`, `handle` ends in `core/action_loader.py`,
    `core/plugin_loader.py` or `core/tasks/`, and `remember` ends in the shared
    `UnifiedMemoryBridge` over provenance-aware JSON and retained legacy SQLite.

WHAT IS DELIBERATELY NOT HERE
    The Gemini Live stream remains a specialized transport because it carries
    bidirectional audio. Desktop memory access uses the shared bridge. Desktop
    Live Voice tool calls use scoped declarations in the canonical asynchronous
    capability registry; provider selection and generated Live responses remain
    specialized transport responsibilities and are reported as integration gaps.

DESIGN RULES THIS PACKAGE FOLLOWS
    * Nothing is imported unless it is used. Provider modules, the config file,
      the tool registries and the agent files are all read on demand.
    * Nothing claims to work without a check. `status()` reports `unknown`
      rather than `ready` when a probe was not asked for.
    * Public functions preserve their documented result shape and surface
      failures explicitly rather than claiming that a fallback succeeded.
"""
from __future__ import annotations

from app.ai.core.intelligence import (
    agents,
    capabilities,
    context,
    devices,
    providers,
    registry,
    router,
    tools,
)
from app.ai.core.intelligence.orchestrator import (
    Execution,
    ResponseSynthesizer,
    UnifiedAIOrchestrator,
    orchestrator,
)

__all__ = [
    "ask", "ask_json", "handle", "fan_out", "delegate", "cancel",
    "tool", "tool_bridge", "permissions", "remember", "recall", "forget",
    "status", "inventory", "routing", "agents_list", "providers_list",
    "orchestrator", "UnifiedAIOrchestrator", "ResponseSynthesizer", "Execution",
    "agents", "capabilities", "context", "devices", "providers", "registry", "router", "tools",
    "invoke", "discover", "capability_inventory", "evaluation_records", "solve_quantitative",
    "reason_quantitative", "analyze_study", "infer", "plan", "calculate_science", "science_models",
    "invoke_intent",
]

# The two halves of `tools`, named so a caller does not have to remember that
# the module and the registry inside it share a name.
tool_bridge = tools.tools
permissions = tools.permissions

# ── the model ────────────────────────────────────────────────────────────────
def ask(prompt, **kwargs) -> dict:
    """Route one prompt. Returns {"ok", "text", "provider", "routing", ...}."""
    return orchestrator.ask(prompt, **kwargs)


def ask_json(prompt, *, default=None, **kwargs):
    """Route one prompt and parse it. Returns `(value, result)`."""
    return orchestrator.ask_json(prompt, default=default, **kwargs)


def science_models() -> dict:
    """List scientific model schemas through the orchestrator."""
    return orchestrator.science_models()


def calculate_science(model: str, inputs: dict) -> dict:
    """Calculate a named scientific model in SI units."""
    return orchestrator.calculate_science(model, inputs)


def plan(tasks: list[dict], progress: dict | None = None) -> dict:
    """Calculate task dependencies and readiness through the orchestrator."""
    return orchestrator.plan(tasks, progress)


def infer(problem: dict) -> dict:
    """Evaluate structured logical hypotheses through the orchestrator."""
    return orchestrator.infer(problem)


def analyze_study(study: dict) -> dict:
    """Analyze paired numerical observations through the orchestrator."""
    return orchestrator.analyze_study(study)


def solve_quantitative(problem: dict) -> dict:
    """Solve a structured quantitative problem through the orchestrator."""
    return orchestrator.solve_quantitative(problem)


def reason_quantitative(question: str, **kwargs) -> dict:
    """Formulate a quantitative question and verify the resulting calculation."""
    return orchestrator.reason_quantitative(question, **kwargs)


# ── everything else ──────────────────────────────────────────────────────────
def handle(request: str, **kwargs) -> dict:
    """Classify and run one request: a model answer, a tool, or a background agent."""
    return orchestrator.handle(request, **kwargs)


def fan_out(requests, **kwargs) -> dict:
    """Start several agent tasks and return one synthesis of their results."""
    return orchestrator.fan_out(requests, **kwargs)


def delegate(task: str, **kwargs) -> dict:
    """Start one agent task and return its id."""
    result = orchestrator.handle(task, kind="delegate", **kwargs)
    return dict(ok=result.get("ok", False), task_id=result.get("task_id", ""),
                agent=result.get("agent", ""),
                reason=result.get("reason") or result.get("error") or "")


def cancel(execution_id: str) -> bool:
    """Stop one in-flight request or the agent task it started."""
    return orchestrator.cancel(execution_id)


def tool(name: str, args: dict | None = None, **kwargs) -> dict:
    """Authorise and run one tool through the shared permission gateway."""
    return tools.tools.execute(name, args or {}, **kwargs)


# ── capabilities ─────────────────────────────────────────────────────────────
def invoke(capability_id: str, args: dict | None = None, **kwargs) -> dict:
    """Run one registered capability through the full lifecycle.

    Validation, availability, permissions, execution, timeout and verification
    all happen inside `registry.invoke`; this is the same entrance every other
    caller uses, with an execution id attached.
    """
    return orchestrator.invoke(capability_id, args or {}, **kwargs)


def invoke_intent(capability_id: str, args: dict | None = None, *,
                  origin: str = "model", **kwargs) -> dict:
    """Invoke a fast-resolved UI intent through the same governed registry.

    Only known human ingress labels become a user authorization. Callers must
    pass the original ingress source, never a label derived from model output.
    Remote phone commands use ``mobile`` only after the dashboard session has
    authenticated them.
    """
    human_origins = {"local", "desktop", "user", "ui", "human", "mobile"}
    source = "user" if str(origin or "").strip().lower() in human_origins else "model"
    kwargs.pop("source", None)
    return invoke(capability_id, args, source=source, **kwargs)


def discover(query: str = "", **context) -> list[dict]:
    """Capabilities that match a request, best first, with live availability."""
    return orchestrator.discover(query, **context)


def capability_inventory() -> list[dict]:
    """Every registered capability, ready or not, with the reason."""
    return registry.registry.inventory()


def evaluation_records(limit: int = 100) -> list[dict]:
    """Recent local evaluations for significant tool and background tasks."""
    from app.ai.core.intelligence.evaluation import EvaluationLedger
    return EvaluationLedger().read(limit)


# ── memory and context ───────────────────────────────────────────────────────
def remember(key: str, value: str, category: str = "notes", **provenance) -> dict:
    return context.memory.remember(key, value, category, **provenance)


def recall(query: str, **kwargs) -> str:
    return context.memory.recall(query, **kwargs)


def forget(key: str, category: str = "notes") -> dict:
    return context.memory.forget(key, category)


# ── what is true right now ───────────────────────────────────────────────────
def status(*, probe_local: bool = False, probe_tools: bool = False) -> dict:
    """One dict describing the engine, providers, agents, capabilities and health."""
    return orchestrator.status(probe_local=probe_local, probe_tools=probe_tools)


def inventory(*, probe_local: bool = False, probe_tools: bool = False) -> list[dict]:
    """The capability table as plain rows, for a panel or a report."""
    return capabilities.capabilities.inventory(probe_local=probe_local,
                                               probe_tools=probe_tools)


def routing() -> dict:
    """Why the current configuration routes a request where it does."""
    return router.router.describe()


def agents_list(*, refresh: bool = False) -> list[dict]:
    return [a.as_dict() for a in agents.agents.all(refresh=refresh)]


def providers_list(kind: str = "", *, refresh: bool = False) -> list[dict]:
    return [p.as_dict() for p in providers.providers.discover(kind, refresh=refresh)]
