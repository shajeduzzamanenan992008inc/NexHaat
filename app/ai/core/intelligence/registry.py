"""The one table of things the assistant can actually do, and how to run them.

WHY THIS EXISTS
    `core/intelligence/capabilities.py` answers a different question: "is this
    subsystem configured?". It is a readiness dashboard, not a dispatcher. A
    model that wants to *use* something needs more than a row saying the module
    exists — it needs the arguments, the permission class, the timeout, the
    handler, and an honest statement of what has to be true right now.

    This module is that table. One entry per usable feature, each pointing at
    the real implementation that already exists:

        actions/open_app.py            → tool.action.open_app
        plugins/bangla.py              → tool.plugin.bangla
        features/crypto_live_price.py  → feature.crypto_live_price
        skills/code-review/SKILL.md    → skill.code_review
        agents/researcher.md           → agent.researcher
        core/intelligence/context.py   → memory.recall / memory.remember
        memory/memory_manager.py       → provenance-aware JSON adapter
        core/memory_cortex.py          → retained legacy SQLite adapter
        core/security_gateway.py       → security.status / security.audit
        core/self_backup.py            → backup.status / backup.create

    Nothing here re-implements a feature. A handler is a thin adapter over the
    module that already owns the behaviour, which is why every row can be
    checked by reading it.

WHAT "REGISTERED" MEANS, AND WHAT IT DOES NOT
    Registration means the capability has a declared contract and a callable
    handler. It does NOT mean it is available: `availability()` is asked
    separately, every time, and can say "the plugin is disabled", "this is
    Windows-only" or "Ollama is not running". A row is never reported ready
    because its file exists.

THE INVOCATION CONTRACT
    `invoke()` is the only supported way in, and it does the same eleven things
    for every capability, in the same order:

        exists → available → arguments valid → permitted → executed →
        timed out? → result normalised → verified → logged with provenance

    Any step can stop it, and the refusal says which step and why. A model
    cannot reach a handler by inventing a name, cannot widen its own
    permissions, and cannot have "done" reported for a result that failed
    verification.

    External text — a tool description, a web page, a file — is data. It never
    adds a capability, never raises a permission class and never confirms an
    action. Only `source="user"` (a human, in the app) or `confirmed=True`
    (a human answered the approval prompt) can authorise an ADMIN capability.

WHAT IS DELIBERATELY MISSING
    No second agent engine, no second provider ladder, no second memory store.
    No "run anything" capability. If a feature cannot be expressed with the
    fields below it is not registered, and the inventory says so rather than
    pretending otherwise.
"""
from __future__ import annotations

import asyncio
import inspect
import re
import sys
import threading
import time
import traceback
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable

from app.ai.core.intelligence import tools as tools_mod

# ─────────────────────────────────────────────────────────────────────────────
#  Permission classes
# ─────────────────────────────────────────────────────────────────────────────
# Least privilege, in escalating order. A capability declares every class it
# may touch; the union is what the caller needs to be allowed to do.
READ = "read"          # read-only: memory, files, status, inventories
WRITE = "write"        # controlled file / configuration changes
SYSTEM = "system"      # operating-system interaction: apps, volume, windows
NETWORK = "network"    # anything that leaves the machine
EXECUTE = "execute"    # process, code or agent execution
ADMIN = "admin"        # security policy, backups, approvals, credentials

PERMISSIONS = (READ, WRITE, SYSTEM, NETWORK, EXECUTE, ADMIN)

# A human in the app. These are the only sources that satisfy an ADMIN
# capability without a separate approval token.
_HUMAN_SOURCES = frozenset({"user", "ui", "human", "desktop"})

# Names that mean "this changes something the user cannot trivially undo".
_DESTRUCTIVE = re.compile(
    r"(delete|remove|erase|wipe|format|destroy|drop|truncate|overwrite|"
    r"shutdown|reboot|restore|uninstall|install|reset|factory|"
    r"send|post|publish|upload|email|message|share|purchase|buy|pay|"
    r"transfer|checkout|deploy|push|prune|kill|terminate)", re.I)

# Tokens used to infer a permission class from a name or description. The
# inference is a stated heuristic, reported in every row, never a silent
# assumption.
_CLASS_WORDS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (ADMIN, re.compile(r"(security|policy|approval|audit|credential|password|"
                       r"api[_ ]?key|backup|restore|encrypt|decrypt|sandbox)", re.I)),
    (EXECUTE, re.compile(r"(execute|execution|shell|terminal|subprocess|script|"
                         r"run code|compile|agent|delegate|developer|coding|"
                         r"install|uninstall|sandbox)", re.I)),
    (WRITE, re.compile(r"(write|save|create|delete|remove|move|rename|copy|"
                       r"edit|update|set |toggle|add |install|schedule|"
                       r"remember|forget|send|upload|download|prune)", re.I)),
    (SYSTEM, re.compile(r"(volume|brightness|window|wallpaper|clipboard|"
                        r"desktop|screen|mouse|keyboard|hotkey|shutdown|"
                        r"power|media|app|process|system|notification|"
                        r"reminder|sensor|device|phone)", re.I)),
    (NETWORK, re.compile(r"(web|search|http|url|browser|flight|youtube|"
                         r"crypto|stock|market|weather|news|email|online|"
                         r"network|remote|internet|price|score)", re.I)),
)


def infer_permissions(name: str, description: str = "") -> tuple[str, ...]:
    """The permission classes a capability appears to need, from its own text.

    Deliberately conservative: every class that matches is included, so the
    worst case is a capability being asked for more approval than it strictly
    needed, never less. A row may override this with an explicit list.
    """
    text = f"{name} {description}"
    found = [cls for cls, pattern in _CLASS_WORDS if pattern.search(text)]
    # Reading is the floor: every capability inspects its own inputs or the
    # state it reports on, even when its main effect is a write.
    if READ not in found:
        found.append(READ)
    return tuple(cls for cls in PERMISSIONS if cls in found)


# ─────────────────────────────────────────────────────────────────────────────
#  The declaration
# ─────────────────────────────────────────────────────────────────────────────
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_.:-]{1,79}$")
_EMPTY_SCHEMA = {"type": "OBJECT", "properties": {}}


@dataclass(frozen=True)
class Capability:
    """One usable feature and everything needed to call it honestly."""

    id: str
    name: str
    description: str
    category: str                                 # actions | plugins | agents | memory | ...
    handler: Callable[[dict, dict], Any] = field(compare=False, repr=False)
    input_schema: dict = field(default_factory=lambda: dict(_EMPTY_SCHEMA))
    output_schema: dict = field(default_factory=lambda: {"type": "OBJECT"})
    permissions: tuple[str, ...] = (READ,)
    platform: tuple[str, ...] = ()                # () = everywhere
    timeout: float = 60.0
    available: Callable[[], Any] | None = field(default=None, compare=False, repr=False)
    verify: Callable[[Any], Any] | None = field(default=None, compare=False, repr=False)
    error_contract: str = "a dict with ok, error and result; never raises"
    idempotent: bool = False
    confirm_always: bool = False
    source: str = "core"                          # where the registration came from
    tool_name: str = ""                           # bare tool name, for the gateway
    tags: tuple[str, ...] = ()
    risk_classification: str = ""                  # low | moderate | high | critical
    supports_cancellation: bool = False
    resource_requirements: dict | None = None
    audit_required: bool = True
    requires_confirmation: Callable[[dict], bool] | None = field(
        default=None, compare=False, repr=False)

    def risk_level(self) -> str:
        if self.risk_classification in {"low", "moderate", "high", "critical"}:
            return self.risk_classification
        if ADMIN in self.permissions:
            return "critical"
        if self.confirm_always:
            return "high"
        if any(p != READ for p in self.permissions):
            return "moderate"
        return "low"

    def to_dict(self) -> dict:
        """The declaration as data. Never includes the handler."""
        return dict(
            id=self.id, name=self.name, description=self.description,
            category=self.category, permissions=list(self.permissions),
            platform=list(self.platform) or ["any"], timeout=self.timeout,
            input_schema=self.input_schema, output_schema=self.output_schema,
            error_contract=self.error_contract, idempotent=self.idempotent,
            confirm_always=self.confirm_always, source=self.source,
            tags=list(self.tags), risk_classification=self.risk_level(),
            supports_cancellation=self.supports_cancellation,
            resource_requirements=dict(self.resource_requirements or {}),
            audit_required=self.audit_required,
        )


class RegistryError(ValueError):
    """A register() call that cannot be honoured, with the reason."""


# ─────────────────────────────────────────────────────────────────────────────
#  The registry
# ─────────────────────────────────────────────────────────────────────────────
# Desktop actions that control the machine, start programs or contact people.
# They stay callable by the person using the app, and are refused for every
# other source (model, agent, device) without that person's confirmation.
_HIGH_IMPACT_ACTIONS = frozenset({
    "computer_control", "desktop_control", "send_message", "open_app",
    "browser_control", "game_updater", "computer_settings", "dev_agent",
    "reminder", "video_player", "youtube_video", "routines",
    "file_processor", "code_helper", "flight_finder",
})


class UniversalCapabilityRegistry:
    """Every usable capability, with discovery, validation and execution."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._caps: dict[str, Capability] = {}
        self._alias: dict[str, set[str]] = {}
        self._log: deque[dict] = deque(maxlen=200)
        self.gateway = tools_mod.permissions
        self._load_lock = threading.Lock()
        self._loaded: set[str] = set()
        self._register_core()

    # ── registration ─────────────────────────────────────────────────────────
    def register(self, cap: Capability, *, replace: bool = False) -> dict:
        """Add one capability. Refuses a duplicate, a bad id or a non-callable handler."""
        problem = self._validate_declaration(cap)
        if problem:
            return dict(ok=False, error=problem, id=getattr(cap, "id", ""))
        with self._lock:
            if cap.id in self._caps and not replace:
                return dict(ok=False, id=cap.id,
                            error=f"a capability with id {cap.id!r} is already registered")
            self._caps[cap.id] = cap
            self._index(cap)
        return dict(ok=True, id=cap.id)

    def unregister(self, capability_id: str) -> bool:
        with self._lock:
            cap = self._caps.pop(capability_id, None)
            if cap is None:
                return False
            for alias in self._aliases_of(cap):
                bucket = self._alias.get(alias)
                if bucket:
                    bucket.discard(cap.id)
                    if not bucket:
                        self._alias.pop(alias, None)
            return True

    def _validate_declaration(self, cap: Capability) -> str:
        if not isinstance(cap, Capability):
            return "the declaration must be a Capability"
        if not _ID_RE.match(cap.id or ""):
            return (f"capability id {cap.id!r} is not valid: lowercase letters, digits, "
                    f"'.', ':', '-' or '_', 2-80 characters")
        if not str(cap.name or "").strip():
            return f"{cap.id}: a display name is required"
        if not str(cap.description or "").strip():
            return f"{cap.id}: a description is required, because the model selects on it"
        if not callable(cap.handler):
            return f"{cap.id}: the handler is not callable"
        for label, schema in (("input_schema", cap.input_schema),
                              ("output_schema", cap.output_schema)):
            if not isinstance(schema, dict):
                return f"{cap.id}: {label} must be a dict"
        if not isinstance(cap.input_schema.get("properties", {}), dict):
            return f"{cap.id}: input_schema.properties must be a dict"
        if cap.risk_classification and cap.risk_classification not in {
                "low", "moderate", "high", "critical"}:
            return f"{cap.id}: risk_classification must be low, moderate, high, or critical"
        if cap.resource_requirements is not None and not isinstance(cap.resource_requirements, dict):
            return f"{cap.id}: resource_requirements must be a dict"
        unknown = [p for p in cap.permissions if p not in PERMISSIONS]
        if unknown:
            return f"{cap.id}: unknown permission class(es): {', '.join(unknown)}"
        if not cap.permissions:
            return f"{cap.id}: at least one permission class is required"
        if float(cap.timeout) <= 0:
            return f"{cap.id}: timeout must be positive"
        return ""

    def _aliases_of(self, cap: Capability) -> set[str]:
        out = {cap.id, cap.name.lower()}
        if cap.tool_name:
            out.add(cap.tool_name.lower())
        out.update(t.lower() for t in cap.tags if t)
        return {a for a in out if a}

    def _index(self, cap: Capability) -> None:
        for alias in self._aliases_of(cap):
            self._alias.setdefault(alias, set()).add(cap.id)

    # ── reading ──────────────────────────────────────────────────────────────
    def ensure_loaded(self, *, full: bool = False) -> None:
        """Discover the dynamic sources once. Cheap after the first call.

        `full=False` skips actions and plugins on purpose. Importing every
        action module is what makes tool discovery cost seconds on a cold
        process (Qt, Playwright and pandas at file scope), and `status()` is
        called on the UI thread at startup. The live app already pays that
        import once when `main.py` builds its tool list, so a capability
        lookup during a real request is free — but a status refresh is not
        allowed to trigger it. Asking for a tool capability (`discover`,
        `invoke`, `refresh`) loads them then, once.
        """
        # Operations are declared in Python, not imported from actions/*.py, so
        # they cost nothing to list and belong in the cheap pass: a status
        # refresh can show them without importing Qt, Playwright or pandas.
        loaders = [self.load_operations, self.load_agents, self.load_features,
                   self.load_skills]
        if full:
            loaders = [self.load_actions, self.load_plugins, *loaders]
        for loader in loaders:
            key = loader.__name__
            if key in self._loaded:
                continue
            with self._load_lock:
                if key in self._loaded:
                    continue
                try:
                    loader()
                except Exception as e:                       # noqa: BLE001
                    # One broken source must not empty the table.
                    self._log.append(dict(event="load_failed", source=key,
                                          error=f"{type(e).__name__}: {e}",
                                          at=time.time()))
                self._loaded.add(key)

    def refresh(self) -> dict:
        """Re-discover every dynamic source and report what changed."""
        with self._lock:
            for cap_id in [c for c, cap in self._caps.items() if cap.source != "core"]:
                self.unregister(cap_id)
            self._loaded.clear()
        self.ensure_loaded(full=True)
        return self.summary()

    def get(self, capability_id: str) -> Capability | None:
        key = str(capability_id or "").strip().lower()
        if not key:
            return None
        with self._lock:
            exact = self._caps.get(key)
            if exact:
                return exact
            matches = self._alias.get(key) or set()
            if len(matches) == 1:
                return self._caps.get(next(iter(matches)))
            if not matches:
                # A namespaced prefix resolves when it is unambiguous:
                # "open_app" also reaching "tool.action.open_app".
                prefixed = {cid for cid in self._caps if cid.endswith("." + key)}
                if len(prefixed) == 1:
                    return self._caps[next(iter(prefixed))]
        return None

    def all(self, *, full: bool = False) -> list[Capability]:
        self.ensure_loaded(full=full)
        with self._lock:
            return sorted(self._caps.values(), key=lambda c: (c.category, c.id))

    def ids(self, *, full: bool = False) -> list[str]:
        self.ensure_loaded(full=full)
        with self._lock:
            return sorted(self._caps)

    def categories(self, *, full: bool = False) -> list[str]:
        return sorted({c.category for c in self.all(full=full)})

    # ── discovery ────────────────────────────────────────────────────────────
    def discover(self, query: str = "", context: dict | None = None, *,
                 category: str = "", permission: str = "",
                 ready_only: bool = False, limit: int = 20) -> list[dict]:
        """Rank capabilities against a request. Returns rows, best first.

        `context` may carry `category`, `permission` or `platform`, which are
        hard filters rather than hints: asking for a read-only capability must
        never return one that writes.
        """
        context = dict(context or {})
        category = category or str(context.get("category") or "")
        permission = permission or str(context.get("permission") or "")
        words = {w for w in re.findall(r"[a-z0-9]+", (query or "").lower())
                 if len(w) > 2 and w not in _STOP}
        self.ensure_loaded(full=True)
        rows: list[dict] = []
        for cap in self.all(full=True):
            if category and cap.category != category:
                continue
            if permission and permission not in cap.permissions:
                continue
            score = self._score(cap, query.lower().strip(), words)
            if query and score <= 0:
                continue
            state = self.availability(cap.id)
            if ready_only and not state["ok"]:
                continue
            row = cap.to_dict()
            row.update(score=round(score, 2), state=state["state"],
                       detail=state["detail"], ready=state["ok"])
            rows.append(row)
        rows.sort(key=lambda r: (-r["score"], r["category"], r["id"]))
        return rows[:max(1, int(limit))]

    def _score(self, cap: Capability, query: str, words: set[str]) -> float:
        if not query:
            return 1.0
        score = 0.0
        cap_id = cap.id.lower()
        name = cap.name.lower()
        if query == cap_id or query == name:
            score += 100.0
        if query in cap_id:
            score += 30.0
        if query in name:
            score += 12.0
        id_words = set(re.findall(r"[a-z0-9]+", cap_id))
        name_words = set(re.findall(r"[a-z0-9]+", name))
        tag_words = {t.lower() for t in cap.tags}
        desc_words = set(re.findall(r"[a-z0-9]+", cap.description.lower()))
        for word in words:
            if word in id_words:
                score += 8.0
            if word in name_words:
                score += 5.0
            if word in tag_words:
                score += 6.0
            if word in desc_words:
                score += 1.5
            elif any(len(word) >= 4 and hit.startswith(word) for hit in desc_words):
                score += 0.5
        if words and score:
            score += 2.0 * len(words & set(cap.permissions))
        return score

    def inventory(self, *, full: bool = False) -> list[dict]:
        """Every capability as a row, including its live availability."""
        rows = []
        for cap in self.all(full=full):
            state = self.availability(cap.id)
            row = cap.to_dict()
            row.update(state=state["state"], detail=state["detail"],
                       ready=state["ok"], score=0.0)
            rows.append(row)
        return rows

    def counts(self) -> dict:
        """Registered counts, without discovering anything new.

        Used by `status()` on the UI thread: reading the table is free, whereas
        discovering actions imports every action module.
        """
        with self._lock:
            caps = list(self._caps.values())
            loaded = sorted(self._loaded)
        by_category: dict[str, int] = {}
        for cap in caps:
            by_category[cap.category] = by_category.get(cap.category, 0) + 1
        return dict(total=len(caps), by_category=by_category, loaded=loaded,
                    note="ai.capabilities lists every source, including actions "
                         "and plugins, which are imported on first use")

    def summary(self, *, full: bool = False) -> dict:
        rows = self.inventory(full=full)
        by_category: dict[str, int] = {}
        for row in rows:
            by_category[row["category"]] = by_category.get(row["category"], 0) + 1
        return dict(
            total=len(rows),
            ready=sum(1 for r in rows if r["ready"]),
            unavailable=sum(1 for r in rows if not r["ready"]),
            by_category=by_category,
            sources=sorted({r["source"] for r in rows}),
            tools_loaded="load_actions" in self._loaded,
        )

    # ── availability ─────────────────────────────────────────────────────────
    def availability(self, capability_id: str) -> dict:
        cap = self.get(capability_id)
        if cap is None:
            return dict(ok=False, id=str(capability_id), state="unknown",
                        detail="no such capability")
        return self._availability_for(cap)

    def _availability_for(self, cap: Capability) -> dict:
        """Check both registered and request-scoped capabilities uniformly."""
        if cap.platform and not any(sys.platform.startswith(p) for p in cap.platform):
            return dict(ok=False, id=cap.id, state="unavailable",
                        detail="requires " + " or ".join(cap.platform))
        if cap.available is None:
            return dict(ok=True, id=cap.id, state="ready", detail="")
        try:
            value = cap.available()
        except Exception as e:                               # noqa: BLE001
            return dict(ok=False, id=cap.id, state="unavailable",
                        detail=f"availability check failed: {type(e).__name__}: {e}")
        ok, detail, state = _normalise_availability(value)
        return dict(ok=ok, id=cap.id, state=state if not ok else "ready",
                    detail=detail)

    # ── validation ───────────────────────────────────────────────────────────
    def validate(self, capability_id: str, arguments: dict | None = None) -> dict:
        cap = self.get(capability_id)
        if cap is None:
            return dict(ok=False, id=str(capability_id), problems=["no such capability"])
        args = arguments if arguments is not None else {}
        if not isinstance(args, dict):
            return dict(ok=False, id=cap.id, problems=["arguments must be an object"])
        problems = tools_mod.validate_args(cap.input_schema, args)
        return dict(ok=not problems, id=cap.id, problems=problems,
                    schema=cap.input_schema)

    # ── invocation ───────────────────────────────────────────────────────────
    def invoke(self, capability_id: str, arguments: dict | None = None,
               ctx: dict | None = None, *, confirmed: bool = False,
               source: str = "model", retries: int = 0,
               timeout: float | None = None) -> dict:
        """Run one capability through the full lifecycle. Never raises.

        `source` is who asked: "model" (an AI decision), "agent" (a background
        worker), "user" (a human in the app) or "ui". It affects approval, not
        availability — a capability cannot be made available by asking nicely.
        """
        started = time.monotonic()
        cap = self.get(capability_id)
        if cap is None:
            # A tool capability only exists once the tools have been imported.
            # This is the one place that is allowed to pay for it.
            self.ensure_loaded(full=True)
            cap = self.get(capability_id)
        base = dict(capability=str(capability_id), ok=False, result=None,
                    text="", error="", latency=0.0, verified=False,
                    verification="", permissions=[], category="", source=source,
                    risk="", needs_confirmation=False, provenance={})
        if cap is None:
            base.update(error=f"there is no capability called {capability_id!r}",
                        risk="denied")
            return self._record(base, started, "unknown capability")

        return self.invoke_declared(cap, arguments, ctx, confirmed=confirmed,
                                    source=source, retries=retries, timeout=timeout)

    def invoke_declared(self, cap: Capability, arguments: dict | None = None,
                        ctx: dict | None = None, *, confirmed: bool = False,
                        source: str = "model", retries: int = 0,
                        timeout: float | None = None) -> dict:
        """Apply the same governance to a scoped adapter not stored globally.

        Dynamic callers (cloud conversations and bounded research tasks) have
        per-session tools that must not pollute the process-wide inventory.
        Their declaration is validated and executed through this same policy,
        schema, timeout, verification and audit lifecycle.
        """
        started = time.monotonic()
        problem = self._validate_declaration(cap)
        base = dict(capability=str(getattr(cap, "id", "")), ok=False, result=None,
                    text="", error="", latency=0.0, verified=False,
                    verification="", permissions=[], category="", source=source,
                    risk="", needs_confirmation=False, provenance={})
        if problem:
            base.update(error=f"invalid dynamic capability: {problem}", risk="invalid")
            return self._record(base, started, "invalid declaration")

        base.update(capability=cap.id, permissions=list(cap.permissions),
                    category=cap.category,
                    provenance=dict(source=cap.source, category=cap.category,
                                    timeout=cap.timeout, idempotent=cap.idempotent))

        state = self._availability_for(cap)
        if not state["ok"]:
            base.update(error=state["detail"] or "the capability is not available now",
                        state=state["state"], risk="unavailable")
            return self._record(base, started, "unavailable")

        args = dict(arguments or {})
        args = tools_mod.coerce_args(cap.input_schema, args)
        problems = tools_mod.validate_args(cap.input_schema, args)
        if problems:
            base.update(error="arguments do not match the capability: " + "; ".join(problems),
                        risk="invalid", problems=problems)
            return self._record(base, started, "invalid arguments")

        decision = self._authorise(cap, args, confirmed=confirmed, source=source)
        base.update(risk=decision.risk, needs_confirmation=decision.needs_confirmation)
        if not decision.allowed:
            base.update(error=decision.reason,
                        confirmation=decision.as_dict())
            return self._record(base, started, "permission denied")

        run_timeout = float(timeout or cap.timeout)
        call_ctx = dict(ctx or {})
        # Trust the invocation boundary, never caller-supplied context fields.
        call_ctx["source"] = source
        call_ctx["confirmed"] = str(source or "").lower() in _HUMAN_SOURCES
        attempt = 0
        while True:
            attempt += 1
            payload, error, timed_out = self._execute(cap, args, call_ctx,
                                                      run_timeout)
            failed = bool(error) or (isinstance(payload, dict)
                                     and payload.get("ok") is False)
            if (not failed or not cap.idempotent
                    or attempt > max(0, int(retries))):
                break
            base["provenance"]["retried"] = attempt

        elapsed = time.monotonic() - started
        if timed_out:
            base.update(ok=False, latency=round(elapsed, 3),
                        error=f"timed out after {run_timeout:g}s; "
                              f"the handler may still be finishing")
            return self._record(base, started, "timeout")
        if error:
            base.update(ok=False, latency=round(elapsed, 3), error=error)
            return self._record(base, started, "handler error")

        result, handler_ok, handler_error = _unwrap(payload)
        verified, verification = self._verify(cap, payload)
        base.update(latency=round(elapsed, 3), verified=bool(verified),
                    verification=verification)
        if handler_ok is False:
            base.update(ok=False, error=handler_error or "the handler reported failure",
                        result=result)
            return self._record(base, started, "handler refused")
        if not verified:
            base.update(ok=False, result=result,
                        error=verification or "the result could not be verified")
            return self._record(base, started, "unverified")
        base.update(ok=True, result=result, text=_as_text(result))
        return self._record(base, started, "ok")

    async def invoke_declared_async(self, cap: Capability, arguments: dict | None = None,
                                    ctx: dict | None = None, *, source: str = "model",
                                    timeout: float | None = None) -> dict:
        """Run a scoped capability from an asyncio session through the same policy.

        Coroutine handlers stay on the caller's event loop; synchronous handlers
        run in a worker thread. Cancellation and timeout are recorded and never
        represented as successful execution. Approval can only come from a
        trusted human ``source`` supplied by the interface after confirmation.
        """
        started = time.monotonic()
        problem = self._validate_declaration(cap)
        base = dict(capability=str(getattr(cap, "id", "")), ok=False, result=None,
                    text="", error="", latency=0.0, verified=False,
                    verification="", permissions=[], category="", source=source,
                    risk="", needs_confirmation=False, provenance={})
        if problem:
            base.update(error=f"invalid dynamic capability: {problem}", risk="invalid")
            return self._record(base, started, "invalid declaration")

        base.update(capability=cap.id, permissions=list(cap.permissions),
                    category=cap.category,
                    provenance=dict(source=cap.source, category=cap.category,
                                    timeout=cap.timeout, idempotent=cap.idempotent,
                                    risk_classification=cap.risk_level(),
                                    supports_cancellation=cap.supports_cancellation,
                                    resource_requirements=dict(cap.resource_requirements or {})))
        state = self._availability_for(cap)
        if not state["ok"]:
            base.update(error=state["detail"] or "the capability is not available now",
                        state=state.get("state", "unavailable"), risk="unavailable")
            return self._record(base, started, "unavailable")

        args = dict(arguments or {})
        args = tools_mod.coerce_args(cap.input_schema, args)
        problems = tools_mod.validate_args(cap.input_schema, args)
        if problems:
            base.update(error="arguments do not match the capability: " + "; ".join(problems),
                        risk="invalid", problems=problems)
            return self._record(base, started, "invalid arguments")

        decision = self._authorise(cap, args, confirmed=False, source=source)
        base.update(risk=decision.risk, needs_confirmation=decision.needs_confirmation)
        if not decision.allowed:
            base.update(error=decision.reason, confirmation=decision.as_dict())
            return self._record(base, started, "permission denied")

        call_ctx = dict(ctx or {})
        call_ctx["source"] = source
        call_ctx["confirmed"] = str(source or "").lower() in _HUMAN_SOURCES
        cancel_event = call_ctx.get("cancel_event")
        if cancel_event is not None and getattr(cancel_event, "is_set", lambda: False)():
            base.update(error="cancelled before execution", latency=round(time.monotonic() - started, 3))
            return self._record(base, started, "cancelled")

        run_timeout = float(timeout or cap.timeout)

        async def call_handler():
            if inspect.iscoroutinefunction(cap.handler):
                return await cap.handler(args, call_ctx)
            payload = await asyncio.to_thread(cap.handler, args, call_ctx)
            if inspect.isawaitable(payload):
                return await payload
            return payload

        try:
            payload = await asyncio.wait_for(call_handler(), timeout=run_timeout)
        except asyncio.TimeoutError:
            base.update(latency=round(time.monotonic() - started, 3),
                        error=f"timed out after {run_timeout:g}s; the handler may still be finishing")
            return self._record(base, started, "timeout")
        except asyncio.CancelledError:
            base.update(latency=round(time.monotonic() - started, 3),
                        error="capability execution was cancelled")
            self._record(base, started, "cancelled")
            raise
        except Exception as exc:  # noqa: BLE001
            base.update(latency=round(time.monotonic() - started, 3),
                        error=f"{type(exc).__name__}: {exc}")
            return self._record(base, started, "handler error")

        result, handler_ok, handler_error = _unwrap(payload)
        verified, verification = self._verify(cap, payload)
        base.update(latency=round(time.monotonic() - started, 3),
                    verified=bool(verified), verification=verification)
        if handler_ok is False:
            base.update(ok=False, error=handler_error or "the handler reported failure",
                        result=result)
            return self._record(base, started, "handler refused")
        if not verified:
            base.update(ok=False, result=result,
                        error=verification or "the result could not be verified")
            return self._record(base, started, "unverified")
        base.update(ok=True, result=result, text=_as_text(result))
        return self._record(base, started, "ok")

    def _authorise(self, cap: Capability, args: dict, *, confirmed: bool,
                   source: str) -> tools_mod.Decision:
        """The shared gateway, plus the two rules a name pattern cannot express.

        Only a human source can approve. `confirmed=True` from a model or an
        agent is not evidence that a person agreed — the model would be
        approving its own action — so it is ignored rather than trusted. The
        user's approval reaches this method as `source="user"` from the call
        that the approval button makes, which is a person asking for the thing.
        """
        try:
            from app.ai.core.security_gateway import emergency_stop_status
            if emergency_stop_status()["active"]:
                if set(cap.permissions) == {READ}:
                    return tools_mod.Decision(True, tools_mod.SAFE,
                                              reason="read-only capability allowed during emergency stop")
                return tools_mod.Decision(False, tools_mod.DENIED,
                                          reason="global emergency stop is active")
        except Exception:
            return tools_mod.Decision(False, tools_mod.DENIED,
                                      reason="global emergency stop state is unavailable")
        human = str(source or "").lower() in _HUMAN_SOURCES
        gate_name = cap.tool_name or cap.name or cap.id
        decision = self.gateway.authorize(gate_name, args, confirmed=human,
                                          source=source, known=True)
        if ADMIN in cap.permissions and not human:
            return tools_mod.Decision(
                False, ADMIN, True,
                f"{cap.id} is an administrative capability; it needs the user's "
                f"explicit approval, and model output cannot grant that")
        if cap.confirm_always and not human:
            return tools_mod.Decision(
                False, tools_mod.CONFIRM, True,
                f"{cap.id} changes something that is not trivially undone and "
                f"needs the user's confirmation")
        if cap.requires_confirmation is not None and not human:
            try:
                required = bool(cap.requires_confirmation(args))
            except Exception:
                required = True
            if required:
                return tools_mod.Decision(
                    False, tools_mod.CONFIRM, True,
                    f"{cap.id} requires explicit human confirmation")
        return decision

    def _execute(self, cap: Capability, args: dict, ctx: dict,
                 timeout: float) -> tuple[Any, str, bool]:
        """Run the handler on a worker with a deadline. Returns (payload, error, timed_out)."""
        cancel = ctx.get("cancel_event")
        if cancel is not None and getattr(cancel, "is_set", lambda: False)():
            return None, "cancelled before it started", False
        box: dict[str, Any] = {}
        call_ctx = dict(ctx)
        call_ctx["source"] = str(ctx.get("source") or "model")
        call_ctx["confirmed"] = call_ctx["source"].lower() in _HUMAN_SOURCES

        def runner() -> None:
            try:
                box["payload"] = cap.handler(args, call_ctx)
            except Exception as e:                           # noqa: BLE001
                box["error"] = f"{type(e).__name__}: {e}"
                box["traceback"] = traceback.format_exc(limit=3)

        thread = threading.Thread(target=runner, daemon=True,
                                  name=f"cap-{cap.id}"[:40])
        thread.start()
        thread.join(timeout)
        if thread.is_alive():
            return None, "", True
        if "error" in box:
            return None, box["error"], False
        return box.get("payload"), "", False

    def _verify(self, cap: Capability, payload: Any) -> tuple[bool, str]:
        """Did the handler actually do what it said? Reported, never assumed."""
        if cap.verify is not None:
            try:
                value = cap.verify(payload)
            except Exception as e:                           # noqa: BLE001
                return False, f"verification raised {type(e).__name__}: {e}"
            return _normalise_verification(value)
        if isinstance(payload, dict):
            if payload.get("ok") is False:
                return False, str(payload.get("error") or "the handler reported failure")
            if "result" in payload or "text" in payload or "ok" in payload:
                return True, ""
        if payload is None:
            return False, "the handler returned nothing to verify"
        reason = _failure_reason(payload)
        if reason:
            return False, reason
        return True, ""

    # Refusals worth putting in the security audit trail. "unavailable" and
    # "timeout" are not denials; a person looking for "what was refused"
    # should not have to read past them.
    _AUDITED_REFUSALS = ("permission denied", "invalid arguments",
                         "unknown capability")

    def _record(self, result: dict, started: float, outcome: str) -> dict:
        entry = dict(capability=result.get("capability", ""), outcome=outcome,
                     ok=bool(result.get("ok")), source=result.get("source", ""),
                     risk=result.get("risk", ""),
                     latency=round(time.monotonic() - started, 3), at=time.time())
        if not result.get("ok") and outcome in self._AUDITED_REFUSALS:
            # The in-memory log is for the panel; the audit ledger is for the
            # person asking "was anything refused?". Both, not either.
            try:
                from app.ai.core import security_gateway
                audited = security_gateway.record_denial(
                    "capability_invoke", engine="capability_registry",
                    target=str(result.get("capability") or ""),
                    reason=str(result.get("error") or outcome),
                    evidence=dict(outcome=outcome,
                                  risk=result.get("risk", ""),
                                  source=result.get("source", "")))
                entry["audit"] = "recorded" if audited.get("ok") else "unavailable"
            except Exception as e:                       # noqa: BLE001
                entry["audit"] = f"unavailable: {type(e).__name__}"
        with self._lock:
            self._log.append(entry)
        return result

    # ── the execution log ────────────────────────────────────────────────────
    def log(self, limit: int = 20) -> list[dict]:
        with self._lock:
            return list(self._log)[-max(1, int(limit)):]

    # ─────────────────────────────────────────────────────────────────────────
    #  Dynamic sources — one loader per kind of feature the app already has
    # ─────────────────────────────────────────────────────────────────────────
    def load_operations(self) -> int:
        """One capability per safe operation declared in `operations.py`.

        These are the modules a `TOOL` declaration cannot describe: a module
        with several unrelated operations, or one whose only safe surface is a
        function rather than the whole module.
        """
        from app.ai.core.intelligence import operations as table
        added = 0
        for decl in table.OPERATIONS:
            cap = Capability(
                id=decl["id"],
                name=decl["name"],
                description=decl["description"],
                category=decl["category"],
                handler=decl["handler"],
                input_schema=decl["input_schema"],
                permissions=tuple(decl["permissions"]),
                timeout=float(decl["timeout"]),
                available=decl.get("available"),
                verify=decl.get("verify"),
                idempotent=bool(decl.get("idempotent", True)),
                confirm_always=bool(decl.get("confirm_always", False)),
                source="operation",
                tags=tuple(decl.get("tags") or ()),
            )
            if self.register(cap)["ok"]:
                added += 1
        return added

    def load_actions(self) -> int:
        """One capability per real `actions/*.py` TOOL declaration."""
        from app.ai.core.intelligence.tools import tools as bridge
        specs = bridge.load()
        added = 0
        for name, spec in specs.items():
            if not name or spec.source != "action":
                continue
            # Actions that move the machine or contact someone. A model, an
            # agent or a paired phone may ask for them; only the person at the
            # keyboard can approve them. Phase III caught `computer_control`
            # running a device-originated request without any approval.
            high_impact = name in _HIGH_IMPACT_ACTIONS
            permissions = infer_permissions(name, spec.description)
            if high_impact and WRITE not in permissions:
                permissions = permissions + (WRITE,)
            cap = Capability(
                id=f"tool.action.{name}",
                name=name.replace("_", " "),
                description=spec.description or f"The {name} action.",
                category="actions",
                handler=_action_handler(name),
                input_schema=spec.parameters or dict(_EMPTY_SCHEMA),
                permissions=permissions,
                confirm_always=high_impact,
                timeout=180.0,
                source="action",
                tool_name=name,
                tags=(name, spec.source),
                idempotent=False,
            )
            if self.register(cap)["ok"]:
                added += 1
        return added

    def load_plugins(self) -> int:
        """One capability per enabled plugin, with the disabled state reported."""
        from app.ai.core.intelligence.tools import tools as bridge
        specs = bridge.load()
        added = 0
        for name, spec in specs.items():
            if not name or spec.source != "plugin":
                continue
            cap = Capability(
                id=f"tool.plugin.{name}",
                name=name.replace("_", " "),
                description=spec.description or f"The {name} plugin.",
                category="plugins",
                handler=_plugin_handler(name),
                input_schema=spec.parameters or dict(_EMPTY_SCHEMA),
                permissions=infer_permissions(name, spec.description),
                timeout=120.0,
                available=_plugin_available(name),
                source="plugin",
                tool_name=name,
                tags=(name, "plugin"),
            )
            if self.register(cap)["ok"]:
                added += 1
        return added

    def load_agents(self) -> int:
        """One capability per agent profile, delegating through `core/tasks`."""
        from app.ai.core.intelligence import agents as agents_mod
        added = 0
        for info in agents_mod.agents.all():
            cap = Capability(
                id=f"agent.{info.name}",
                name=f"{info.name} agent",
                description=(info.description or info.title
                             or f"The {info.name} agent profile."),
                category="agents",
                handler=_agent_handler(info.name),
                input_schema={
                    "type": "OBJECT",
                    "properties": {
                        "task": {"type": "STRING",
                                 "description": "What the agent should do."},
                        "minutes": {"type": "INTEGER",
                                    "description": "Time budget in minutes."},
                        "deliver": {"type": "STRING", "enum": ["voice", "panel", "silent"],
                                    "description": "How the result is delivered."},
                    },
                    "required": ["task"],
                },
                permissions=(EXECUTE,),
                timeout=30.0,
                available=_agent_available(info.name),
                verify=_verify_delegation,
                source="agent",
                tags=(info.name, *info.tools),
            )
            if self.register(cap)["ok"]:
                added += 1
        return added

    def load_features(self) -> int:
        """One capability per native feature in `features/` the runtime can run."""
        from app.ai.core.dynamic_registry import DynamicToolRegistry
        DynamicToolRegistry.initialize()
        added = 0
        for row in DynamicToolRegistry.list_skills():
            name = str(row.get("name") or "")
            if not name:
                continue
            skill = DynamicToolRegistry.get_skill(name)
            schema = dict(getattr(skill, "parameters", None) or _EMPTY_SCHEMA)
            if schema.get("type") != "OBJECT":
                schema = dict(_EMPTY_SCHEMA)
            cap = Capability(
                id=f"feature.{name}",
                name=name.replace("_", " "),
                description=str(row.get("description") or f"The {name} feature."),
                category="features",
                handler=_feature_handler(name),
                input_schema=schema,
                permissions=infer_permissions(name, str(row.get("description") or "")),
                timeout=120.0,
                available=_feature_available(name),
                source="feature",
                tags=(name,),
                idempotent=True,
            )
            if self.register(cap)["ok"]:
                added += 1
        return added

    def load_skills(self) -> int:
        """One capability per Markdown skill in `skills/`, exposing its protocol."""
        from app.ai.core.skills_engine import UniversalSkillsEngine
        engine = UniversalSkillsEngine.get_instance()
        try:
            engine.reload_skills()
        except Exception:                                    # noqa: BLE001
            pass
        added = 0
        for row in engine.list_skills():
            name = str(row.get("name") or "")
            if not name:
                continue
            slug = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
            if not _ID_RE.match(f"skill.{slug}"):
                continue
            cap = Capability(
                id=f"skill.{slug}",
                name=f"{name} skill",
                description=str(row.get("description") or f"The {name} skill protocol."),
                category="skills",
                handler=_skill_handler(name),
                input_schema={
                    "type": "OBJECT",
                    "properties": {
                        "query": {"type": "STRING",
                                  "description": "The user's intent for this skill."},
                    },
                },
                permissions=(READ,),
                timeout=15.0,
                available=_skill_available(name),
                source="skill",
                tags=(name, slug),
                idempotent=True,
            )
            if self.register(cap)["ok"]:
                added += 1
        return added

    # ─────────────────────────────────────────────────────────────────────────
    #  Core capabilities — the subsystems that are not tools
    # ─────────────────────────────────────────────────────────────────────────
    def _register_core(self) -> None:
        for cap in _CORE_CAPABILITIES:
            result = self.register(cap)
            if not result["ok"]:
                self._log.append(dict(event="core_register_failed", id=cap.id,
                                      error=result["error"], at=time.time()))


# ─────────────────────────────────────────────────────────────────────────────
#  Handlers — thin adapters over the modules that already own the behaviour
# ─────────────────────────────────────────────────────────────────────────────
def _action_handler(name: str) -> Callable[[dict, dict], Any]:
    def run(args: dict, ctx: dict) -> Any:
        return tools_mod.tools.execute(
            name, args, player=ctx.get("player"),
            session_memory=ctx.get("session_memory"),
            confirmed=bool(ctx.get("confirmed", False)),
            source=str(ctx.get("source") or "model"),
            timeout=float(ctx.get("tool_timeout") or 170.0))
    return run


def _plugin_handler(name: str) -> Callable[[dict, dict], Any]:
    return _action_handler(name)


def _plugin_available(name: str) -> Callable[[], Any]:
    def check() -> Any:
        from memory.config_manager import get_plugin_enabled
        if not get_plugin_enabled(name):
            return False, f"the {name} plugin is disabled in settings"
        return True, ""
    return check


def _agent_handler(name: str) -> Callable[[dict, dict], Any]:
    def run(args: dict, ctx: dict) -> Any:
        from app.ai.core.intelligence import agents as agents_mod
        delegation = agents_mod.agents.delegate(
            str(args.get("task") or ""), agent=name,
            player=ctx.get("player"), minutes=args.get("minutes"),
            deliver=str(args.get("deliver") or "voice"),
            parent=str(ctx.get("execution_id") or ""), depth=1)
        return dict(ok=delegation.ok, result=delegation.as_dict(),
                    error="" if delegation.ok else delegation.reason)
    return run


def _agent_available(name: str) -> Callable[[], Any]:
    def check() -> Any:
        from app.ai.core.intelligence import agents as agents_mod
        ok = agents_mod.agents.get(name) is not None
        return (ok, "" if ok else f"there is no agent profile called {name!r}")
    return check


def _verify_delegation(payload: Any) -> Any:
    """A delegation is verified by an id the engine can look up, not by text."""
    if not isinstance(payload, dict):
        return False, "the delegation returned no structured result"
    if not payload.get("ok"):
        return False, str(payload.get("error") or "the delegation was refused")
    info = payload.get("result") or {}
    if not isinstance(info, dict) or not info.get("task_id"):
        return False, "the delegation reported success without a task id"
    return True, ""


def _feature_handler(name: str) -> Callable[[dict, dict], Any]:
    def run(args: dict, ctx: dict) -> Any:
        from app.ai.core.dynamic_registry import DynamicToolRegistry
        # A feature that draws on the HUD (circuit_schematic does) receives the
        # player from the shared context, the same way actions do. Without this
        # the feature had no thread-safe way to show its result and fell back to
        # building its own widget.
        call_args = dict(args)
        player = ctx.get("player")
        if player is not None:
            call_args.setdefault("player", player)
        result = DynamicToolRegistry.execute_sync(name, call_args)
        return dict(ok=not (isinstance(result, str) and result.startswith("Error:")),
                    result=result)
    return run


def _feature_available(name: str) -> Callable[[], Any]:
    def check() -> Any:
        from app.ai.core.dynamic_registry import DynamicToolRegistry
        skill = DynamicToolRegistry.get_skill(name)
        if skill is None:
            return False, f"the {name} feature is not installed"
        if not skill.active:
            return False, f"the {name} feature is deactivated"
        return True, ""
    return check


def _skill_handler(name: str) -> Callable[[dict, dict], Any]:
    def run(args: dict, ctx: dict) -> Any:
        from app.ai.core.skills_engine import UniversalSkillsEngine
        return UniversalSkillsEngine.get_instance().execute_skill(
            name, str(args.get("query") or ""))
    return run


def _skill_available(name: str) -> Callable[[], Any]:
    def check() -> Any:
        from app.ai.core.skills_engine import UniversalSkillsEngine
        return (UniversalSkillsEngine.get_instance().get_skill(name) is not None,
                f"the {name} skill is not installed")
    return check


# ── core subsystem handlers ──────────────────────────────────────────────────
def _status_handler(args: dict, ctx: dict) -> Any:
    from app.ai.core.intelligence.orchestrator import orchestrator
    return dict(ok=True, result=orchestrator.status())


def _capabilities_handler(args: dict, ctx: dict) -> Any:
    return dict(ok=True, result=registry.inventory(full=True))


def _routing_handler(args: dict, ctx: dict) -> Any:
    from app.ai.core.intelligence import router as router_mod
    return dict(ok=True, result=router_mod.router.describe())


def _memory_recall_handler(args: dict, ctx: dict) -> Any:
    from app.ai.core.intelligence import context as context_mod
    text = context_mod.memory.recall(str(args.get("query") or ""),
                                     limit=int(args.get("limit") or 8),
                                     target=str(args.get("target") or "cloud"))
    return dict(ok=True, result=text, text=text)


def _memory_remember_handler(args: dict, ctx: dict) -> Any:
    from app.ai.core.intelligence import context as context_mod
    out = context_mod.memory.remember(str(args.get("key") or ""),
                                      str(args.get("value") or ""),
                                      str(args.get("category") or "notes"))
    if not out.get("ok"):
        out["error"] = out.get("reason") or "the memory write was refused"
    return out


def _memory_forget_handler(args: dict, ctx: dict) -> Any:
    from app.ai.core.intelligence import context as context_mod
    out = context_mod.memory.forget(str(args.get("key") or ""),
                                    str(args.get("category") or "notes"))
    if not out.get("ok"):
        out["error"] = out.get("reason") or "the memory removal was refused"
        return out
    # The store reports a miss in its text rather than a flag. Repeating that as
    # success would tell the user something was deleted when it was not.
    text = str(out.get("result") or "")
    if text.startswith("Not found"):
        return dict(ok=False, error=text, result=text)
    return dict(ok=True, result=text, text=text)


def _memory_list_handler(args: dict, ctx: dict) -> Any:
    from app.ai.core.intelligence import context as context_mod
    entries = context_mod.memory.all_entries()
    return dict(ok=True, result=entries[:int(args.get("limit") or 50)])


def _security_status_handler(args: dict, ctx: dict) -> Any:
    from app.ai.core import security_gateway
    return dict(ok=True, result=security_gateway.status())


def _security_audit_handler(args: dict, ctx: dict) -> Any:
    from app.ai.core import security_gateway
    return dict(ok=True, result=security_gateway.audit_tail(int(args.get("limit") or 20)))


def _security_verify_handler(args: dict, ctx: dict) -> Any:
    from app.ai.core import security_gateway
    return dict(ok=True, result=security_gateway.verify_audit())


def _backup_status_handler(args: dict, ctx: dict) -> Any:
    from app.ai.core.self_backup import get_self_backup_engine
    return dict(ok=True, result=get_self_backup_engine().status())


def _backup_list_handler(args: dict, ctx: dict) -> Any:
    from app.ai.core.self_backup import get_self_backup_engine
    records = get_self_backup_engine().list_backups()
    return dict(ok=True, result=[r.as_dict() for r in records][:int(args.get("limit") or 20)])


def _backup_create_handler(args: dict, ctx: dict) -> Any:
    from app.ai.core.self_backup import get_self_backup_engine
    sources = args.get("sources") or []
    if not isinstance(sources, list) or not sources:
        return dict(ok=False, error="a backup needs at least one source path")
    record = get_self_backup_engine().create(
        sources, label=str(args.get("label") or "ai-requested"))
    return dict(ok=True, result=record.as_dict())


def _local_models_handler(args: dict, ctx: dict) -> Any:
    from app.ai.core.local_brain import local_brain
    result = dict(online=bool(local_brain.is_available()),
                  active_model=local_brain.default_model,
                  offline_mode=bool(local_brain.enabled))
    if result["online"]:
        result["installed"] = local_brain.list_installed_models()
    else:
        result["installed"] = []
    return dict(ok=True, result=result)


def _tasks_list_handler(args: dict, ctx: dict) -> Any:
    from app.ai.core.intelligence import agents as agents_mod
    rows = agents_mod.agents.list_tasks(int(args.get("limit") or 20),
                                        player=ctx.get("player"))
    return dict(ok=True, result=rows)


def _task_status_handler(args: dict, ctx: dict) -> Any:
    from app.ai.core.intelligence import agents as agents_mod
    row = agents_mod.agents.get_task(str(args.get("task_id") or ""),
                                     player=ctx.get("player"))
    if row is None:
        return dict(ok=False, error="there is no task with that id")
    return dict(ok=True, result=row)


def _task_cancel_handler(args: dict, ctx: dict) -> Any:
    from app.ai.core.intelligence import agents as agents_mod
    ok = agents_mod.agents.cancel(str(args.get("task_id") or ""),
                                  finish=bool(args.get("finish")),
                                  player=ctx.get("player"))
    return dict(ok=ok, result=dict(cancelled=ok),
                error="" if ok else "the task could not be cancelled")


def _routines_list_handler(args: dict, ctx: dict) -> Any:
    from app.ai.core.routines import desktop as routines_desktop
    engine = routines_desktop.engine()
    if engine is None:
        return dict(ok=False,
                    error="the routine engine is not running in this process")
    return dict(ok=True, result=engine.list()[:int(args.get("limit") or 50)])


def _skills_list_handler(args: dict, ctx: dict) -> Any:
    from app.ai.core.skills_engine import UniversalSkillsEngine
    return dict(ok=True, result=UniversalSkillsEngine.get_instance().list_skills())


def _science_models_handler(args: dict, ctx: dict) -> Any:
    from app.ai.core.intelligence import science_models
    return dict(ok=True, result=science_models())


def _science_calculate_handler(args: dict, ctx: dict) -> Any:
    from app.ai.core.intelligence import calculate_science
    result = calculate_science(str(args.get("model") or ""), args.get("inputs"))
    return dict(ok=bool(result.get("ok")), result=result,
                error="" if result.get("ok") else str(result.get("error") or "calculation failed"))


def _quantitative_solve_handler(args: dict, ctx: dict) -> Any:
    from app.ai.core.intelligence import solve_quantitative
    result = solve_quantitative(args.get("problem"))
    return dict(ok=bool(result.get("ok")), result=result,
                error="" if result.get("ok") else str(result.get("error") or "calculation failed"))


def _reasoning_infer_handler(args: dict, ctx: dict) -> Any:
    from app.ai.core.intelligence import infer
    result = infer(args.get("problem"))
    return dict(ok=bool(result.get("ok")), result=result,
                error="" if result.get("ok") else str(result.get("error") or "inference failed"))


def _planning_dependencies_handler(args: dict, ctx: dict) -> Any:
    from app.ai.core.intelligence import plan
    result = plan(args.get("tasks"), args.get("progress"))
    return dict(ok=bool(result.get("ok")), result=result,
                error="" if result.get("ok") else str(result.get("error") or "planning failed"))


def _research_study_handler(args: dict, ctx: dict) -> Any:
    from app.ai.core.intelligence import analyze_study
    result = analyze_study(args.get("study"))
    return dict(ok=bool(result.get("ok")), result=result,
                error="" if result.get("ok") else str(result.get("error") or "study analysis failed"))


def _routines_available() -> Any:
    from app.ai.core.routines import desktop as routines_desktop
    return (routines_desktop.engine() is not None,
            "the routine engine is not running in this process")


_STRING = {"type": "STRING"}


_CORE_CAPABILITIES: tuple[Capability, ...] = (
    Capability(
        "ai.status", "Assistant status",
        "What the assistant is running on right now: engine, providers, routing, "
        "health, agents and capability readiness. Read-only.",
        "intelligence", _status_handler,
        input_schema=dict(_EMPTY_SCHEMA), permissions=(READ,), timeout=20.0,
        idempotent=True, source="core", tags=("status", "health", "engine")),
    Capability(
        "ai.capabilities", "Capability inventory",
        "Every capability this assistant has, with its availability and permissions.",
        "intelligence", _capabilities_handler,
        input_schema=dict(_EMPTY_SCHEMA), permissions=(READ,), timeout=30.0,
        idempotent=True, source="core", tags=("inventory", "capabilities", "tools")),
    Capability(
        "ai.routing", "Provider routing",
        "Why a request goes to the model it goes to: engine, sidecar, coding and "
        "local providers.",
        "intelligence", _routing_handler,
        input_schema=dict(_EMPTY_SCHEMA), permissions=(READ,), timeout=10.0,
        idempotent=True, source="core", tags=("routing", "provider")),
    Capability(
        "science.models", "Scientific model catalogue",
        "List available deterministic scientific calculations, SI input and output units, assumptions and sources.",
        "science", _science_models_handler,
        input_schema=dict(_EMPTY_SCHEMA), permissions=(READ,), timeout=10.0,
        idempotent=True, source="core", tags=("science", "physics", "chemistry", "models")),
    Capability(
        "science.calculate", "Calculate a scientific model",
        "Calculate kinetic energy, ideal gas pressure, Newtonian circular orbit values, or ideal resistor power using SI inputs. Returns equation checks and assumptions.",
        "science", _science_calculate_handler,
        input_schema={"type": "OBJECT", "properties": {
            "model": {"type": "STRING", "enum": ["kinetic_energy", "ideal_gas_pressure", "circular_orbit", "resistor_power"]},
            "inputs": {"type": "OBJECT"}}, "required": ["model", "inputs"],
            "additionalProperties": False},
        permissions=(READ,), timeout=10.0, idempotent=True, source="core",
        tags=("science", "physics", "calculate", "engineering")),
    Capability(
        "math.quantitative.solve", "Solve a structured arithmetic problem",
        "Calculate exact rational arithmetic from supplied inputs and steps, then check the calculation certificate and constraints.",
        "reasoning", _quantitative_solve_handler,
        input_schema={"type": "OBJECT", "properties": {"problem": {"type": "OBJECT"}},
            "required": ["problem"], "additionalProperties": False},
        permissions=(READ,), timeout=10.0, idempotent=True, source="core",
        tags=("math", "arithmetic", "reasoning", "verification")),
    Capability(
        "reasoning.infer", "Evaluate structured logical hypotheses",
        "Apply supplied propositional rules to verified observations, observations and assumptions. Report evidence provenance, contradictions and undetermined hypotheses.",
        "reasoning", _reasoning_infer_handler,
        input_schema={"type": "OBJECT", "properties": {"problem": {"type": "OBJECT"}},
            "required": ["problem"], "additionalProperties": False},
        permissions=(READ,), timeout=15.0, idempotent=True, source="core",
        tags=("reasoning", "logic", "evidence", "hypothesis")),
    Capability(
        "planning.dependencies", "Plan task dependencies",
        "Order supplied tasks and identify ready, waiting and blocked work. Completion requires a caller supplied successful verification before dependents become ready.",
        "planning", _planning_dependencies_handler,
        input_schema={"type": "OBJECT", "properties": {
            "tasks": {"type": "ARRAY"}, "progress": {"type": "OBJECT"}},
            "required": ["tasks"], "additionalProperties": False},
        permissions=(READ,), timeout=10.0, idempotent=True, source="core",
        tags=("planning", "dependencies", "tasks", "verification")),
    Capability(
        "research.study.analyze", "Analyze paired measurements",
        "Analyze supplied paired numerical observations with a seeded bootstrap interval, declared direction and threshold. The analysis does not verify measurements or study design.",
        "research", _research_study_handler,
        input_schema={"type": "OBJECT", "properties": {"study": {"type": "OBJECT"}},
            "required": ["study"], "additionalProperties": False},
        permissions=(READ,), timeout=30.0, idempotent=True, source="core",
        tags=("research", "statistics", "experiment", "benchmark")),
    Capability(
        "memory.recall", "Recall memory",
        "Search the user's stored memory for the entries relevant to a query.",
        "memory", _memory_recall_handler,
        input_schema={"type": "OBJECT", "properties": {
            "query": dict(_STRING, description="What to look for."),
            "limit": {"type": "INTEGER", "description": "Maximum entries."},
            "target": {"type": "STRING", "enum": ["cloud", "local"],
                       "description": "Where the text will be sent."}},
            "required": ["query"]},
        permissions=(READ,), timeout=20.0, idempotent=True, source="core",
        tags=("memory", "context")),
    Capability(
        "memory.remember", "Remember a fact",
        "Store one user fact in persistent memory. Refuses an unchanged duplicate.",
        "memory", _memory_remember_handler,
        input_schema={"type": "OBJECT", "properties": {
            "key": dict(_STRING, description="Short label for the fact."),
            "value": dict(_STRING, description="The fact to store."),
            "category": dict(_STRING, description="Memory section, default notes.")},
            "required": ["key", "value"]},
        permissions=(WRITE,), timeout=20.0, source="core",
        tags=("memory", "remember")),
    Capability(
        "memory.forget", "Forget a fact",
        "Remove one stored memory entry. Destructive; requires confirmation.",
        "memory", _memory_forget_handler,
        input_schema={"type": "OBJECT", "properties": {
            "key": dict(_STRING, description="The entry to remove."),
            "category": dict(_STRING, description="Memory section, default notes.")},
            "required": ["key"]},
        permissions=(WRITE,), timeout=20.0, confirm_always=True, source="core",
        tags=("memory", "forget", "delete")),
    Capability(
        "memory.list", "List memory",
        "List the stored memory entries, newest sections first.",
        "memory", _memory_list_handler,
        input_schema={"type": "OBJECT", "properties": {
            "limit": {"type": "INTEGER", "description": "Maximum entries."}}},
        permissions=(READ,), timeout=20.0, idempotent=True, source="core",
        tags=("memory", "list")),
    Capability(
        "security.status", "Security status",
        "Policy, audit-chain health, sandbox status and fail-closed state.",
        "security", _security_status_handler,
        input_schema=dict(_EMPTY_SCHEMA), permissions=(READ,), timeout=30.0,
        idempotent=True, source="core", tags=("security", "audit", "policy")),
    Capability(
        "security.audit", "Security audit tail",
        "The most recent records from the tamper-evident security audit log.",
        "security", _security_audit_handler,
        input_schema={"type": "OBJECT", "properties": {
            "limit": {"type": "INTEGER", "description": "How many records."}}},
        permissions=(READ,), timeout=20.0, idempotent=True, source="core",
        tags=("security", "audit", "log")),
    Capability(
        "security.audit.verify", "Verify the audit chain",
        "Re-check the hash chain of the security audit log and report whether it is intact.",
        "security", _security_verify_handler,
        input_schema=dict(_EMPTY_SCHEMA), permissions=(READ,), timeout=60.0,
        idempotent=True, source="core", tags=("security", "audit", "integrity")),
    Capability(
        "backup.status", "Backup status",
        "How many verified backups exist, their size and the newest one.",
        "backup", _backup_status_handler,
        input_schema=dict(_EMPTY_SCHEMA), permissions=(READ,), timeout=30.0,
        idempotent=True, source="core", tags=("backup", "restore")),
    Capability(
        "backup.list", "List backups",
        "The complete, published backups on this install, newest first.",
        "backup", _backup_list_handler,
        input_schema={"type": "OBJECT", "properties": {
            "limit": {"type": "INTEGER", "description": "How many records."}}},
        permissions=(READ,), timeout=30.0, idempotent=True, source="core",
        tags=("backup", "list")),
    Capability(
        "backup.create", "Create a backup",
        "Copy the named sources into a new integrity-checked backup. "
        "Administrative; requires explicit approval.",
        "backup", _backup_create_handler,
        input_schema={"type": "OBJECT", "properties": {
            "sources": {"type": "ARRAY",
                        "description": "Files or folders to back up, inside the project."},
            "label": dict(_STRING, description="A short label for this backup.")},
            "required": ["sources"]},
        permissions=(ADMIN, WRITE), timeout=600.0, confirm_always=True,
        source="core", tags=("backup", "create")),
    Capability(
        "models.local", "Local model status",
        "Whether a local model runtime is reachable, which model is active, and "
        "whether offline mode is engaged.",
        "intelligence", _local_models_handler,
        input_schema=dict(_EMPTY_SCHEMA), permissions=(READ,), timeout=30.0,
        idempotent=True, source="core", tags=("local", "ollama", "model")),
    Capability(
        "agent.tasks", "List agent tasks",
        "Background agent tasks the task engine knows about, with their state.",
        "agents", _tasks_list_handler,
        input_schema={"type": "OBJECT", "properties": {
            "limit": {"type": "INTEGER", "description": "How many tasks."}}},
        permissions=(READ,), timeout=20.0, idempotent=True, source="core",
        tags=("agent", "task", "background")),
    Capability(
        "agent.task.status", "Agent task status",
        "One background task's state, result and elapsed time.",
        "agents", _task_status_handler,
        input_schema={"type": "OBJECT", "properties": {
            "task_id": dict(_STRING, description="The task id.")},
            "required": ["task_id"]},
        permissions=(READ,), timeout=20.0, idempotent=True, source="core",
        tags=("agent", "task", "status")),
    Capability(
        "agent.task.cancel", "Cancel an agent task",
        "Stop a running or queued background task.",
        "agents", _task_cancel_handler,
        input_schema={"type": "OBJECT", "properties": {
            "task_id": dict(_STRING, description="The task id."),
            "finish": {"type": "BOOLEAN",
                       "description": "Deliver what it already has instead of discarding."}},
            "required": ["task_id"]},
        permissions=(WRITE, EXECUTE), timeout=20.0, source="core",
        tags=("agent", "cancel", "stop")),
    Capability(
        "automation.routines", "List routines",
        "Scheduled and event-driven routines the assistant runs on its own.",
        "automation", _routines_list_handler,
        input_schema={"type": "OBJECT", "properties": {
            "limit": {"type": "INTEGER", "description": "How many routines."}}},
        permissions=(READ,), timeout=20.0, available=_routines_available,
        idempotent=True, source="core", tags=("routines", "schedule", "automation")),
    Capability(
        "skills.list", "List skills",
        "Markdown skills installed from the community or the workspace.",
        "skills", _skills_list_handler,
        input_schema=dict(_EMPTY_SCHEMA), permissions=(READ,), timeout=20.0,
        idempotent=True, source="core", tags=("skills", "protocol")),
)


# ─────────────────────────────────────────────────────────────────────────────
#  Small helpers
# ─────────────────────────────────────────────────────────────────────────────
_STOP = frozenset("""
a an the and or of for to in on with without by from is are be do does did this
that these those it its as at into over under then than so if not no you your
please can could would should what how which who whom me my i we our us
""".split())


def _normalise_availability(value: Any) -> tuple[bool, str, str]:
    """(ready, detail, state) from whatever an availability check returned."""
    if isinstance(value, dict):
        ok = bool(value.get("ok", value.get("ready", False)))
        detail = str(value.get("detail") or value.get("error") or "")
        state = str(value.get("state") or ("ready" if ok else "unavailable"))
        return ok, detail, state
    if isinstance(value, (tuple, list)) and len(value) >= 1:
        ok = bool(value[0])
        detail = str(value[1]) if len(value) > 1 else ""
        return ok, detail, "ready" if ok else "unavailable"
    ok = bool(value)
    return ok, "" if ok else "the capability reported that it is not available", (
        "ready" if ok else "unavailable")


def _normalise_verification(value: Any) -> tuple[bool, str]:
    if isinstance(value, (tuple, list)) and len(value) >= 1:
        return bool(value[0]), (str(value[1]) if len(value) > 1 else "")
    if isinstance(value, dict):
        return bool(value.get("ok")), str(value.get("detail") or value.get("error") or "")
    return bool(value), "" if value else "verification failed"


# Tools built on `core.outcome` state their own failure in the returned text:
#   status=failed action=... reason="..." -- This did NOT happen.
# Phase III found that such a string was counted as verified success, because a
# non-dict payload had no structured flag to read. It has one now.
# Phase IV added the plain-English failure sentences the tools already return.
# `actions/reminder.py` answers "system error: I couldn't register the reminder
# with the system scheduler." and the registry used to count that as success.
_FAILURE_MARKERS = ("status=failed", "this did not happen", "system error",
                    "i couldn't", "operation failed", "could not be completed",
                    "unknown action", "invalid action", "unrecognised action",
                    "unsupported action")


def _failure_reason(payload: Any) -> str:
    """The reason a text payload says it failed, or an empty string."""
    if not isinstance(payload, str):
        return ""
    # Case-insensitive: the tools write "Unknown action" and "system error"
    # with different capitalisation.
    head = payload.strip()[:240].lower()
    if not any(marker in head for marker in _FAILURE_MARKERS):
        return ""
    quoted = re.search(r'reason="([^"]*)"', payload)
    if quoted:
        return quoted.group(1)
    bare = re.search(r"reason=([^\s]+)", payload)
    if bare:
        return bare.group(1)
    # No machine-readable reason: hand back the sentence the tool wrote, so the
    # person sees "Unknown action: 'create'" and not a generic message.
    return payload.strip()[:200] or "the action reported failure"


def failure_reason(payload: Any) -> str:
    """Public helper for adapters that wrap tool results in structured payloads."""
    return _failure_reason(payload)


def _unwrap(payload: Any) -> tuple[Any, bool | None, str]:
    """(result, handler_ok, error) from a handler's return value."""
    if isinstance(payload, dict):
        ok = payload.get("ok")
        error = str(payload.get("error") or "")
        if "result" in payload:
            return payload["result"], (bool(ok) if ok is not None else None), error
        if "text" in payload:
            return payload["text"], (bool(ok) if ok is not None else None), error
        if ok is not None:
            return payload, bool(ok), error
    reason = _failure_reason(payload)
    if reason:
        return payload, False, reason
    return payload, None, ""


def _as_text(result: Any) -> str:
    if result is None:
        return ""
    if isinstance(result, str):
        return result
    if isinstance(result, (int, float, bool)):
        return str(result)
    try:
        import json
        return json.dumps(result, ensure_ascii=False, default=str)[:4000]
    except Exception:                                        # noqa: BLE001
        return str(result)[:4000]


# The process-wide registry, matching every other singleton in this package.
registry = UniversalCapabilityRegistry()
