"""The one place a tool call can be authorised, validated and run.

WHY AN AUTHORISATION LAYER EXISTS AT ALL
    `main.py` already has a dispatcher, and it already refuses some things. But
    a dispatcher answers "what do I call"; it does not answer "should this be
    called at all, by this caller, with these arguments". Once a second caller
    exists — an agent, a provider, a phone dashboard, a background task — the
    answer has to be shared, or each caller invents its own.

    So this module is a boundary, not a dispatcher: it wraps the registries
    that already exist (`core/action_loader.py`, `core/plugin_loader.py`) and
    adds three checks before anything runs.

WHAT THE THREE CHECKS ARE
    1. Existence. An unknown tool is refused. A model that invents a tool name
       must not reach a `getattr` that resolves to something else.
    2. Permission. Destructive tools need explicit confirmation, and arbitrary
       command execution is refused outright for model-originated calls — not
       because it is dangerous in general, but because the thing choosing the
       command is a language model reading text that may have come from a web
       page.
    3. Argument shape. A declaration's `parameters` is a JSON schema; arguments
       that do not match it are refused before the handler sees them. This is
       cheaper than the alternative, which is a handler crashing or, worse,
       silently acting on a default.

WHAT IT DOES NOT DO
    It does not replace `main.py`'s dispatcher, and it does not try to. The
    live conversation keeps its own path, which already works and already
    handles NON_BLOCKING behaviour and result scheduling. This is the path for
    everything new.
"""
from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Risk levels, in the order they escalate.
SAFE = "safe"
CONFIRM = "confirm"
DENIED = "denied"

# Tools that hand arbitrary command execution to whoever called them. Model
# output is not a trusted caller: a page can contain "run this", and the model
# will faithfully pass it on. Refused unless a human confirmed it.
_DENY_UNCONFIRMED = re.compile(
    r"^(shell|exec|eval|run_command|execute_command|terminal|powershell|cmd|"
    r"python|subprocess|system_command)$", re.I)

# Names that touch something the user cannot trivially undo. Matched against a
# normalised name (separators -> spaces) with word boundaries, so "List skills"
# is not read as "kill" and delete_file still is read as "delete".
_CONFIRM = re.compile(
    r"\b(delete|remove|erase|wipe|format|destroy|drop|truncate|overwrite|"
    r"shutdown|restart|reboot|power_off|kill|terminate|uninstall|install|"
    r"reset|factory|move|rename|replace|"
    r"send|post|publish|upload|email|message|share|"
    r"purchase|buy|pay|transfer|checkout|order|"
    r"deploy|commit|push|force|admin|registry|"
    r"run|execute|script|macro)\b", re.I)

_SEPARATORS = re.compile(r"[^a-z0-9]+", re.I)


def _looks_privileged(name: str) -> bool:
    """True when any word of a tool name names an irreversible effect."""
    return bool(_CONFIRM.search(_SEPARATORS.sub(" ", (name or "").lower())))

# Argument values that escalate an otherwise safe tool.
_DANGEROUS_ARGS = {
    "command": re.compile(r".*", re.S),
    "cmd": re.compile(r".*", re.S),
    "script": re.compile(r".*", re.S),
    "path": re.compile(r"^([a-zA-Z]:[\\/]?|/|~|\\\\)$"),
    "target": re.compile(r"^([a-zA-Z]:[\\/]?|/|~)$"),
}


@dataclass(frozen=True)
class Decision:
    allowed: bool
    risk: str
    needs_confirmation: bool = False
    reason: str = ""

    def as_dict(self) -> dict:
        return dict(allowed=self.allowed, risk=self.risk,
                    needs_confirmation=self.needs_confirmation, reason=self.reason)


class PermissionGateway:
    """A policy table, not a sandbox.

    It answers one question about one call. The caller still has to honour the
    answer — which is why `UnifiedToolBridge.execute` is the only supported way
    in: it is the thing that refuses when the gateway says no.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._denials: list[dict] = []
        self._granted: list[dict] = []

    # ── the check ────────────────────────────────────────────────────────────
    def authorize(self, tool: str, args: dict | None = None, *,
                  confirmed: bool = False, source: str = "model",
                  known: bool = True) -> Decision:
        name = (tool or "").strip()
        try:
            from app.ai.core.security_gateway import emergency_stop_status
            if emergency_stop_status()["active"] and name.lower() not in {
                "ai_status", "system_status", "security_status", "security_audit",
                "list_capabilities", "list_agents", "memory_recall",
            }:
                return self._note(Decision(
                    False, DENIED, reason="global emergency stop is active"), name)
        except Exception:
            return self._note(Decision(
                False, DENIED, reason="global emergency stop state is unavailable"), name)
        return self._note(self._decide(name, args or {}, confirmed, known), name)

    def _decide(self, name: str, args: dict, confirmed: bool, known: bool) -> Decision:
        if not name:
            return Decision(False, DENIED, reason="no tool name was given")
        if not known:
            return Decision(False, DENIED,
                            reason=f"there is no tool called {name!r}")
        if _DENY_UNCONFIRMED.match(name):
            if not confirmed:
                return Decision(
                    False, DENIED,
                    reason=f"{name} runs arbitrary commands; a human has to "
                           f"confirm it, and model output cannot")
            return Decision(True, CONFIRM, True, f"{name} was confirmed by a human")
        if _looks_privileged(name):
            if not confirmed:
                return Decision(False, CONFIRM, True,
                                f"{name} can make a change that is not trivially undone")
            return Decision(True, CONFIRM, True, f"{name} was confirmed by a human")
        escalated = self._escalation(args)
        if escalated:
            if not confirmed:
                return Decision(False, CONFIRM, True,
                                f"{name} was given a {escalated} argument")
            return Decision(True, CONFIRM, True, f"{name} was confirmed by a human")
        return Decision(True, SAFE)

    def _escalation(self, args: dict) -> str:
        for key, pattern in _DANGEROUS_ARGS.items():
            value = args.get(key)
            if isinstance(value, str) and value.strip() and pattern.match(value.strip()):
                return key
        return ""

    def _note(self, decision: Decision, tool: str = "") -> Decision:
        with self._lock:
            bucket = self._granted if decision.allowed else self._denials
            bucket.append(dict(tool=tool, **decision.as_dict(), at=time.time()))
            del bucket[:-200]
        return decision

    def denials(self, limit: int = 20) -> list[dict]:
        with self._lock:
            return list(self._denials[-limit:])

    def summary(self) -> dict:
        with self._lock:
            return dict(denied=len(self._denials), granted=len(self._granted),
                        recent_denials=list(self._denials[-5:]))


# ─────────────────────────────────────────────────────────────────────────────
#  Argument validation
# ─────────────────────────────────────────────────────────────────────────────
_TYPES = {
    "STRING": str, "string": str, "INTEGER": int, "integer": int,
    "NUMBER": (int, float), "number": (int, float),
    "BOOLEAN": bool, "boolean": bool, "ARRAY": list, "array": list,
    "OBJECT": dict, "object": dict, "NULL": type(None), "null": type(None),
}


def validate_args(schema: dict | None, args: dict) -> list[str]:
    """Problems with `args` against a declaration's `parameters`. Empty = fine.

    Deliberately small: type, required, enum and nested objects/arrays. That is
    what the declarations in this repository actually use, and a full JSON
    Schema implementation would be a dependency for the remaining 5%.
    """
    problems: list[str] = []
    if not isinstance(args, dict):
        return ["arguments must be an object"]
    schema = schema or {}
    props = schema.get("properties") or {}
    required = schema.get("required") or []

    for name in required:
        if name not in args or args.get(name) in (None, ""):
            problems.append(f"{name} is required")

    for name, value in args.items():
        spec = props.get(name)
        if not isinstance(spec, dict):
            # Extra keys are allowed by default — the live tool declarations
            # rely on that. A declaration may opt in to strictness, and the
            # Phase G operations do: nothing the model sends is silently
            # ignored, so a misspelled safety flag cannot pass unnoticed.
            if schema.get("additionalProperties") is False:
                problems.append(f"{name} is not an argument of this capability")
            continue
        expected = spec.get("type")
        if expected:
            kinds = _TYPES.get(str(expected))
            if kinds is not None and not isinstance(value, kinds):
                # A form sends everything as a string; an integer field given
                # "3" is a caller that needs a coercion hint, not a rejection.
                if isinstance(value, str) and kinds is int:
                    if not re.fullmatch(r"-?\d+", value.strip()):
                        problems.append(f"{name} must be a whole number")
                elif isinstance(value, str) and kinds in ((int, float), float):
                    try:
                        float(value)
                    except ValueError:
                        problems.append(f"{name} must be a number")
                elif not (isinstance(value, str) and kinds is bool):
                    problems.append(f"{name} must be {expected.lower()}")
        enum = spec.get("enum")
        if enum and value not in enum:
            problems.append(f"{name} must be one of: {', '.join(map(str, enum))}")
        if isinstance(value, dict) and isinstance(spec.get("properties"), dict):
            problems.extend(validate_args(spec, value))
    return problems


def coerce_args(schema: dict | None, args: dict) -> dict:
    """Apply the numeric coercions `validate_args` tolerates."""
    props = (schema or {}).get("properties") or {}
    out = dict(args)
    for name, spec in props.items():
        if name not in out or not isinstance(spec, dict):
            continue
        value, kind = out[name], str(spec.get("type") or "").lower()
        if isinstance(value, str) and value.strip():
            if kind == "integer" and re.fullmatch(r"-?\d+", value.strip()):
                out[name] = int(value)
            elif kind == "number":
                try:
                    out[name] = float(value)
                except ValueError:
                    pass
            elif kind == "boolean" and value.strip().lower() in ("true", "false"):
                out[name] = value.strip().lower() == "true"
    return out


# ─────────────────────────────────────────────────────────────────────────────
#  The bridge
# ─────────────────────────────────────────────────────────────────────────────
@dataclass
class ToolSpec:
    name: str
    description: str = ""
    parameters: dict = field(default_factory=dict)
    source: str = "action"          # action | plugin
    valid: bool = True
    error: str = ""

    def as_dict(self) -> dict:
        return dict(name=self.name, description=self.description,
                    parameters=self.parameters, source=self.source,
                    valid=self.valid, error=self.error)


class UnifiedToolBridge:
    """Discovery and execution of every tool, with the gateway in front.

    Discovery is lazy and cached. It is expensive — importing forty actions and
    every enabled plugin — and it is exactly the cost the panel already measured
    at two hundred milliseconds, which is why nothing here runs at import time.
    """

    def __init__(self, gateway: PermissionGateway | None = None) -> None:
        self.gateway = gateway or PermissionGateway()
        self._lock = threading.RLock()
        self._specs: dict[str, ToolSpec] = {}
        self._actions = None
        self._plugins = None
        self._loaded = False

    # ── discovery ────────────────────────────────────────────────────────────
    def load(self, *, refresh: bool = False) -> dict[str, ToolSpec]:
        with self._lock:
            if self._loaded and not refresh:
                return dict(self._specs)
            self._loaded = True
            self._specs = {}
            self._actions = self._plugins = None
            root = Path(__file__).resolve().parents[2]
            quiet = lambda *_a, **_k: None                 # noqa: E731
            try:
                from app.ai.core.action_loader import discover_actions
                self._actions = discover_actions(root / "actions", logger=quiet)
                for name in self._actions.names():
                    rec = self._actions._actions.get(name)     # noqa: SLF001
                    if rec is None:
                        continue
                    self._specs[name] = ToolSpec(
                        name=rec.name, description=rec.description,
                        parameters=rec.parameters, source="action")
            except Exception as e:                         # noqa: BLE001
                print(f"[Intelligence] action discovery failed: {e}")
            try:
                from app.ai.core.plugin_loader import discover_plugins
                known = self._actions.names() if self._actions else set()
                self._plugins = discover_plugins(root / "plugins", known, logger=quiet)
                for name, rec in self._plugins._plugins.items():   # noqa: SLF001
                    if rec.valid and name not in self._specs:
                        self._specs[name] = ToolSpec(
                            name=rec.name, description=rec.description,
                            parameters=rec.parameters, source="plugin")
            except Exception as e:                         # noqa: BLE001
                print(f"[Intelligence] plugin discovery failed: {e}")
            return dict(self._specs)

    def get(self, name: str) -> ToolSpec | None:
        if not self._loaded:
            self.load()
        return self._specs.get(name)

    def names(self) -> list[str]:
        if not self._loaded:
            self.load()
        return sorted(self._specs)

    def declarations(self, names: list[str] | None = None) -> list[dict]:
        specs = self.load() if not self._loaded else self._specs
        return [dict(name=s.name, description=s.description, parameters=s.parameters)
                for key, s in specs.items() if not names or key in names]

    # ── execution ────────────────────────────────────────────────────────────
    def execute(self, name: str, args: dict | None = None, *, player=None,
                session_memory=None, confirmed: bool = False,
                source: str = "model", timeout: float = 60.0) -> dict:
        """Authorise, validate, run, and report. Never raises."""
        args = dict(args or {})
        spec = self.get(name)
        decision = self.gateway.authorize(name, args, confirmed=confirmed,
                                          source=source, known=spec is not None)
        if not decision.allowed:
            return dict(ok=False, tool=name, risk=decision.risk,
                        error=decision.reason, needs_confirmation=decision.needs_confirmation)

        problems = validate_args(spec.parameters, args)
        if problems:
            return dict(ok=False, tool=name, risk=decision.risk,
                        error="arguments do not match the tool: " + "; ".join(problems))
        args = coerce_args(spec.parameters, args)

        started = time.monotonic()
        box: dict[str, Any] = {}

        def runner() -> None:
            try:
                if spec.source == "plugin":
                    box["result"] = self._plugins.run(name, args, player=player,
                                                      session_memory=session_memory)
                else:
                    box["result"] = self._actions.run(
                        name, args, ctx={"player": player, "session_memory": session_memory})
            except Exception as e:                         # noqa: BLE001
                box["error"] = f"{type(e).__name__}: {e}"

        thread = threading.Thread(target=runner, daemon=True,
                                  name=f"tool-{name}"[:40])
        thread.start()
        thread.join(timeout)
        elapsed = time.monotonic() - started

        if thread.is_alive():
            # A tool cannot be killed safely from here; saying so is the honest
            # report. The alternative — return success and let it run unknown —
            # is how a "done" appears before the work does.
            return dict(ok=False, tool=name, risk=decision.risk, timeout=True,
                        latency=round(elapsed, 3),
                        error=f"timed out after {timeout:g}s; the tool may still be finishing")
        if "error" in box:
            return dict(ok=False, tool=name, risk=decision.risk,
                        latency=round(elapsed, 3), error=box["error"])
        return dict(ok=True, tool=name, risk=decision.risk,
                    latency=round(elapsed, 3),
                    result=str(box.get("result") or ""))


permissions = PermissionGateway()
tools = UnifiedToolBridge(permissions)
