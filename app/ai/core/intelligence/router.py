"""Which model answers this, and why.

WHY ROUTING IS SEPARATE FROM CALLING
    `core/gemini.py` has a ladder, and the ladder is good: Live first, then
    pinned REST models, then rolling aliases, with a cooldown that rests a rung
    that failed. What it does not have — and should not, because it would make
    a 40 KB module that already works into a 50 KB one — is the ability to start
    somewhere other than the top.

    Three settings already point somewhere else and each was handled ad hoc at
    its call site:

      * the side-call provider, which should serve everything that is not the
        conversation;
      * the coding provider, which `actions/dev_agent.py` picks per job;
      * local mode, which `main.py` consults in one place and no other.

    This module turns those settings into one ordered answer. It does not call
    anything. `core/gemini.py` still makes the request, keeps the cooldown and
    the fallback; it is simply told where to start.

WHAT "LOCAL ONLY" MEANS
    A request that must not leave the machine gets a local provider or nothing.
    It does not get Gemini as a "fallback" — that is not a fallback, it is the
    exact thing the user said not to do. When no local provider is configured
    the decision says so in `reason` and leaves `candidates` empty, so the
    caller can report the truth rather than quietly going to the cloud.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.ai.core.intelligence.providers import ProviderInfo, providers, settings

# What kind of answer the caller wants. These map onto `core.gemini`'s tiers,
# which is deliberate: the router must not invent a second vocabulary for the
# same three ideas.
FAST = "fast"
SMART = "smart"
SEARCH = "search"

# Tasks that need the model to think rather than to label. Anything not listed
# is treated as a side call — the cheap, common case. Both the noun and the verb
# are listed because callers pass a task name ("coding") and, when they pass
# nothing, the request text itself ("debug this function").
_SMART_TASKS = frozenset({
    "reasoning", "reason", "planning", "plan", "coding", "code", "debugging",
    "debug", "research", "documents", "document", "analysis", "analyse",
    "analyze", "generation", "generate", "vision", "design", "explain",
    "report", "draft", "refactor",
})
# Tasks that must be grounded in sources. These stay on Google's REST models:
# a provider returns a confident answer with no `grounding_metadata` behind it,
# which is worse than saying the search could not be done.
_SEARCH_TASKS = frozenset({"search", "web_search", "grounded"})


@dataclass(frozen=True)
class RoutingDecision:
    """One routing answer. Frozen, because a decision that changed under a
    caller halfway through a retry would be a bug that is impossible to see."""

    task: str
    tier: str
    provider: str = ""                 # "" = the ladder's own order
    local_only: bool = False
    capability: str = ""
    reason: str = ""
    candidates: tuple[str, ...] = ()
    excluded: tuple[str, ...] = ()
    # Whether `provider` leads the ladder or waits behind Gemini. The side-call
    # setting has always had this as a user choice (`get_sidecar_first`), and a
    # router that quietly promoted it would change which vendor gets the
    # request without anybody asking.
    provider_first: bool = True

    def as_dict(self) -> dict:
        return dict(task=self.task, tier=self.tier, provider=self.provider,
                    local_only=self.local_only, capability=self.capability,
                    reason=self.reason, candidates=list(self.candidates),
                    excluded=list(self.excluded),
                    provider_first=self.provider_first)


class IntelligentModelRouter:
    """Chooses a starting point from task, capability and configuration.

    Stateless apart from the registries it reads, so there is nothing to keep in
    sync and nothing to invalidate when the panel writes a setting.
    """

    def route(self, task: str = "", *, capability: str = "",
              local_only: bool | None = None, provider: str = "",
              tier: str = "") -> RoutingDecision:
        task = (task or "one_shot").strip().lower()
        cfg = settings.as_dict()
        excluded: list[str] = []

        # 1. The tier follows the task unless the caller knows better. The task
        # may be a name ("coding") or the request itself ("debug this
        # function"), so both are matched rather than only exact names.
        words = set(re.findall(r"[a-z]+", task)) | set(
            re.findall(r"[a-z]+", (capability or "").lower()))
        if not tier:
            if words & _SEARCH_TASKS:
                tier = SEARCH
            elif words & _SMART_TASKS:
                tier = SMART
            else:
                tier = FAST

        # 2. An explicit provider wins: somebody named it on purpose.
        if provider:
            if local_only:
                # An explicit provider name cannot override a privacy request.
                # The catalog is authoritative about where this endpoint runs.
                try:
                    from providers import registry as adapter_registry
                    is_local = bool(adapter_registry.catalog_entry(provider).get("local"))
                except Exception:                    # noqa: BLE001
                    is_local = False
                if not is_local:
                    return RoutingDecision(
                        task, tier, local_only=True, capability=capability,
                        reason=f"{provider} is not a registered local provider; "
                               "nothing will be sent",
                        candidates=(), excluded=(provider,))
                return RoutingDecision(
                    task, tier, provider=provider, local_only=True,
                    capability=capability,
                    reason=f"local-only request served by {provider}",
                    candidates=(f"prov:{provider}",))
            return RoutingDecision(
                task, tier, provider=provider, capability=capability,
                reason=f"provider {provider} was requested explicitly",
                candidates=self._with_provider(provider, tier))

        # 3. Privacy is a hard filter, never a preference.
        wants_local = cfg.get("mode") == "pipeline" and local_only is not False
        if local_only is True:
            wants_local = True
        if wants_local:
            local = self._local_provider(capability)
            if local:
                return RoutingDecision(
                    task, tier, provider=local.id,
                    local_only=True, capability=capability,
                    reason=f"local-only request served by {local.label}",
                    candidates=(f"prov:{local.id}",),
                    excluded=tuple(excluded))
            return RoutingDecision(
                task, tier, provider="", local_only=True, capability=capability,
                reason="local-only request, but no local provider is configured "
                       "or installed — nothing will be sent to a cloud provider",
                candidates=())

        # 4. Grounded search cannot use a provider at all.
        if tier == SEARCH:
            return RoutingDecision(
                task, tier, capability=capability,
                reason="grounded search needs Gemini's grounding metadata; "
                       "providers cannot supply sources",
                candidates=(),
                excluded=("prov:*",))

        # 5. A coding job goes to the coding provider when one is set.
        if task in ("coding", "debugging") and cfg.get("coding"):
            coding = cfg["coding"]
            if self._usable(coding, capability):
                return RoutingDecision(
                    task, tier, provider=coding, capability=capability,
                    reason=f"coding tasks are routed to {coding}",
                    candidates=self._with_provider(coding, tier),
                    excluded=tuple(excluded))
            excluded.append(f"{coding} (not configured or not installed)")
        elif task in ("coding", "debugging"):
            local_coder = self._local_provider(capability)
            if local_coder and local_coder.selected_for:
                return RoutingDecision(
                    task, tier, provider=local_coder.id, capability=capability,
                    reason=f"coding tasks are routed to local {local_coder.label}",
                    candidates=(f"prov:{local_coder.id}",),
                    excluded=tuple(excluded))

        # 6. The side-call provider, which is what the setting is for.
        sidecar = cfg.get("sidecar") or ""
        if sidecar and self._usable(sidecar, capability):
            first = self._sidecar_first()
            return RoutingDecision(
                task, tier, provider=sidecar, capability=capability,
                provider_first=first,
                reason=(f"side calls are routed to configured provider {sidecar}"
                        + (" before Gemini" if first else " behind Gemini")),
                candidates=self._with_provider(sidecar, tier),
                excluded=tuple(excluded))
        if sidecar:
            excluded.append(f"{sidecar} (not configured or not installed)")

        # 7. Gemini itself. The ladder order in core/gemini.py stands.
        return RoutingDecision(
            task, tier, capability=capability,
            reason="the Gemini ladder serves this request" if cfg.get("gemini_key")
                   else "no Gemini key; only a configured provider can answer",
            candidates=(), excluded=tuple(excluded))

    # ── questions the rest of the app actually asks ──────────────────────────
    def model_ladder(self, task: str = "tool_calling", *,
                     capability: str = "", provider: str = "",
                     local_only: bool | None = None) -> list[str]:
        """Ordered rungs for a tool-calling loop.

        `core/tasks/brain.py` builds its own ladder and would otherwise have to
        re-derive the coding/sidecar preference. What it gets back is a list of
        `core.gemini` rung names — `prov:<id>` and REST model names — in the
        order they should be tried.
        """
        decision = self.route(task, capability=capability or "tools",
                              provider=provider, local_only=local_only)
        if decision.local_only and not decision.candidates:
            return []
        # A local-only choice is a hard privacy boundary. Never append Gemini
        # rungs behind the selected local adapter, even when a Gemini key exists.
        if decision.local_only:
            return list(decision.candidates)
        try:
            from app.ai.core import gemini
            has_key = gemini.api_key()
            ladder = ([m for m in gemini._LADDERS[gemini.SMART]      # noqa: SLF001
                       if m != gemini.LIVE
                       and not m.startswith(gemini.PROVIDER_PREFIX)]
                      if has_key else [])
        except Exception:                            # noqa: BLE001
            ladder = []
        out: list[str] = []
        chosen = f"prov:{decision.provider}" if decision.provider else ""
        if chosen and decision.provider_first:
            out.append(chosen)
        out.extend(m for m in ladder if m not in out)
        if chosen and not decision.provider_first:
            out.append(chosen)
        try:
            from app.ai.core import gemini
            return gemini.usable_rungs(out)
        except Exception:                            # noqa: BLE001
            return out

    def describe(self) -> dict:
        """Everything the panel needs to explain the current routing."""
        cfg = settings.as_dict()
        return dict(
            engine=providers.active_engine(),
            settings=cfg,
            sidecar=cfg.get("sidecar") or "",
            coding=cfg.get("coding") or "",
            local_available=[i.as_dict() for i in providers.discover("llm")
                             if i.local],
            reasons=self._reasons(cfg),
        )

    def _reasons(self, cfg: dict) -> list[str]:
        out = []
        if cfg.get("coding"):
            out.append(f"coding → {cfg['coding']}")
        if cfg.get("sidecar"):
            out.append(f"side calls → {cfg['sidecar']}")
        if cfg.get("mode") == "pipeline":
            out.append("conversation → provider pipeline")
        else:
            out.append("conversation → Gemini Live")
        return out

    # ── internals ────────────────────────────────────────────────────────────
    def _with_provider(self, provider: str, tier: str) -> tuple[str, ...]:
        """The chosen provider first, the Gemini ladder behind it.

        Order matters and is not a preference: a provider that is down should
        end in an answer, and `core/gemini.call` already walks a list in order
        and cools down what failed.
        """
        try:
            from app.ai.core import gemini
            rest = [m for m in gemini._LADDERS.get(tier, ())        # noqa: SLF001
                    if m != gemini.LIVE and not m.startswith(gemini.PROVIDER_PREFIX)]
        except Exception:                            # noqa: BLE001
            rest = []
        return (f"prov:{provider}", *rest)

    def _sidecar_first(self) -> bool:
        try:
            from app.ai.core import gemini
            return bool(gemini._provider_first())           # noqa: SLF001
        except Exception:                                   # noqa: BLE001
            return False

    def _usable(self, provider_id: str, capability: str) -> bool:
        info = providers.get(provider_id, "llm")
        if info is None or not info.available or not info.configured:
            return False
        if capability and capability not in ("", "tools"):
            return self._supports(info, capability)
        return True

    def _supports(self, info: ProviderInfo, capability: str) -> bool:
        try:
            from providers import registry
            decl = registry.get_declaration(info.id) or {}
            caps = dict(decl.get("caps") or {})
            if capability in caps:
                return bool(caps[capability])
        except Exception:                            # noqa: BLE001
            pass
        # A capability nobody declared is not a capability the router may claim.
        return False

    def _local_provider(self, capability: str) -> ProviderInfo | None:
        for info in providers.discover("llm"):
            if info.local is True and info.configured and info.available:
                if not capability or capability == "tools" or self._supports(info, capability):
                    return info
        return None


router = IntelligentModelRouter()
