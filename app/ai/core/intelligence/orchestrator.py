"""One request in, one answer out — whichever subsystem ends up doing the work.

WHAT THIS IS AND IS NOT
    It is not a replacement for `main.py`. The live conversation is eight
    thousand lines that work, and rewriting it to prove a point would be the
    most expensive way possible to make the assistant worse.

    It is the single entrance for everything else: a side call, a tool, a
    background agent, a question asked from the phone dashboard or from the
    settings panel. Those callers used to each decide which subsystem to reach
    for; now they ask here and the decision is made once, in one place, from
    configuration the user can see.

THE FOUR THINGS IT DOES
    route     — `core.intelligence.router` decides the tier and the provider.
    guard     — one execution id per request, one copy of it running, a
                deadline, and a cancellation flag.
    execute   — the model, the tool bridge, or the agent registry.
    synthesise— when more than one part answered, one result the user can read.

WHAT IT WILL NOT DO
    It will not send a local-only request to a cloud provider when no local
    model is available. It returns a refusal that says so. A "fallback" that
    violates the one constraint the user set is not a fallback.
"""
from __future__ import annotations

import json
import threading
import time
import uuid
from dataclasses import dataclass, field

from app.ai.core.intelligence import agents as agents_mod
from app.ai.core.intelligence import capabilities as caps_mod
from app.ai.core.intelligence import context as context_mod
from app.ai.core.intelligence import providers as providers_mod
from app.ai.core.intelligence import registry as registry_mod
from app.ai.core.intelligence import router as router_mod
from app.ai.core.intelligence import tools as tools_mod
from app.ai.core.intelligence.evaluation import EvaluationLedger, TaskEvaluation, from_result

# Tasks that are better handed to an agent than answered in one turn. Matched
# against the request text only when the caller did not say what it wanted.
_LONG_WORK = ("research", "investigate", "draft", "prepare a report", "write a report",
              "compare and summarise", "go through", "overnight", "in the background")


@dataclass
class Execution:
    """One in-flight request, and what happened to it."""

    id: str
    kind: str
    started: float = field(default_factory=time.time)
    deadline: float = 0.0
    cancelled: threading.Event = field(default_factory=threading.Event)
    result: dict | None = None
    objective: str = ""

    def remaining(self) -> float:
        if not self.deadline:
            return float("inf")
        return max(0.0, self.deadline - time.monotonic())


class ResponseSynthesizer:
    """Turns several partial answers into one the user can read.

    Deliberately deterministic. A model call to merge three paragraphs would
    cost a round trip, could invent a fourth answer, and would make the merge
    unrepeatable. Numbered sections under one heading are honest about the
    answer having had more than one author, which is the truth.
    """

    def synthesize(self, parts: list[dict], *, title: str = "") -> str:
        kept: list[dict] = []
        seen: set[str] = set()
        for part in parts or []:
            text = (part.get("text") or part.get("result") or "").strip()
            if not text:
                continue
            fingerprint = " ".join(text.lower().split())[:400]
            if fingerprint in seen:                 # two agents found the same thing
                continue
            seen.add(fingerprint)
            kept.append({**part, "text": text})
        if not kept:
            return ""
        if len(kept) == 1:
            return kept[0]["text"]
        head = f"{title.strip()}\n\n" if title.strip() else ""
        blocks = []
        for index, part in enumerate(kept, 1):
            label = part.get("label") or part.get("agent") or part.get("model") or f"Part {index}"
            blocks.append(f"{index}. {label}\n{part['text']}")
        return head + "\n\n".join(blocks)


class UnifiedAIOrchestrator:
    """The one entrance."""

    def __init__(self) -> None:
        self.capabilities = caps_mod.capabilities
        self.providers = providers_mod.providers
        self.health = providers_mod.health
        self.settings = providers_mod.settings
        self.router = router_mod.router
        self.registry = registry_mod.registry
        self.agents = agents_mod.agents
        self.contexts = context_mod.contexts
        self.memory = context_mod.memory
        self.tools = tools_mod.tools
        self.permissions = tools_mod.permissions
        self.synthesizer = ResponseSynthesizer()
        self._lock = threading.RLock()
        self._running: dict[str, Execution] = {}
        self._finished: list[dict] = []

    # ── one model call ───────────────────────────────────────────────────────
    def ask(self, prompt, *, task: str = "one_shot", tier: str = "",
            provider: str = "", local_only: bool | None = None,
            timeout_ms: int = 30_000, config=None, as_json: bool = False,
            session: str = "", target: str = "cloud",
            _record_evaluation: bool = True) -> dict:
        """Route one prompt and return a structured result. Never raises."""
        started = time.monotonic()
        if self._emergency_stop_active():
            return dict(ok=False, text="", provider="", tier=tier, task=task,
                        routing={}, error="global emergency stop is active", latency=0.0)
        decision = self.router.route(task, local_only=local_only,
                                     provider=provider, tier=tier)
        out = dict(ok=False, text="", provider=decision.provider,
                   tier=decision.tier, task=task,
                   routing=decision.as_dict(), error="", latency=0.0)

        if decision.local_only and not decision.provider:
            # Nothing local, and the user said local. Say exactly that.
            local = self._local_fallback(prompt, task, timeout_ms)
            if local:
                out.update(ok=True, text=local, provider="local_brain")
            else:
                out["error"] = decision.reason
            out["latency"] = round(time.monotonic() - started, 3)
            self._remember_health(out, started)
            return self._record_model_evaluation(out, task) if _record_evaluation else out

        if decision.provider and decision.local_only:
            text, err = self._call_provider_direct(decision.provider, prompt,
                                                   timeout_ms, config)
            if text:
                out.update(ok=True, text=text)
            else:
                local = self._local_fallback(prompt, task, timeout_ms)
                if local:
                    out.update(ok=True, text=local, provider="local_brain")
                else:
                    out["error"] = err or "the local provider did not answer"
            out["latency"] = round(time.monotonic() - started, 3)
            self._remember_health(out, started)
            return self._record_model_evaluation(out, task) if _record_evaluation else out

        # A provider configured behind Gemini stays behind it: `core.gemini`
        # already appends the sidecar rung its own way, and passing it as the
        # lead would promote a setting the user did not change.
        lead = decision.provider if decision.provider_first else ""
        out["provider"] = lead
        text, err = self._call_gemini(prompt, decision, timeout_ms, config,
                                      as_json, provider=lead)
        out.update(ok=bool(text), text=text or "", error="" if text else err)
        out["latency"] = round(time.monotonic() - started, 3)
        self._remember_health(out, started)

        if session:
            scope = self.contexts.scope(session, privacy=context_mod.PRIVACY_LOCAL
                                        if decision.local_only else context_mod.PRIVACY_CLOUD)
            scope.add_user(str(prompt)[:4000])
            if text:
                scope.add_model(text[:4000])
        return self._record_model_evaluation(out, task) if _record_evaluation else out

    def ask_json(self, prompt, *, default=None, **kwargs) -> tuple[Any, dict]:
        """`ask`, parsed. Returns `(value, result)` so the caller keeps the evidence."""
        kwargs["as_json"] = True
        result = self.ask(prompt, **kwargs)
        if not result["ok"]:
            return default, result
        try:
            from app.ai.core.gemini import parse_json
            return parse_json(result["text"], default=default), result
        except Exception:                            # noqa: BLE001
            return default, result

    def science_models(self) -> dict:
        """Describe the available scientific models and their SI units."""
        from app.ai.core.intelligence.scientific_models import describe_models
        return describe_models()

    def calculate_science(self, model: str, inputs: dict) -> dict:
        """Run a structured scientific calculation through the central interface."""
        from app.ai.core.intelligence.scientific_models import calculate
        return calculate(model, inputs)

    def plan(self, tasks: list[dict], progress: dict | None = None) -> dict:
        """Plan structured tasks through the central interface."""
        from app.ai.core.intelligence.planning import plan
        return plan(tasks, progress)

    def infer(self, problem: dict) -> dict:
        """Evaluate structured logical hypotheses through the central interface."""
        from app.ai.core.intelligence.reasoning import infer
        return infer(problem)

    def analyze_study(self, study: dict) -> dict:
        """Analyze a structured paired study through the central interface."""
        from app.ai.core.intelligence.experiments import analyze_paired_study
        return analyze_paired_study(study)

    def solve_quantitative(self, problem: dict) -> dict:
        """Solve and verify an explicitly structured quantitative problem."""
        from app.ai.core.intelligence.quantitative import solve
        return solve(problem)

    def reason_quantitative(self, question: str, *, local_only: bool | None = None,
                            provider: str = "", timeout_ms: int = 30_000) -> dict:
        """Formulate a question with the routed model, then verify its arithmetic."""
        from app.ai.core.intelligence.quantitative import formulation_prompt

        if not isinstance(question, str) or not question.strip() or len(question) > 8000:
            return {"ok": False, "status": "invalid_question", "formulation_status": "unverified"}
        problem, route = self.ask_json(
            formulation_prompt(question.strip()), task="reasoning", local_only=local_only,
            provider=provider, timeout_ms=timeout_ms,
        )
        if not route.get("ok"):
            return {"ok": False, "status": "provider_failed", "formulation_status": "unverified",
                    "error": str(route.get("error") or "The provider did not return a response.")[:500]}
        if not isinstance(problem, dict) or "error" in problem:
            return {"ok": False, "status": "formulation_failed", "formulation_status": "unverified",
                    "error": str(problem.get("error") or "No structured problem was returned.")[:500]
                    if isinstance(problem, dict) else "No structured problem was returned."}
        calculation = self.solve_quantitative(problem)
        return {"ok": calculation["ok"],
                "status": "calculation_verified" if calculation["ok"] else calculation["status"],
                "formulation_status": "unverified", "problem": problem,
                "calculation": calculation, "provider": str(route.get("provider") or "")}

    # ── the general entrance ─────────────────────────────────────────────────
    def handle(self, request: str, *, kind: str = "", session: str = "main",
               player=None, agent: str = "", confirmed: bool = False,
               timeout_ms: int = 60_000, deadline_seconds: float = 900.0,
               background: bool | None = None, tool_args: dict | None = None,
               capability: str = "", execution_id: str = "") -> dict:
        """Classify one request, run it, and return one coherent answer.

        `kind` may be "ask", "tool", "agent", "delegate" or "capability"; left
        empty it is inferred, and the inference is reported in `chosen` so it is
        never a guess the caller cannot see.
        """
        request = (request or "").strip()
        if not request:
            return dict(ok=False, error="the request is empty", execution_id="")
        if self._emergency_stop_active():
            return dict(ok=False, error="global emergency stop is active",
                        execution_id=execution_id or "")

        ex = self._begin(execution_id, kind or "auto", deadline_seconds)
        ex.objective = request
        try:
            chosen, why = self._classify(request, kind, background, capability)
            ex.objective = (f"model-only request ({'reasoning' if len(request) >= 400 else 'one_shot'})"
                            if chosen == "ask" else request)
            scope = self.contexts.scope(session, privacy=context_mod.PRIVACY_CLOUD)

            if chosen == "capability":
                return self._finish(ex, self._run_capability(
                    capability or request, tool_args, ex, why, player=player,
                    session=session, confirmed=confirmed, source="model"))

            if chosen == "tool":
                args = dict(tool_args or {})
                name = str(args.pop("__tool__", "") or "")
                name = name or (request if self.tools.get(request) else "")
                if not name:
                    return self._finish(ex, dict(
                        ok=False, error="the request does not name a tool",
                        chosen=chosen, reason=why, execution_id=ex.id))
                # A registered action or plugin runs through the capability
                # contract, so its result is verified and logged like any other
                # capability. Only a tool the registry does not know falls back
                # to the bridge's own execution path.
                cap = self.registry.get(name)
                if cap is not None and cap.source in ("action", "plugin"):
                    return self._finish(ex, self._run_capability(
                        cap.id, args, ex, why, player=player, session=session,
                        confirmed=confirmed, source="model",
                        timeout=timeout_ms / 1000.0))
                result = self.tools.execute(name, args, player=player,
                                            confirmed=confirmed,
                                            source="model", timeout=timeout_ms / 1000.0)
                result.update(chosen=chosen, reason=why, execution_id=ex.id)
                return self._finish(ex, result)

            if chosen == "agent":
                delegation = self.agents.delegate(request, agent=agent, player=player)
                return self._finish(ex, dict(
                    ok=delegation.ok, chosen=chosen, reason=why,
                    execution_id=ex.id, task_id=delegation.task_id,
                    agent=delegation.agent,
                    text=(f"Started {delegation.agent} as {delegation.task_id}"
                          if delegation.ok else delegation.reason),
                    error="" if delegation.ok else delegation.reason))

            # "ask": include only the memory and context that this request needs.
            context_text = self._context_block(scope)
            prompt = f"{context_text}\n\n{request}".strip() if context_text else request
            result = self.ask(prompt, task="one_shot" if len(request) < 400 else "reasoning",
                              timeout_ms=timeout_ms, session="",
                              _record_evaluation=False)
            if result["ok"]:
                scope.add_user(request[:4000])
                scope.add_model(result["text"][:4000])
            result.update(chosen=chosen, reason=why, execution_id=ex.id)
            return self._finish(ex, result)
        except Exception as e:                       # noqa: BLE001
            return self._finish(ex, dict(ok=False, chosen="error",
                                         error=f"{type(e).__name__}: {e}",
                                         execution_id=ex.id))

    def fan_out(self, requests: list[str], *, parallel: bool = True,
                max_parallel: int = 3, session: str = "main",
                agent: str = "", title: str = "",
                execution_id: str = "") -> dict:
        """Several delegated tasks, then one synthesis of what came back.

        Parallel only when asked, and never more than `max_parallel` — each
        agent is a worker with its own tool budget, and three models reading
        the same page is already more quota than most questions deserve.
        """
        requests = [r.strip() for r in requests or [] if (r or "").strip()]
        if not requests:
            return dict(ok=False, error="nothing to run")
        if self._emergency_stop_active():
            return dict(ok=False, error="global emergency stop is active")
        ex = self._begin(execution_id, "fan_out", 3600)
        started: list[dict] = []
        if parallel:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=max(1, min(max_parallel, len(requests)))) as pool:
                futures = [pool.submit(self._delegate_child, ex, req, session, agent)
                           for req in requests]
                started = [f.result() for f in futures]
        else:
            started = [self._delegate_child(ex, req, session, agent) for req in requests]

        ok = [s for s in started if s.get("ok")]
        text = self.synthesizer.synthesize(
            [dict(label=s.get("agent") or "agent", text=s.get("text") or "") for s in ok],
            title=title or "Started in parallel")
        return self._finish(ex, dict(
            ok=bool(ok), chosen="fan_out", execution_id=ex.id, parts=started,
            text=text or "No task could be started.",
            error="" if ok else "; ".join(s.get("error") or "" for s in started if s.get("error"))))

    def converse(self, turns: list, user_text: str, *, system: str,
                 tool_declarations: list[dict], tool_executor,
                 tools: bool = True, on_text=None, max_rounds: int = 5,
                 ask_turn=None) -> dict:
        """Coordinate a tool-calling conversation for platform adapters.

        Provider-specific function-call encoding remains in the task brain
        adapter. Turn sequencing, duplicate-call protection, authorization,
        execution, result verification and evaluation stay here.
        """
        ex = self._begin("", "conversation", 900.0)
        ex.objective = str(user_text or "")
        turns = list(turns or []) + [{"role": "user", "text": str(user_text or "")}]
        declarations = list(tool_declarations or [])
        offered = declarations if tools else []
        names = {str(d.get("name") or ""): d for d in offered if d.get("name")}
        run_turn = ask_turn
        if run_turn is None:
            from app.ai.core.tasks.brain import ask as run_turn
        called: dict[str, str] = {}
        operations: list[dict] = []
        spoken: list[str] = []
        result = {"ok": False, "text": "", "turns": turns, "error": ""}
        try:
            rounds = max(1, min(20, int(max_rounds)))
            for round_no in range(rounds + 1):
                if ex.cancelled.is_set():
                    result["error"] = "conversation cancelled"
                    break
                final = round_no == rounds
                if final:
                    turns.append({"role": "user", "text":
                                  "Do not call any more tools. Answer now with what the tools "
                                  "returned, and say what is unfinished."})
                reply = run_turn(system, turns, None if (final or not offered) else offered)
                reply = reply if isinstance(reply, dict) else {}
                calls = list(reply.get("calls") or [])
                turns.append({"role": "model", "text": str(reply.get("text") or ""),
                              "calls": calls})
                text = str(reply.get("text") or "")
                if text:
                    spoken.append(text)
                    if on_text:
                        try:
                            on_text(text, not calls)
                        except Exception:
                            pass
                if not calls:
                    result.update(ok=bool(text), text=text or (spoken[-1] if spoken else ""))
                    break
                tool_results = []
                for index, call in enumerate(calls):
                    name = str(call.get("name") or "")
                    args = call.get("args") or {}
                    if not isinstance(args, dict):
                        args = {}
                    sig = name + json.dumps(args, sort_keys=True, ensure_ascii=False)
                    if sig not in called:
                        decl = names.get(name)
                        if not decl:
                            call_result = {"ok": False, "verified": False,
                                           "error": "tool was not offered for this turn"}
                        else:
                            cap = self._conversation_capability(name, decl, tool_executor)
                            call_result = self.registry.invoke_declared(
                                cap, args, {"source": "model", "session": "cloud",
                                            "player": None}, source="model",
                                timeout=cap.timeout)
                        called[sig] = (call_result.get("text") or call_result.get("error")
                                       or "The tool returned no result.")
                        operations.append(dict(name=name, ok=bool(call_result.get("ok")),
                                               verified=bool(call_result.get("verified")),
                                               error=str(call_result.get("error") or "")[:300]))
                    tool_results.append({"id": str(call.get("id") or f"call_{index}"),
                                         "name": name, "result": called[sig]})
                turns.append({"role": "tool", "results": tool_results})
            else:
                result.update(text=spoken[-1] if spoken else "",
                              error="conversation round budget exhausted")
            if not result.get("ok") and not result.get("error"):
                result["error"] = "the model returned no final answer"
            result["turns"] = turns
            result["chosen"] = "conversation"
            record = from_result(ex.id, ex.objective, result)
            record.executed_operations = operations
            record.verification_results = [
                {"operation": row["name"], "ok": row["verified"]} for row in operations]
            if result.get("ok"):
                record.final_status = "completed_unverified"
                record.known_limitations.append(
                    "The final model synthesis was not independently verified.")
            result["evaluation"] = record.as_dict()
            if operations:
                result["evaluation"]["ledger"] = EvaluationLedger().append(record)
            return self._finish(ex, result)
        except Exception as exc:  # noqa: BLE001
            result.update(error=f"{type(exc).__name__}: {exc}", turns=turns,
                          chosen="conversation",
                          model_unavailable=type(exc).__name__ == "NoModel")
            return self._finish(ex, result)

    def _conversation_capability(self, name: str, declaration: dict, executor) -> registry_mod.Capability:
        """Turn one scoped adapter declaration into a governed invocation."""
        import re

        from app.ai.core.intelligence.registry import failure_reason, infer_permissions

        safe = re.sub(r"[^a-z0-9_.:-]+", "_", name.lower()).strip("_") or "tool"
        schema = declaration.get("parameters") or {"type": "OBJECT", "properties": {}}
        description = str(declaration.get("description") or name)
        requires_confirmation = bool(re.search(
            r"\b(delete|remove|erase|wipe|shutdown|restart|send|publish|upload|"
            r"purchase|pay|transfer|deploy|install|run command)\b",
            name.replace("_", " "), re.I))

        def handler(args: dict, _ctx: dict) -> dict:
            try:
                value = executor(name, args)
                if isinstance(value, dict):
                    return value
                value = str(value or "")
                error = failure_reason(value)
                return dict(ok=not bool(error), result=value, error=error)
            except Exception as exc:  # noqa: BLE001
                return dict(ok=False, error=f"{type(exc).__name__}: {exc}")

        return registry_mod.Capability(
            id=f"conversation.tool.{safe}", name=name, description=description,
            category="conversation_tool", handler=handler,
            input_schema=schema, permissions=infer_permissions(name, description),
            timeout=120.0, idempotent=False, confirm_always=requires_confirmation,
            source="conversation_adapter", tool_name=name)

    # ── capabilities ─────────────────────────────────────────────────────────
    def invoke(self, capability_id: str, arguments: dict | None = None, *,
               session: str = "main", player=None, confirmed: bool = False,
               source: str = "model", execution_id: str = "",
               timeout: float | None = None) -> dict:
        """Run one capability from the universal registry, with bookkeeping.

        The registry does the validation, permission check, execution and
        verification. This adds what belongs to a request rather than to a
        capability: an execution id, the conversation scope, and the record of
        the tool turn so a later question can see what was actually done.
        """
        if self._emergency_stop_active():
            return dict(ok=False, capability=capability_id,
                        error="global emergency stop is active", execution_id=execution_id or "")
        ex = self._begin(execution_id, "capability", 900.0)
        ex.objective = capability_id
        result = self._run_capability(capability_id, arguments, ex, "",
                                      player=player, session=session,
                                      confirmed=confirmed, source=source,
                                      timeout=timeout)
        if result.get("ok"):
            scope = self.contexts.scope(session, privacy=context_mod.PRIVACY_CLOUD)
            scope.add_tool(str(result.get("capability") or capability_id),
                           str(result.get("text") or "")[:2000],
                           source=source)
        return self._finish(ex, result)

    def discover(self, query: str = "", **context) -> list[dict]:
        """Capabilities that match a request, best first, with availability."""
        return self.registry.discover(query, context)

    def capability(self, capability_id: str) -> dict | None:
        cap = self.registry.get(capability_id)
        return cap.to_dict() if cap else None

    def cancel(self, execution_id: str) -> bool:
        with self._lock:
            ex = self._running.get(execution_id)
        if ex is None:
            return False
        ex.cancelled.set()
        # A delegated agent has a task id the engine can actually stop.
        task_id = (ex.result or {}).get("task_id") if ex.result else ""
        if task_id:
            self.agents.cancel(task_id)
        return True

    def emergency_stop(self) -> int:
        """Signal every in-flight request to cancel and stop delegated agents."""
        with self._lock:
            running = list(self._running.values())
        for execution in running:
            try:
                self.cancel(execution.id)
            except Exception:
                execution.cancelled.set()
        return len(running)

    # ── status ───────────────────────────────────────────────────────────────
    def status(self, *, probe_local: bool = False, probe_tools: bool = False) -> dict:
        """Everything the panel needs, in one dict. No network unless asked."""
        engine = self.providers.active_engine()
        return dict(
            engine=engine,
            settings=self.settings.as_dict(),
            routing=self.router.describe(),
            providers=[i.as_dict() for i in self.providers.discover()],
            provider_failures=self.providers_failures(),
            health=self.health.snapshot(),
            capabilities=self.capabilities.inventory(probe_local=probe_local,
                                                     probe_tools=probe_tools),
            capability_registry=self.registry.counts(),
            agents=[a.as_dict() for a in self.agents.all()],
            contexts=self.contexts.snapshot(),
            permissions=self.permissions.summary(),
            emergency_stop=self._emergency_stop_status(),
            running=len(self._running),
        )

    @staticmethod
    def _emergency_stop_status() -> dict:
        try:
            from app.ai.core.security_gateway import emergency_stop_status
            return emergency_stop_status()
        except Exception as exc:
            return {"active": True, "reason": f"stop state unavailable: {type(exc).__name__}",
                    "fail_closed": True}

    @classmethod
    def _emergency_stop_active(cls) -> bool:
        return bool(cls._emergency_stop_status().get("active"))

    def providers_failures(self) -> dict:
        try:
            from providers import registry
            return registry.failures()
        except Exception:                            # noqa: BLE001
            return {}

    # ── internals ────────────────────────────────────────────────────────────
    def _classify(self, request: str, kind: str, background: bool | None,
                  capability: str = "") -> tuple[str, str]:
        kind = (kind or "").strip().lower()
        if kind in ("ask", "tool", "agent", "delegate", "capability"):
            return ("agent" if kind == "delegate" else kind,
                    f"the caller asked for {kind}")
        if self.tools.get(request):
            return "tool", f"{request!r} is a tool name"
        if capability or self.registry.get(request):
            return "capability", f"{capability or request!r} is a capability id"
        lowered = request.lower()
        if background is True or (background is None and len(request) > 160
                                  and any(p in lowered for p in _LONG_WORK)):
            return "agent", "the request is long-running work"
        return "ask", "a single model answer is enough"

    def _context_block(self, scope) -> str:
        """The relevant slice of memory and the current conversation.

        Only the last few turns and a ranked memory search, not the whole
        store: the cost of sending everything is paid on every request and the
        model reads it as noise.
        """
        blocks = []
        recent = scope.turns(6)
        if recent:
            blocks.append("Recent conversation:\n" + "\n".join(
                f"{t.role}: {t.text[:500]}" for t in recent))
        query = scope.last_user() or ""
        if query:
            recalled = self.memory.recall(query, limit=5, target="cloud")
            if recalled:
                blocks.append("Relevant memory:\n" + recalled[:2000])
        return "\n\n".join(blocks)

    def _call_gemini(self, prompt, decision, timeout_ms: int, config,
                     as_json: bool, *, provider: str = "") -> tuple[str, str]:
        try:
            from app.ai.core import gemini
            tier = decision.tier
            kwargs = dict(tier=tier, timeout_ms=timeout_ms, config=config)
            if provider:
                kwargs["provider"] = provider
            if as_json:
                value = gemini.as_json(prompt, **kwargs)
                if value is None:
                    return "", "no model answered, or the answer was not JSON"
                self.health.record(f"gemini:{tier}", True)
                return json.dumps(value, ensure_ascii=False), ""
            text = gemini.text(prompt, **kwargs)
            if not text:
                self.health.record(f"gemini:{tier}", False, error="no answer")
                return "", "no model on the ladder answered"
            self.health.record(f"gemini:{tier}", True)
            return text, ""
        except Exception as e:                       # noqa: BLE001
            return "", f"{type(e).__name__}: {e}"

    def _call_provider_direct(self, provider_id: str, prompt,
                              timeout_ms: int, config) -> tuple[str, str]:
        """One configured provider, with no Gemini behind it.

        Used only for local-only requests, where falling back to Gemini would
        break the constraint that made the request local in the first place.
        """
        started = time.monotonic()
        try:
            from memory.config_manager import get_provider_config
            from providers import registry
            cfg = get_provider_config(provider_id)
            missing = registry.missing_fields(provider_id, cfg)
            if missing:
                return "", f"{provider_id} is missing {', '.join(missing)}"
            inst = registry.build(provider_id, cfg)
            system = ""
            if config is not None:
                system = (getattr(config, "system_instruction", None)
                          or (config.get("system_instruction")
                              if isinstance(config, dict) else "") or "")
            messages = ([{"role": "system", "content": system}] if system else [])
            messages.append({"role": "user", "content": prompt})
            text, _calls = inst.complete(messages, tools=None,
                                         timeout=max(5.0, timeout_ms / 1000.0))
            ok = bool((text or "").strip())
            self.health.record(provider_id, ok, time.monotonic() - started,
                               "" if ok else "empty answer")
            return (text or "").strip(), "" if ok else "the provider returned nothing"
        except Exception as e:                       # noqa: BLE001
            err = f"{type(e).__name__}: {e}"
            self.health.record(provider_id, False, time.monotonic() - started, err)
            return "", err

    def _local_fallback(self, prompt, task: str, timeout_ms: int) -> str:
        """A model that is on this machine, when nothing else may be used."""
        try:
            from app.ai.core.local_brain import local_brain
            if not local_brain.is_available():
                return ""
            reply = local_brain.chat_complete(
                [{"role": "user", "content": str(prompt)}])
            choices = reply.get("choices") or []
            if choices:
                return str((choices[0].get("message") or {}).get("content") or "")
        except Exception:                            # noqa: BLE001
            pass
        return ""

    def _run_capability(self, capability_id: str, arguments: dict | None,
                        ex: Execution, why: str, *, player=None,
                        session: str = "main", confirmed: bool = False,
                        source: str = "model",
                        timeout: float | None = None) -> dict:
        result = self.registry.invoke(
            capability_id, arguments or {}, dict(
                player=player, session=session, execution_id=ex.id,
                confirmed=confirmed, source=source,
                cancel_event=ex.cancelled),
            confirmed=confirmed, source=source, timeout=timeout)
        result.update(chosen="capability", reason=why, execution_id=ex.id)
        if ex.cancelled.is_set() and result.get("ok"):
            result.update(ok=False, error="cancelled by the caller")
        return result

    def _delegate_child(self, ex: Execution, request: str, session: str,
                        agent: str) -> dict:
        if ex.cancelled.is_set():
            return dict(ok=False, error="cancelled before it started")
        delegation = self.agents.delegate(request, agent=agent,
                                          parent=ex.id, depth=1)
        return dict(ok=delegation.ok, agent=delegation.agent,
                    task_id=delegation.task_id,
                    text=(f"{delegation.agent} started as {delegation.task_id}"
                          if delegation.ok else ""),
                    error="" if delegation.ok else delegation.reason)

    def _remember_health(self, out: dict, started: float) -> None:
        subject = (f"prov:{out['provider']}" if out.get("provider")
                   else f"gemini:{out.get('tier')}")
        self.health.record(subject, bool(out.get("ok")),
                           time.monotonic() - started, out.get("error") or "")

    def record_answer(self, objective: str, *, ok: bool, provider: str = "",
                      tier: str = "", task: str = "live_conversation") -> dict:
        """Persist a content-free observation for an ordinary voice answer."""
        result = dict(ok=bool(ok), chosen="ask", task=task,
                      routing=dict(provider=provider, tier=tier,
                                   local_only=False))
        record = from_result(f"obs_{uuid.uuid4().hex[:12]}", objective, result)
        return EvaluationLedger().append(record)

    def record_tool_outcome(self, capability: str, *, ok: bool, verified: bool,
                            provider: str = "", status: str = "",
                            task_id: str = "") -> dict:
        """Persist a content-free Live Voice tool outcome, never its arguments/result."""
        safe_name = "".join(c for c in str(capability or "")
                            if c.isalnum() or c in "._:-")[:100]
        final_status = (status if status in {"confirmation_pending", "cancelled", "expired"} else
                        "verified" if ok and verified else
                        "completed_unverified" if ok else "failed")
        limitations = []
        if final_status == "completed_unverified":
            limitations.append("The capability did not report an independent verifier.")
        record = TaskEvaluation(
            task_id=str(task_id or f"live_tool_{uuid.uuid4().hex[:12]}")[:100],
            objective=f"desktop Live Voice tool ({safe_name or 'unknown'})",
            evidence=([dict(kind="routing", provider=str(provider)[:100])]
                      if provider else []),
            executed_operations=[dict(name=safe_name or "unknown", status=final_status)],
            execution_results=[dict(ok=bool(ok), status=final_status)],
            verification_results=([dict(ok=True, method="capability verifier")]
                                  if ok and verified else []),
            confidence=None,
            known_limitations=limitations,
            final_status=final_status,
        )
        return EvaluationLedger().append(record)

    # ── execution bookkeeping ────────────────────────────────────────────────
    def _begin(self, execution_id: str, kind: str, deadline_seconds: float) -> Execution:
        ex = Execution(id=execution_id or f"ex_{uuid.uuid4().hex[:12]}", kind=kind)
        if deadline_seconds:
            ex.deadline = time.monotonic() + float(deadline_seconds)
        with self._lock:
            self._running[ex.id] = ex
        return ex

    def _finish(self, ex: Execution, result: dict) -> dict:
        record = from_result(ex.id, ex.objective, result)
        result.setdefault("evaluation", record.as_dict())
        if (str(result.get("chosen") or "") in {"ask", "tool", "capability", "agent", "fan_out"}
                or result.get("task_id")):
            result["evaluation"]["ledger"] = EvaluationLedger().append(record)
        ex.result = result
        with self._lock:
            self._running.pop(ex.id, None)
            self._finished.append(dict(id=ex.id, kind=ex.kind, at=time.time(),
                                       ok=bool(result.get("ok"))))
            del self._finished[:-100]
        return result

    def _record_model_evaluation(self, result: dict, task: str) -> dict:
        """Record route and outcome only; prompts and answer text stay out of the ledger."""
        record = from_result(
            f"ask_{uuid.uuid4().hex[:12]}", f"model request ({task or 'one_shot'})",
            {**result, "chosen": "ask", "task": task or "one_shot"})
        result["evaluation"] = record.as_dict()
        result["evaluation"]["ledger"] = EvaluationLedger().append(record)
        return result


orchestrator = UnifiedAIOrchestrator()
