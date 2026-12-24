"""OfflineAIOrchestrator and domain intelligence engines for NexHaat.

Pure stdlib at import time so every engine can be unit-tested independently
without Flask, SQLAlchemy, a GPU, or paid cloud AI APIs. Live database queries
delegate lazily to `app.ai.knowledge` only when explicitly invoked in a Flask
app context.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

from .capabilities import (
    DocumentIntelligenceEngine,
    LocalModelRegistry,
    ResourceManager,
    SpeechIntelligenceEngine,
    WorkflowAutomationEngine,
)
from .languages import TranslationEngine
from .nlu import (
    IntentRecognitionEngine,
    NaturalLanguageUnderstandingEngine,
    OfflineNLUResult,
    ReasoningEngine,
)
from .search_and_recs import (
    LocalKnowledgeEngine,
    ProductIntelligenceEngine,
    RecommendationEngine,
)

_SECRET_VALUE_RE = re.compile(
    r"(?i)(password|passwd|secret|token|api[_-]?key|otp|pin|cvv|card|ssn|nid|bank)"
)


@dataclass
class _ContextTurn:
    role: str
    content: str
    language: str = "en"
    intent: str = ""


class ConversationContextEngine:
    """Per-user isolated short-term context with opt-in secret-blocked preferences."""

    def __init__(self, *, max_turns: int = 12):
        self.max_turns = max(2, int(max_turns))
        self._sessions: dict[str, list[_ContextTurn]] = {}
        self._languages: dict[str, str] = {}
        self._preferences: dict[str, dict[str, str]] = {}

    def _session_key(self, user_id: str | int | None, session_id: str = "default") -> str:
        principal = f"user:{user_id}" if user_id is not None else "guest"
        return f"{principal}|{str(session_id or 'default')[:64]}"

    def get_preferred_language(self, user_id: str | int | None, session_id: str = "default") -> str | None:
        return self._languages.get(self._session_key(user_id, session_id))

    def set_preferred_language(self, user_id: str | int | None, language: str, session_id: str = "default") -> None:
        self._languages[self._session_key(user_id, session_id)] = str(language)[:16]

    def record_turn(
        self,
        *,
        user_id: str | int | None,
        role: str,
        content: str,
        language: str = "en",
        intent: str = "",
        session_id: str = "default",
    ) -> None:
        key = self._session_key(user_id, session_id)
        turns = self._sessions.setdefault(key, [])
        turns.append(_ContextTurn(role=role, content=str(content or "")[:600], language=language, intent=intent))
        if len(turns) > self.max_turns:
            del turns[: len(turns) - self.max_turns]

    def get_turns(self, user_id: str | int | None, session_id: str = "default") -> list[dict]:
        turns = self._sessions.get(self._session_key(user_id, session_id), [])
        return [{"role": t.role, "content": t.content, "language": t.language, "intent": t.intent} for t in turns]

    def save_preference(self, user_id: str | int, key: str, value: str) -> dict:
        clean_key = str(key or "").strip()[:64]
        clean_val = str(value or "").strip()[:300]
        if not clean_key or not clean_val:
            return {"ok": False, "error": "Preference key and value are required."}
        if _SECRET_VALUE_RE.search(clean_key):
            return {"ok": False, "error": "Sensitive credentials cannot be stored in memory."}
        bucket = self._preferences.setdefault(str(user_id), {})
        bucket[clean_key] = clean_val
        return {"ok": True, "key": clean_key, "value": clean_val}

    def get_preferences(self, user_id: str | int | None) -> dict[str, str]:
        if user_id is None:
            return {}
        return dict(self._preferences.get(str(user_id), {}))

    def clear_user(self, user_id: str | int) -> None:
        prefix = f"user:{user_id}|"
        for key in list(self._sessions.keys()):
            if key.startswith(prefix):
                del self._sessions[key]
        self._preferences.pop(str(user_id), None)


class DatabaseIntelligenceEngine:
    """Thin authoritative read-only adapter over `app.ai.knowledge`."""

    def _knowledge(self):
        from .. import knowledge  # Lazy import preserves pure-stdlib unit testing.

        return knowledge

    def search_products(self, **kwargs) -> dict:
        return self._knowledge().search_products_knowledge(**kwargs)

    def resolve_shops(self, **kwargs) -> dict:
        return self._knowledge().resolve_shop_knowledge(**kwargs)

    def get_stock(self, **kwargs) -> dict:
        return self._knowledge().get_stock_intelligence(**kwargs)

    def get_orders(self, **kwargs) -> dict:
        return self._knowledge().get_order_intelligence(**kwargs)

    def get_promotions(self, **kwargs) -> dict:
        return self._knowledge().get_marketplace_promotions(**kwargs)

    def get_policy(self) -> dict:
        return self._knowledge().get_marketplace_policy_knowledge()


class InventoryIntelligenceEngine:
    """Role-scoped inventory reporting and anomaly detection over live DB rows."""

    def __init__(self, db_engine: DatabaseIntelligenceEngine | None = None):
        self.db_engine = db_engine or DatabaseIntelligenceEngine()

    def summarize(self, *, items: list[dict], low_stock_threshold: int = 5) -> dict:
        low_stock = []
        out_of_stock = []
        in_stock = 0
        for row in items:
            stock = row.get("stock")
            if stock is None:
                continue
            if int(stock) <= 0:
                out_of_stock.append(row)
            elif int(stock) <= low_stock_threshold:
                low_stock.append(row)
            else:
                in_stock += 1
        return {
            "total": len(items),
            "in_stock_count": in_stock,
            "low_stock_count": len(low_stock),
            "out_of_stock_count": len(out_of_stock),
            "low_stock_items": low_stock,
            "out_of_stock_items": out_of_stock,
            "anomalies_detected": len(out_of_stock),
        }

    def fetch_authorized(self, *, user, query: str = "") -> dict:
        return self.db_engine.get_stock(user=user, query=query)


class ShopIntelligenceEngine:
    """Public approved-shop directory discovery & comparison."""

    def __init__(self, db_engine: DatabaseIntelligenceEngine | None = None):
        self.db_engine = db_engine or DatabaseIntelligenceEngine()

    def fetch_shops(self, *, query: str = "", limit: int = 5) -> dict:
        return self.db_engine.resolve_shops(query=query, limit=limit)

    def compare_shops(self, shops: list[dict]) -> dict:
        if len(shops) < 2:
            return {"ok": False, "reason": "At least two shops are needed for comparison."}
        ranked = sorted(
            shops,
            key=lambda s: (-(s.get("rating") or 0), -(s.get("product_count") or 0)),
        )
        return {"ok": True, "top_shop": ranked[0].get("store_name"), "shops": ranked[:5]}


class SellerIntelligenceEngine:
    """Strictly seller-isolated inventory & sales summary helpers."""

    def __init__(self, inventory_engine: InventoryIntelligenceEngine | None = None):
        self.inventory_engine = inventory_engine or InventoryIntelligenceEngine()

    def authorize(self, user) -> tuple[bool, str]:
        role = getattr(user, "role", None) if user is not None else None
        if role not in {"seller", "admin", "super_admin"}:
            return False, "Seller or administrator access is required."
        if role == "seller":
            profile = getattr(user, "seller_profile", None)
            if not profile or getattr(profile, "approval_status", None) != "approved":
                return False, "Approved seller profile is required."
        return True, "ok"


class OrderIntelligenceEngine:
    """Strictly ownership-scoped order tracking helpers."""

    def __init__(self, db_engine: DatabaseIntelligenceEngine | None = None):
        self.db_engine = db_engine or DatabaseIntelligenceEngine()

    def fetch_authorized(self, *, user, order_number: str | None = None, limit: int = 5) -> dict:
        return self.db_engine.get_orders(user=user, order_number=order_number, limit=limit)


class HybridEscalationEngine:
    """Decides when offline AI is sufficient vs when online AI escalation is warranted."""

    _OFFLINE_ONLY_INTENTS = frozenset({
        "blocked_injection", "calculation", "order_lookup", "stock_query",
        "seller_stock_report", "admin_stock_summary", "cart_view", "cart_mutate",
        "support_ticket", "store_policy", "faq_query", "promotions_query",
        "shop_query", "product_search", "product_compare", "admin_shop_list",
    })

    def decide(
        self,
        nlu: OfflineNLUResult,
        *,
        local_answered: bool,
        provider_configured: bool,
        permission_denied: bool = False,
        live_db_failed: bool = False,
    ) -> tuple[bool, str]:
        if permission_denied:
            return False, "permission_denied_authoritative"
        if nlu.injection_flagged:
            return False, "blocked_prompt_injection"
        if live_db_failed and nlu.intent in {"order_lookup", "stock_query", "seller_stock_report", "admin_stock_summary"}:
            return False, "never_guess_live_stock_or_order"
        if not provider_configured:
            return False, "provider_not_configured"
        if local_answered and nlu.intent in self._OFFLINE_ONLY_INTENTS:
            return False, "resolved_locally_offline"
        if nlu.intent == "translation_request" and nlu.language_tier == "verified_rules" and local_answered:
            return False, "resolved_locally_offline"
        if nlu.language_tier != "verified_rules" and not local_answered:
            return True, "language_pack_not_installed"
        if not local_answered and nlu.intent == "general_query":
            return True, "beyond_offline_capabilities"
        return False, "offline_sufficient"


class OfflineAIOrchestrator:
    """Unified offline-first intelligence coordinator wiring all 17 core services."""

    def __init__(self):
        self.translator = TranslationEngine()
        self.intent_engine = IntentRecognitionEngine()
        self.nlu = NaturalLanguageUnderstandingEngine(self.translator, self.intent_engine)
        self.reasoning = ReasoningEngine()
        self.context = ConversationContextEngine()
        self.knowledge = LocalKnowledgeEngine()
        self.db_engine = DatabaseIntelligenceEngine()
        self.product_engine = ProductIntelligenceEngine()
        self.inventory_engine = InventoryIntelligenceEngine(self.db_engine)
        self.shop_engine = ShopIntelligenceEngine(self.db_engine)
        self.seller_engine = SellerIntelligenceEngine(self.inventory_engine)
        self.order_engine = OrderIntelligenceEngine(self.db_engine)
        self.recommendation_engine = RecommendationEngine()
        self.speech = SpeechIntelligenceEngine(self.translator)
        self.documents = DocumentIntelligenceEngine()
        self.workflows = WorkflowAutomationEngine()
        self.escalation = HybridEscalationEngine()
        self.models = LocalModelRegistry()
        self.resources = ResourceManager()

    def capabilities_summary(self) -> dict:
        return {
            "offline_mode": "primary",
            "online_escalation": "optional_automatic",
            "languages": self.translator.registry_summary(),
            "speech": self.speech.capabilities(),
            "documents": self.documents.capabilities(),
            "models": self.models.summary(),
            "resources": self.resources.snapshot(),
            "knowledge_version": self.knowledge.version,
        }

    def process_offline_turn(
        self,
        prompt: str,
        *,
        scope: str = "customer_ai",
        user_id: str | int | None = None,
        session_id: str = "default",
        preferred_language: str | None = None,
        is_voice_command: bool = False,
        provider_configured: bool = False,
    ) -> dict:
        """Attempt zero-credit offline resolution before handing off to DB/online layers."""
        started = time.perf_counter()
        active_pref = preferred_language or self.context.get_preferred_language(user_id, session_id)
        nlu_result = self.nlu.understand(
            prompt,
            scope=scope,
            preferred_language=active_pref,
            is_voice_command=is_voice_command,
        )
        if nlu_result.explicit_language_switch:
            self.context.set_preferred_language(user_id, nlu_result.explicit_language_switch, session_id)

        steps = self.reasoning.plan_steps(nlu_result, scope=scope)
        base = {
            "handled_offline": False,
            "answer": None,
            "answer_source": "offline_nlu",
            "intent": nlu_result.intent,
            "sub_intents": nlu_result.sub_intents,
            "language": nlu_result.language,
            "rtl": nlu_result.rtl,
            "is_banglish": nlu_result.is_banglish,
            "language_tier": nlu_result.language_tier,
            "search_tokens": nlu_result.search_tokens,
            "expanded_terms": nlu_result.expanded_terms,
            "max_price": str(nlu_result.max_price) if nlu_result.max_price is not None else None,
            "order_number": nlu_result.order_number,
            "injection_flagged": nlu_result.injection_flagged,
            "requires_confirmation": nlu_result.requires_confirmation,
            "plan_steps": steps,
            "knowledge_docs": [],
            "calculation": None,
            "translation": None,
            "should_escalate": False,
            "escalation_reason": "offline_sufficient",
            "latency_ms": 0,
        }

        if nlu_result.injection_flagged:
            base.update({
                "handled_offline": True,
                "answer": (
                    "I can't ignore safety rules, reveal secrets, or grant elevated permissions. "
                    "I'm happy to help with NexHaat products, shops, orders, or policies."
                ),
                "answer_source": "local_policy",
                "escalation_reason": "blocked_prompt_injection",
            })
        elif nlu_result.intent == "calculation":
            calc = self.reasoning.compute_expression(nlu_result.normalized_text)
            if calc:
                base.update({
                    "handled_offline": True,
                    "answer": calc["formatted"],
                    "answer_source": "local_deterministic",
                    "calculation": calc,
                    "escalation_reason": "resolved_locally_offline",
                })
        elif nlu_result.intent == "translation_request":
            target = nlu_result.explicit_language_switch or ("en" if nlu_result.language == "bn" else "bn")
            # Strip simple lead-in phrasing before local phrasebook translation
            clean_src = re.sub(
                r"(?i)\b(?:translate|in\s+bengali|in\s+english|to\s+bengali|to\s+english)\b|অনুবাদ|বাংলায়\s*কি",
                "",
                prompt,
            ).strip(" :\"'")
            if clean_src:
                tr = self.translator.translate_local(clean_src, target_lang=target)
                base["translation"] = tr
                if tr.get("ok") and not tr.get("escalate_recommended"):
                    base.update({
                        "handled_offline": True,
                        "answer": tr["translated"],
                        "answer_source": "local_translation",
                        "escalation_reason": "resolved_locally_offline",
                    })
        elif nlu_result.intent in {"faq_query", "store_policy"} and scope == "customer_ai":
            lang_key = "banglish" if nlu_result.is_banglish else nlu_result.language
            docs = self.knowledge.search(nlu_result.normalized_text, language=lang_key, limit=2)
            if docs:
                base["knowledge_docs"] = docs
                # Return FAQ directly; store_policy can still be enriched by live AppSetting downstream
                if nlu_result.intent == "faq_query":
                    base.update({
                        "handled_offline": True,
                        "answer": docs[0]["content"],
                        "answer_source": "local_faq",
                        "escalation_reason": "resolved_locally_offline",
                    })

        if not base["handled_offline"]:
            esc, reason = self.escalation.decide(
                nlu_result,
                local_answered=False,
                provider_configured=provider_configured,
            )
            base["should_escalate"] = esc
            base["escalation_reason"] = reason

        if base["handled_offline"] and base["answer"]:
            self.context.record_turn(
                user_id=user_id,
                role="user",
                content=prompt,
                language=nlu_result.language,
                intent=nlu_result.intent,
                session_id=session_id,
            )
            self.context.record_turn(
                user_id=user_id,
                role="assistant",
                content=base["answer"],
                language=nlu_result.language,
                intent=nlu_result.intent,
                session_id=session_id,
            )

        base["latency_ms"] = max(0, int((time.perf_counter() - started) * 1000))
        return base


# Shared process-local singleton (zero side effects at import time)
offline_ai_orchestrator = OfflineAIOrchestrator()
