"""OfflineAIOrchestrator and domain intelligence engines for NexHaat.

Pure stdlib at import time so every engine can be unit-tested independently
without Flask, SQLAlchemy, a GPU, or paid cloud AI APIs. Live database queries
delegate lazily to `app.ai.knowledge` only when explicitly invoked in a Flask
app context.
"""

from __future__ import annotations

import hashlib
import re
import time
import uuid
from dataclasses import dataclass, field
from decimal import Decimal

from .capabilities import (
    DocumentIntelligenceEngine,
    LocalModelRegistry,
    OfflineCapabilityRegistry,
    OfflineCapabilitySpec,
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
    answer_source: str = ""


@dataclass
class SessionState:
    """Structured short-term conversation state isolated per (user_id, session_id)."""

    active_topic: str | None = None
    last_intent: str | None = None
    last_query_term: str | None = None
    last_products: list[dict] = field(default_factory=list)
    last_shops: list[dict] = field(default_factory=list)
    last_constraints: dict = field(default_factory=dict)
    last_knowledge_doc_id: str | None = None
    last_answer_hash: str | None = None
    last_answer_source: str | None = None
    recent_fallback_hashes: list[str] = field(default_factory=list)
    pending_clarification: dict | None = None
    active_task: str | None = None
    entities: dict = field(default_factory=dict)


class AnswerQualityValidator:
    """Validates semantic relevance, language match, grounding, and non-repetition."""

    _UNSUPPORTED_CLAIM_RE = re.compile(
        r"(?i)\b(?:guaranteed\s+profit|i\s+have\s+placed\s+your\s+order|payment\s+succeeded|"
        r"i\s+charged\s+your\s+card|i\s+deleted\s+your\s+account)\b"
    )

    @staticmethod
    def signature(text: str) -> str:
        norm = re.sub(r"\s+", " ", str(text or "").strip().lower())
        return hashlib.sha256(norm.encode("utf-8", errors="ignore")).hexdigest()[:16]

    def validate(
        self,
        *,
        answer: str,
        nlu: OfflineNLUResult,
        answer_source: str,
        context_used: bool,
        previous_fallback_hashes: list[str],
        handled_offline: bool,
    ) -> dict:
        issues: list[str] = []
        sig = self.signature(answer)

        # Check language alignment for BN script
        lang_ok = True
        if nlu.language == "bn" and not nlu.is_banglish and answer:
            has_bn = any("\u0980" <= ch <= "\u09FF" for ch in answer)
            if not has_bn and answer_source not in {"local_deterministic", "local_translation"}:
                lang_ok = False
                issues.append("language_mismatch_expected_bn")

        # Check unsupported claims
        unsupported = bool(self._UNSUPPORTED_CLAIM_RE.search(answer or ""))
        if unsupported:
            issues.append("unsupported_transactional_claim")

        # Check context usage when reference markers present
        needs_context = bool(set(nlu.references) & {"cheaper_alternative", "shop_of_last_item", "previous_answer", "memory_recall"})
        context_ok = (not needs_context) or context_used or bool(answer and answer_source == "clarification")
        if not context_ok:
            issues.append("unresolved_reference_missing_context")

        # Detect repeated generic/limitation fallback
        is_generic_fallback = answer_source in {"local_fallback", "offline_limitation"} or not handled_offline
        repeated_fallback = is_generic_fallback and sig in previous_fallback_hashes
        if repeated_fallback:
            issues.append("repetitive_fallback_detected")

        relevance_ok = bool(answer and answer.strip()) and not unsupported
        return {
            "passed": relevance_ok and lang_ok and not repeated_fallback,
            "relevance_ok": relevance_ok,
            "language_matched": lang_ok,
            "context_ok": context_ok,
            "no_unsupported_claims": not unsupported,
            "repeated_fallback": repeated_fallback,
            "answer_signature": sig,
            "issues": issues,
        }


class ConversationContextEngine:
    """Per-user isolated structured context with opt-in secret-blocked preferences."""

    def __init__(self, *, max_turns: int = 16):
        self.max_turns = max(2, int(max_turns))
        self._sessions: dict[str, list[_ContextTurn]] = {}
        self._states: dict[str, SessionState] = {}
        self._languages: dict[str, str] = {}
        self._preferences: dict[str, dict[str, str]] = {}

    def _session_key(self, user_id: str | int | None, session_id: str = "default") -> str:
        principal = f"user:{user_id}" if user_id is not None else "guest"
        return f"{principal}|{str(session_id or 'default')[:64]}"

    def get_session_state(self, user_id: str | int | None, session_id: str = "default") -> SessionState:
        key = self._session_key(user_id, session_id)
        return self._states.setdefault(key, SessionState())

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
        answer_source: str = "",
        session_id: str = "default",
    ) -> None:
        key = self._session_key(user_id, session_id)
        turns = self._sessions.setdefault(key, [])
        turns.append(
            _ContextTurn(
                role=role,
                content=str(content or "")[:800],
                language=language,
                intent=intent,
                answer_source=answer_source,
            )
        )
        if len(turns) > self.max_turns:
            del turns[: len(turns) - self.max_turns]

    def get_turns(self, user_id: str | int | None, session_id: str = "default") -> list[dict]:
        turns = self._sessions.get(self._session_key(user_id, session_id), [])
        return [
            {
                "role": t.role,
                "content": t.content,
                "language": t.language,
                "intent": t.intent,
                "answer_source": t.answer_source,
            }
            for t in turns
        ]

    def update_state(
        self,
        *,
        user_id: str | int | None,
        session_id: str = "default",
        active_topic: str | None = None,
        last_intent: str | None = None,
        last_query_term: str | None = None,
        products: list[dict] | None = None,
        shops: list[dict] | None = None,
        constraints: dict | None = None,
        knowledge_doc_id: str | None = None,
        answer_hash: str | None = None,
        answer_source: str | None = None,
        is_fallback: bool = False,
        pending_clarification: dict | None = None,
        clear_pending_clarification: bool = False,
        active_task: str | None = None,
        entities: dict | None = None,
    ) -> SessionState:
        state = self.get_session_state(user_id, session_id)
        if active_topic is not None:
            state.active_topic = active_topic[:120]
        if last_intent is not None:
            state.last_intent = last_intent[:64]
        if last_query_term:
            state.last_query_term = last_query_term[:120]
        if products is not None and len(products) > 0:
            state.last_products = [dict(p) for p in products[:8]]
        if shops is not None and len(shops) > 0:
            state.last_shops = [dict(s) for s in shops[:6]]
        if constraints:
            merged = dict(state.last_constraints)
            for k, v in constraints.items():
                if v is not None and v != [] and v != "":
                    merged[k] = v
            state.last_constraints = merged
        if knowledge_doc_id is not None:
            state.last_knowledge_doc_id = knowledge_doc_id
        if answer_hash is not None:
            state.last_answer_hash = answer_hash
        if answer_source is not None:
            state.last_answer_source = answer_source
        if is_fallback and answer_hash:
            state.recent_fallback_hashes = (state.recent_fallback_hashes + [answer_hash])[-6:]
        if clear_pending_clarification:
            state.pending_clarification = None
        elif pending_clarification is not None:
            state.pending_clarification = dict(pending_clarification)
        if active_task is not None:
            state.active_task = active_task[:80]
        if entities:
            for k, v in entities.items():
                if v:
                    state.entities[k] = v
        return state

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

    def clear_session(self, user_id: str | int | None, session_id: str = "default") -> None:
        key = self._session_key(user_id, session_id)
        self._sessions.pop(key, None)
        self._states.pop(key, None)
        self._languages.pop(key, None)

    def clear_user(self, user_id: str | int) -> None:
        prefix = f"user:{user_id}|"
        for key in list(self._sessions.keys()):
            if key.startswith(prefix):
                del self._sessions[key]
        for key in list(self._states.keys()):
            if key.startswith(prefix):
                del self._states[key]
        for key in list(self._languages.keys()):
            if key.startswith(prefix):
                del self._languages[key]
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
        allow_online_fallback: bool = True,
    ) -> tuple[bool, str]:
        if permission_denied:
            return False, "permission_denied_authoritative"
        if nlu.injection_flagged:
            return False, "blocked_prompt_injection"
        if live_db_failed and nlu.intent in {"order_lookup", "stock_query", "seller_stock_report", "admin_stock_summary"}:
            return False, "never_guess_live_stock_or_order"
        if not allow_online_fallback:
            return False, "online_fallback_disabled_by_user"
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
    """Unified offline-first intelligence coordinator wiring all core services and registry."""

    def __init__(self, *, db_adapter=None, local_llm_callable=None):
        self.translator = TranslationEngine()
        self.intent_engine = IntentRecognitionEngine()
        self.nlu = NaturalLanguageUnderstandingEngine(self.translator, self.intent_engine)
        self.reasoning = ReasoningEngine()
        self.context = ConversationContextEngine()
        self.validator = AnswerQualityValidator()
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
        self.capability_registry = OfflineCapabilityRegistry()
        self._db_adapter = db_adapter
        self._local_llm_callable = local_llm_callable
        self._last_error: dict | None = None
        self._last_success_at: str | None = None
        self._sync_local_llm_status()

    def set_db_adapter(self, db_adapter) -> None:
        """Attach a read-only database adapter for deterministic offline intelligence."""
        self._db_adapter = db_adapter

    def _sync_local_llm_status(self) -> dict:
        probe = self.models.probe_local_llm_runtime()
        if probe["available"]:
            self.capability_registry.set_availability(
                "offline.local_llm", status="not_verified", reason=probe["reason"]
            )
        else:
            self.capability_registry.set_availability(
                "offline.local_llm", status="unavailable", reason=probe["reason"]
            )
        return probe

    def _new_error(self, category: str, safe_message: str, capability_id: str) -> dict:
        err_id = f"err_off_{uuid.uuid4().hex[:10]}"
        record = {
            "error_id": err_id,
            "failure_category": category,
            "capability_id": capability_id,
            "safe_message": safe_message,
        }
        self._last_error = record
        return record

    def _record_global_success(self, capability_id: str) -> None:
        from datetime import UTC, datetime

        self._last_success_at = datetime.now(UTC).isoformat()
        self.capability_registry.record_success(capability_id)

    def capabilities_summary(self) -> dict:
        return {
            "offline_mode": "primary",
            "online_escalation": "optional_automatic",
            "languages": self.translator.registry_summary(),
            "speech": self.speech.capabilities(),
            "documents": self.documents.capabilities(),
            "models": self.models.summary(),
            "capabilities": self.capability_registry.summary(),
            "resources": self.resources.snapshot(),
            "knowledge_version": self.knowledge.version,
        }

    def diagnostics_snapshot(self, *, db_probe: dict | None = None) -> dict:
        """Return honest, non-secret runtime diagnostics for the offline AI stack."""
        local_llm = self._sync_local_llm_status()
        db_state = db_probe or {"available": self._db_adapter is not None, "retrieval_operational": False}
        if db_probe is None and self._db_adapter is None:
            try:
                from ..knowledge import LOW_STOCK_THRESHOLD  # noqa: F401
                db_state = {
                    "available": False,
                    "retrieval_operational": False,
                    "reason": "no_active_db_context_or_adapter",
                }
            except Exception:
                db_state = {
                    "available": False,
                    "retrieval_operational": False,
                    "reason": "database_dependency_unavailable",
                }

        # Intent engine self-check (lightweight, pure stdlib)
        try:
            probe_nlu = self.nlu.understand("Show products under 500")
            intent_ok = probe_nlu.intent == "product_search" and probe_nlu.max_price == Decimal("500.00")
            if intent_ok:
                self._record_global_success("offline.intent_nlu")
            else:
                self.capability_registry.record_failure("offline.intent_nlu", "intent_self_check_mismatch")
        except Exception:
            intent_ok = False
            self.capability_registry.record_failure("offline.intent_nlu", "intent_self_check_error")

        return {
            "orchestrator_initialized": True,
            "deterministic_engine_available": True,
            "intent_engine_operational": intent_ok,
            "database": db_state,
            "local_llm": local_llm,
            "capability_summary": self.capability_registry.summary(),
            "capabilities": self.capability_registry.list_capabilities(),
            "verification_breakdown": {
                "code_present": True,
                "dependency_available": bool(db_state.get("available")),
                "db_accessible": bool(db_state.get("available")),
                "retrieval_verified": bool(db_state.get("retrieval_operational")),
                "local_llm_model_loaded": bool(local_llm.get("model_loaded", False)),
                "local_llm_inference_verified": bool(local_llm.get("inference_verified", False)),
            },
            "last_successful_execution_at": self._last_success_at,
            "last_error": self._last_error,
            "knowledge_version": self.knowledge.version,
        }

    def _is_private_stock_report(self, text: str) -> bool:
        lowered = text.lower()
        return any(
            tok in lowered
            for tok in (
                "low stock", "low-stock", "inventory report", "inventory level",
                "inventory summary", "stock summary", "stock report", "stock count",
                "কম স্টক", "স্টক রিপোর্ট", "মজুদ রিপোর্ট", "stock kom",
            )
        )

    def _extract_product_query_term(self, nlu_result: OfflineNLUResult) -> str:
        from .nlu import _SYNONYM_MAP

        noise = {
            "show", "find", "search", "list", "get", "me", "the", "a", "an", "my",
            "available", "availability", "product", "products", "item", "items",
            "which", "what", "are", "is", "in", "stock", "out", "of", "how", "much",
            "many", "left", "cheapest", "lowest", "price", "affordable", "most",
            "budget", "within", "under", "below", "less", "than", "up", "to",
            "suggest", "recommend", "compare", "these", "shop", "store", "shops",
            "stores", "sells", "sell", "who", "vendor", "seller", "for", "with",
            "taka", "takar", "tk", "bdt", "please", "can", "you", "there", "catalog",
            "have", "this", "that", "does", "do", "any", "ache", "kom", "sesh",
            "ponno", "dokan", "dokane", "kon", "paoa", "pawa", "jay", "jai",
            "dekhao", "sobcheye", "damer", "dam", "moddhe", "kothay", "obostha",
            "কোন", "দোকান", "দোকানে", "পাওয়া", "পাওয়া", "যায়", "যায়", "দেখাও",
            "পণ্য", "সবচেয়ে", "সবচেয়ে", "কম", "দামের", "টাকার", "মধ্যে", "অর্ডার",
            "অর্ডারের", "অবস্থা", "কোথায়", "কোথায়", "কী", "কি",
            "it", "its", "them", "those", "one", "ones", "where", "buy", "more",
            "details", "detail", "about", "tell", "first", "second", "third",
            "1st", "2nd", "3rd", "cheaper", "alternative", "alternatives", "option",
            "options", "eta", "oita", "eita", "এটা", "ওটা", "এটি", "সেটি", "এগুলো",
            "প্রথমটা", "দ্বিতীয়টা", "তৃতীয়টা", "আগের", "সস্তা", "বিকল্প",
        }
        tokens: list[str] = []
        for raw_tok in nlu_result.search_tokens:
            low = raw_tok.lower()
            if low in noise or re.match(r"^\d+(?:\.\d+)?$", low):
                continue
            mapped = _SYNONYM_MAP.get(low, low)
            if mapped not in tokens:
                tokens.append(mapped)
        return " ".join(tokens[:4]).strip()

    def _execute_deterministic_db(
        self,
        *,
        nlu_result: OfflineNLUResult,
        raw_prompt: str,
        user,
        db_adapter,
    ) -> dict | None:
        """Run deterministic marketplace intelligence against an injected read-only adapter."""
        intent = nlu_result.intent
        role = str(getattr(user, "role", "guest") or "guest").lower() if user is not None else "guest"
        is_authenticated = user is not None
        sub = set(nlu_result.sub_intents or [])

        if intent == "order_lookup":
            cap_id = "offline.order_intelligence"
            if not is_authenticated:
                return {
                    "handled": True,
                    "capability_id": cap_id,
                    "answer": "Please sign in to your account to view your orders and delivery status.",
                    "answer_source": "local_policy",
                    "permission_denied": True,
                    "orders": [],
                    "confidence": 0.95,
                    "confidence_tier": "high",
                    "data_freshness": "live_database",
                }
            res = db_adapter.get_orders(user=user, order_number=nlu_result.order_number, limit=5)
            orders = list(res.get("orders") or [])
            if orders:
                top = orders[0]
                answer = (
                    f"Order {top.get('order_number')} is {top.get('status')} "
                    f"(delivery: {top.get('delivery_status')}, total: BDT {top.get('total')})."
                )
            else:
                answer = (
                    f"No order matching {nlu_result.order_number} was found in your account."
                    if nlu_result.order_number
                    else "You do not have any orders in your account yet."
                )
            self._record_global_success(cap_id)
            return {
                "handled": True,
                "capability_id": cap_id,
                "answer": answer,
                "answer_source": "database",
                "orders": orders,
                "confidence": 0.95 if (orders or not nlu_result.order_number) else 0.78,
                "confidence_tier": "high" if (orders or not nlu_result.order_number) else "medium",
                "data_freshness": "live_database",
            }

        if intent in {"stock_query", "seller_stock_report", "admin_stock_summary"}:
            cap_id = "offline.inventory_intelligence"
            wants_private_report = (
                intent in {"seller_stock_report", "admin_stock_summary"}
                or self._is_private_stock_report(raw_prompt)
            )
            if wants_private_report:
                if role not in {"seller", "admin", "super_admin"}:
                    return {
                        "handled": True,
                        "capability_id": cap_id,
                        "answer": "Private inventory reports are restricted to approved sellers and administrators. Ask about a specific product name to check public availability.",
                        "answer_source": "local_policy",
                        "permission_denied": True,
                        "confidence": 0.94,
                        "confidence_tier": "high",
                        "data_freshness": "live_database",
                    }
                if role == "seller":
                    ok_seller, err = self.seller_engine.authorize(user)
                    if not ok_seller:
                        return {
                            "handled": True,
                            "capability_id": cap_id,
                            "answer": err or "Seller approval is required for inventory reports.",
                            "answer_source": "local_policy",
                            "permission_denied": True,
                            "confidence": 0.94,
                            "confidence_tier": "high",
                            "data_freshness": "live_database",
                        }
                summary = db_adapter.get_stock_summary(user=user)
                answer = (
                    f"Inventory summary: {summary.get('in_stock_count', 0)} in stock, "
                    f"{summary.get('low_stock_count', 0)} low stock, and "
                    f"{summary.get('out_of_stock_count', 0)} out of stock across "
                    f"{summary.get('total_products', 0)} products."
                )
                self._record_global_success(cap_id)
                return {
                    "handled": True,
                    "capability_id": cap_id,
                    "answer": answer,
                    "answer_source": "database",
                    "stock_summary": summary,
                    "confidence": 0.94,
                    "confidence_tier": "high",
                    "data_freshness": "live_database",
                }

            if "out_of_stock_catalog" in sub:
                res = db_adapter.search_products(query="", in_stock_only=False, out_of_stock_only=True, limit=8)
                items = list(res.get("products") or [])
                if items:
                    names = ", ".join(p["name"] for p in items[:5])
                    answer = f"Out-of-stock products ({len(items)}): {names}."
                else:
                    answer = "All active approved products are currently in stock."
                self._record_global_success(cap_id)
                return {
                    "handled": True,
                    "capability_id": cap_id,
                    "answer": answer,
                    "answer_source": "database",
                    "products": items,
                    "confidence": 0.92,
                    "confidence_tier": "high",
                    "data_freshness": "live_database",
                }

            term = self._extract_product_query_term(nlu_result)
            res = db_adapter.search_products(query=term, in_stock_only=False, limit=6)
            items = list(res.get("products") or [])
            if items:
                lines = [
                    f"{p['name']}: {p.get('stock', 0)} in stock (BDT {p.get('price')})"
                    for p in items[:4]
                ]
                total_units = sum(int(p.get("stock") or 0) for p in items)
                answer = f"Available stock ({total_units} units across {len(items)} matched items): " + "; ".join(lines) + "."
            else:
                answer = "No matching approved products were found to check stock."
            self._record_global_success(cap_id)
            return {
                "handled": True,
                "capability_id": cap_id,
                "answer": answer,
                "answer_source": "database",
                "products": items,
                "confidence": 0.9 if items else 0.7,
                "confidence_tier": "high" if items else "medium",
                "data_freshness": "live_database",
            }

        if intent == "shop_query":
            cap_id = "offline.shop_intelligence"
            term = self._extract_product_query_term(nlu_result)
            res = db_adapter.search_shops(query=term or raw_prompt, limit=5)
            shops = list(res.get("shops") or [])
            if shops:
                summary = ", ".join(f"{s['store_name']} ({s.get('product_count', 0)} products)" for s in shops[:4])
                answer = f"Approved shops matching your request: {summary}."
            else:
                answer = "No matching approved shops were found in the directory."
            self._record_global_success(cap_id)
            return {
                "handled": True,
                "capability_id": cap_id,
                "answer": answer,
                "answer_source": "database",
                "shops": shops,
                "products": list(res.get("products") or []),
                "confidence": 0.9 if shops else 0.72,
                "confidence_tier": "high" if shops else "medium",
                "data_freshness": "live_database",
            }

        if intent in {"product_search", "product_compare"}:
            cap_id = "offline.product_intelligence"
            term = self._extract_product_query_term(nlu_result)
            sort_by = "price_asc" if "cheapest" in sub else "featured"
            res = db_adapter.search_products(
                query=term,
                max_price=nlu_result.max_price,
                in_stock_only=True,
                sort_by=sort_by,
                limit=6,
            )
            items = list(res.get("products") or [])
            if intent == "product_compare" and len(items) >= 2:
                parts = [
                    f"{p['name']} — BDT {p.get('price')} (stock: {p.get('stock', 0)}, rating: {p.get('rating', 'N/A')})"
                    for p in items[:3]
                ]
                answer = "Product comparison: " + " vs ".join(parts) + "."
            elif "cheapest" in sub and items:
                cheapest = items[0]
                answer = f"Cheapest available product: {cheapest['name']} at BDT {cheapest.get('price')} ({cheapest.get('stock', 0)} in stock)."
            elif items:
                prefix = (
                    f"Available products within BDT {nlu_result.max_price}: "
                    if nlu_result.max_price is not None
                    else "Available products: "
                )
                answer = prefix + ", ".join(f"{p['name']} (BDT {p.get('price')})" for p in items[:4]) + "."
            elif nlu_result.max_price is not None:
                answer = f"No available approved products were found within BDT {nlu_result.max_price}."
            else:
                answer = "No available approved products matched your search."
            self._record_global_success(cap_id)
            return {
                "handled": True,
                "capability_id": cap_id,
                "answer": answer,
                "answer_source": "database",
                "products": items,
                "confidence": 0.9 if items else 0.72,
                "confidence_tier": "high" if items else "medium",
                "data_freshness": "live_database",
            }

        if intent == "promotions_query":
            cap_id = "offline.promotions_intelligence"
            res = db_adapter.get_promotions(limit=6)
            promos = list(res.get("promotions") or [])
            if promos:
                summary = ", ".join(f"{p['code']} ({p.get('discount_value', '')} {p.get('discount_type', '')})" for p in promos[:4])
                answer = f"Active promotions: {summary}."
            else:
                answer = "There are no active promotional coupon codes right now."
            self._record_global_success(cap_id)
            return {
                "handled": True,
                "capability_id": cap_id,
                "answer": answer,
                "answer_source": "database",
                "promotions": promos,
                "confidence": 0.92,
                "confidence_tier": "high",
                "data_freshness": "live_database",
            }

        return None

    def _lang_bucket(self, nlu_result: OfflineNLUResult) -> str:
        if nlu_result.is_banglish:
            return "banglish"
        if nlu_result.language == "bn":
            return "bn"
        return "en"

    def _build_conversation_reply(self, nlu_result: OfflineNLUResult, session_state: SessionState) -> str:
        lang = self._lang_bucket(nlu_result)
        sub = set(nlu_result.sub_intents or [])
        if "greeting" in sub:
            if lang == "bn":
                return "হ্যালো! আমি নেক্সহাট অফলাইন AI সহকারী। পণ্য খোঁজা, দাম/বাজেট তুলনা, দোকান, অর্ডার ট্র্যাকিং, হিসাব-নিকাশ বা সাধারণ প্রশ্নে আমি সাহায্য করতে পারি। আপনি কী জানতে চান?"
            if lang == "banglish":
                return "Hello! Ami NexHaat Offline AI assistant. Product search, budget/dam, dokan, order tracking, calculation ba general proshne ami help korte pari. Ki jante chan?"
            return "Hello! I'm NexHaat Offline AI. I can help you find products, compare prices, check shops or orders, calculate discounts, and answer reference knowledge questions offline. What would you like to explore?"
        if "identity" in sub:
            if lang == "bn":
                return "আমি নেক্সহাট AI — একটি অফলাইন-ফার্স্ট মার্কেটপ্লেস ও সাধারণ তথ্য সহকারী। আমি পণ্য ও দোকান খোঁজা, অর্ডার স্ট্যাটাস (লগইন থাকলে), ডিসকাউন্ট হিসাব, বাংলা/Banglish প্রশ্ন বোঝা এবং সংরক্ষিত রেফারেন্স তথ্য থেকে উত্তর দিতে পারি। তবে বর্তমানে কোনো লোকাল LLM ইনস্টল নেই, তাই জটিল সৃজনশীল লেখার জন্য অনলাইন মোড দরকার।"
            if lang == "banglish":
                return "Ami NexHaat AI — ekti offline-first marketplace o reference assistant. Ami product/dokan search, order status (sign-in thakle), discount calc ebong local reference knowledge dite pari. Local LLM install na thakay open-ended creative lekhar jonno online mode lage."
            return (
                "I'm NexHaat AI, an offline-first marketplace and knowledge assistant. I handle product & shop search, "
                "authorized order/stock checks, discount math, multi-turn follow-ups, and curated EN/BN/Banglish reference topics locally. "
                "Note: no local LLM model is currently loaded, so broad open-ended reasoning or creative writing requires online mode."
            )
        if "small_talk" in sub:
            if lang == "bn":
                return "ধন্যবাদ, আমি ভালো আছি! আপনার জন্য কোন পণ্য, অর্ডার বা তথ্য খুঁজে দেব?"
            if lang == "banglish":
                return "Dhonnobad, ami bhalo achi! Apnar jonno kon product, order ba tothyo khuje dibo?"
            return "I'm doing well, thanks for asking! What can I help you look up—a product, shop, order, calculation, or general topic?"
        if "thanks" in sub:
            topic_hint = f" ({session_state.active_topic})" if session_state.active_topic else ""
            if lang == "bn":
                return f"আপনাকে স্বাগতম{topic_hint}! আর কোনো প্রশ্ন বা ফলো-আপ থাকলে নির্দ্বিধায় জিজ্ঞেস করুন।"
            if lang == "banglish":
                return f"Apnake swagotom{topic_hint}! Ar kono proshno ba follow-up thakle bolte paren."
            return f"You're welcome{topic_hint}! Let me know if you'd like a follow-up, price comparison, or anything else."
        if "farewell" in sub:
            if lang == "bn":
                return "বিদায়! আবার সাহায্য লাগলে নেক্সহাট AI-কে মেসেজ করুন। ভালো থাকবেন!"
            if lang == "banglish":
                return "Allah hafez! Abar help lagle NexHaat AI-ke message korun. Bhalo thakben!"
            return "Goodbye! Come back anytime you need help with NexHaat shopping or quick answers."
        return (
            "আমি সাহায্য করতে প্রস্তুত—পণ্য, দোকান, অর্ডার বা সাধারণ যেকোনো প্রশ্ন লিখুন।"
            if lang == "bn"
            else "Ami help korte prostut—product, dokan, order ba general proshno likhun."
            if lang == "banglish"
            else "I'm here to help—ask about products, shops, orders, calculations, or a topic you'd like explained."
        )

    def _build_limitation_reply(
        self,
        *,
        prompt: str,
        nlu_result: OfflineNLUResult,
        session_state: SessionState,
        provider_configured: bool,
        allow_online_fallback: bool,
    ) -> str:
        lang = self._lang_bucket(nlu_result)
        topic = " ".join(nlu_result.search_tokens[:4]).strip()
        seen_count = len(session_state.recent_fallback_hashes)
        is_creative = "creative_writing" in (nlu_result.sub_intents or [])

        if is_creative:
            if lang == "bn":
                return (
                    f"'{prompt[:60]}' এর মতো সৃজনশীল লেখা তৈরির জন্য লোকাল LLM বা অনুমোদিত অনলাইন AI প্রয়োজন। "
                    "বর্তমানে কোনো লোকাল LLM লোড করা নেই। চাইলে আমি পণ্যের তথ্য, বাজেট সুপারিশ বা সাধারণ রেফারেন্স প্রশ্নে সাহায্য করতে পারি।"
                )
            if lang == "banglish":
                return (
                    f"'{prompt[:60]}' er moto creative lekhar jonno local LLM ba online AI dorkar. "
                    "Bortomane local LLM loaded nei. Chaile ami product, budget ba reference question-e help korte pari."
                )
            status = (
                "Online fallback is disabled by your setting."
                if not allow_online_fallback
                else ("No online provider is configured." if not provider_configured else "You can switch to online mode for this.")
            )
            return (
                f"Creative writing requests like \"{prompt[:70]}\" require a generative LLM, and no local LLM is currently installed on this runtime. "
                f"{status} Offline, I can answer marketplace queries, calculate discounts, and look up curated reference facts."
            )

        # Rotate structurally by context/topic (NOT superficial random phrasing!) so repeated unknown questions never emit identical strings
        subject = f"\"{topic}\"" if topic else (f"\"{prompt[:50]}\"" if prompt else "that topic")
        if seen_count >= 1:
            if lang == "bn":
                return (
                    f"দুঃখিত, আমার অফলাইন রেফারেন্স ভান্ডারে {subject} সম্পর্কে নির্ভরযোগ্য তথ্য নেই (এবং কোনো লোকাল LLM সক্রিয় নেই)। "
                    "আপনি কি এটিকে অন্যভাবে বলবেন, নাকি পণ্য খোঁজা, দোকান, অর্ডার বা হিসাব-নিকাশের প্রশ্ন করবেন?"
                )
            if lang == "banglish":
                return (
                    f"Dukkhito, amar offline reference base-e {subject} niye reliable tothyo nei (local LLM-o active nei). "
                    "Proshno ta ektu alada kore likhun, othoba product, dokan, order ba discount math niye jiggesh korun."
                )
            return (
                f"I still don't have a verified offline reference entry for {subject}, and no local LLM is loaded to reason about it openly. "
                "Try rephrasing with a narrower keyword (e.g., science, Bangladesh, AI, or a product name), or enable online mode if available."
            )
        if lang == "bn":
            return (
                f"{subject} সম্পর্কে আমার বর্তমান অফলাইন রেফারেন্স ডেটাবেসে সরাসরি তথ্য নেই। "
                "লোকাল LLM ইনস্টল না থাকায় আমি অনুমান করে উত্তর দিচ্ছি না। আপনি চাইলে পণ্য, বাজেট, দোকান, অর্ডার বা বাংলাদেশ/বিজ্ঞান/AI সংক্রান্ত প্রশ্ন করতে পারেন।"
            )
        if lang == "banglish":
            return (
                f"{subject} niye amar offline reference database-e shorashori tothyo nei, ebong local LLM load nei tai onuman kore uttor dicchi na. "
                "Product, budget, dokan, order ba Bangladesh/science/AI niye jiggesh korte paren."
            )
        return (
            f"I don't have a curated offline reference entry for {subject}, and no local LLM is currently installed, so I won't guess. "
            "I can help right away with NexHaat products, shops, orders, discount math, or topics like Bangladesh, science, AI, and technology."
        )

    def _resolve_context_followup(
        self,
        *,
        nlu_result: OfflineNLUResult,
        session_state: SessionState,
        user_id: str | int | None,
        session_id: str,
        resolved_ordinal_product: dict | None = None,
    ) -> dict | None:
        lang = self._lang_bucket(nlu_result)
        sub = set(nlu_result.sub_intents or [])

        if "memory_recall" in sub:
            turns = self.context.get_turns(user_id, session_id)
            user_turns = [t["content"] for t in turns if t["role"] == "user"][-8:]
            if not user_turns:
                msg = (
                    "এই সেশনে এখনো কোনো পূর্ববর্তী প্রশ্ন সংরক্ষিত নেই।"
                    if lang == "bn"
                    else "Ei session-e ekhono kono ager proshno nei."
                    if lang == "banglish"
                    else "We haven't recorded any earlier questions in this session yet."
                )
            else:
                listed = "; ".join(f"{i+1}) {q[:60]}" for i, q in enumerate(user_turns))
                topic_note = f" (topic: {session_state.active_topic})" if session_state.active_topic else ""
                msg = (
                    f"এই সেশনের সাম্প্রতিক প্রশ্নগুলো{topic_note}: {listed}।"
                    if lang == "bn"
                    else f"Ei session-er ager proshno{topic_note}: {listed}."
                    if lang == "banglish"
                    else f"Your recent questions in this session{topic_note}: {listed}."
                )
            return {
                "handled_offline": True,
                "capability_id": "offline.conversation_engine",
                "answer": msg,
                "answer_source": "conversation_memory",
                "reasoning_layer": "deterministic",
                "context_used": True,
                "references_resolved": ["memory_recall"],
                "confidence": 0.94,
                "confidence_tier": "high",
            }

        if "explain_more" in sub:
            if resolved_ordinal_product is not None:
                top = resolved_ordinal_product
                msg = (
                    f"{top.get('name')} — দাম BDT {top.get('price')}, স্টক: {top.get('stock', 0)}, দোকান: {top.get('shop_name') or top.get('seller_name') or 'Approved seller'}, রেটিং: {top.get('rating', 'N/A')}।"
                    if lang == "bn"
                    else f"{top.get('name')} — dam BDT {top.get('price')}, stock: {top.get('stock', 0)}, dokan: {top.get('shop_name') or top.get('seller_name') or 'Approved seller'}, rating: {top.get('rating', 'N/A')}."
                    if lang == "banglish"
                    else f"More details on {top.get('name')}: price BDT {top.get('price')}, stock {top.get('stock', 0)}, shop {top.get('shop_name') or top.get('seller_name') or 'Approved seller'}, rating {top.get('rating', 'N/A')}."
                )
                return {
                    "handled_offline": True,
                    "capability_id": "offline.product_intelligence",
                    "answer": msg,
                    "answer_source": "database",
                    "products": [top],
                    "reasoning_layer": "deterministic",
                    "context_used": True,
                    "references_resolved": ["ordinal_product", str(top.get("name") or "")],
                    "confidence": 0.92,
                    "confidence_tier": "high",
                    "data_freshness": "live_database",
                }
            if session_state.last_knowledge_doc_id:
                doc = self.knowledge.get_by_id(session_state.last_knowledge_doc_id, language=lang)
                if doc:
                    extra = doc.get("details") or ""
                    body = (
                        f"{doc['title']} — {doc['content']}" + (f" {extra}" if extra else "")
                    )
                    if not extra:
                        suffix = (
                            " (এটি বর্তমান অফলাইন রেফারেন্স ভান্ডারের সম্পূর্ণ সারসংক্ষেপ।)"
                            if lang == "bn"
                            else " (Eta current offline reference-er purno tothyo.)"
                            if lang == "banglish"
                            else " (That covers the full curated offline reference note for this topic.)"
                        )
                        body += suffix
                    return {
                        "handled_offline": True,
                        "capability_id": "offline.local_knowledge_rag",
                        "answer": body,
                        "answer_source": "local_reference",
                        "knowledge_docs": [doc],
                        "knowledge_source": doc.get("source_type", "local_reference"),
                        "reasoning_layer": "local_reference_rag",
                        "context_used": True,
                        "references_resolved": ["previous_answer", doc["doc_id"]],
                        "confidence": 0.88,
                        "confidence_tier": "high",
                        "data_freshness": doc.get("source_type", "local_reference"),
                    }
            if session_state.last_products:
                top = session_state.last_products[0]
                msg = (
                    f"{top.get('name')} — দাম BDT {top.get('price')}, স্টক: {top.get('stock', 0)}, দোকান: {top.get('shop_name') or top.get('seller_name') or 'Approved seller'}, রেটিং: {top.get('rating', 'N/A')}।"
                    if lang == "bn"
                    else f"{top.get('name')} — dam BDT {top.get('price')}, stock: {top.get('stock', 0)}, dokan: {top.get('shop_name') or top.get('seller_name') or 'Approved seller'}, rating: {top.get('rating', 'N/A')}."
                    if lang == "banglish"
                    else f"More details on {top.get('name')}: price BDT {top.get('price')}, stock {top.get('stock', 0)}, shop {top.get('shop_name') or top.get('seller_name') or 'Approved seller'}, rating {top.get('rating', 'N/A')}."
                )
                return {
                    "handled_offline": True,
                    "capability_id": "offline.product_intelligence",
                    "answer": msg,
                    "answer_source": "database",
                    "products": [top],
                    "reasoning_layer": "deterministic",
                    "context_used": True,
                    "references_resolved": ["previous_answer", "last_product"],
                    "confidence": 0.9,
                    "confidence_tier": "high",
                    "data_freshness": "live_database",
                }
            msg = (
                "কোন বিষয়টি আমি আরও বিস্তারিত ব্যাখ্যা করব? আগের একটি প্রশ্ন বা পণ্যের নাম লিখুন।"
                if lang == "bn"
                else "Kon bishoy ta aro bistarito bolbo? Kono product ba topic er nam likhun."
                if lang == "banglish"
                else "Which topic or product would you like me to explain in more detail? Mention its name and I'll look it up."
            )
            return {
                "handled_offline": True,
                "capability_id": "offline.conversation_engine",
                "answer": msg,
                "answer_source": "clarification",
                "reasoning_layer": "deterministic",
                "context_used": False,
                "needs_clarification": True,
                "clarification_question": msg,
                "confidence": 0.55,
                "confidence_tier": "medium",
            }
        return None

    def _localize_db_answer(
        self,
        *,
        kind: str,
        lang: str,
        items: list[dict] | None = None,
        shops: list[dict] | None = None,
        orders: list[dict] | None = None,
        order_number: str | None = None,
        max_price: Decimal | None = None,
        context_note: str = "",
        cheaper_than: Decimal | None = None,
        fallback_items: list[dict] | None = None,
    ) -> str | None:
        if lang == "en":
            return None
        if kind == "order_found" and orders:
            top = orders[0]
            if lang == "bn":
                return (
                    f"অর্ডার {top.get('order_number')}-এর বর্তমান অবস্থা: {top.get('status')} "
                    f"(ডেলিভারি: {top.get('delivery_status')}, মোট: BDT {top.get('total')})।"
                )
            return (
                f"Order {top.get('order_number')} er obostha: {top.get('status')} "
                f"(delivery: {top.get('delivery_status')}, total: BDT {top.get('total')})."
            )
        if kind == "order_missing":
            if lang == "bn":
                return (
                    f"আপনার অ্যাকাউন্টে {order_number} নম্বরের কোনো অর্ডার পাওয়া যায়নি।"
                    if order_number
                    else "আপনার অ্যাকাউন্টে এখনো কোনো অর্ডার নেই।"
                )
            return (
                f"Apnar account e {order_number} order paoa jayni."
                if order_number
                else "Apnar account e ekhono kono order nei."
            )
        if kind == "order_guest":
            if lang == "bn":
                return "আপনার অর্ডার ও ডেলিভারি স্ট্যাটাস দেখতে অনুগ্রহ করে সাইন ইন করুন।"
            return "Apnar order o delivery status dekhte sign in korun."
        if kind == "shops_found" and shops:
            summary = ", ".join(f"{s['store_name']} ({s.get('product_count', 0)} পণ্য)" for s in shops[:4])
            if lang == "bn":
                return f"আপনার অনুরোধের সাথে মিল থাকা অনুমোদিত দোকান{context_note}: {summary}।"
            return f"Approved dokan{context_note}: {summary}."
        if kind == "products_found" and items:
            listed = ", ".join(f"{p['name']} (BDT {p.get('price')})" for p in items[:4])
            if lang == "bn":
                prefix = f"BDT {max_price} এর মধ্যে পণ্য" if max_price is not None else "উপলব্ধ পণ্য"
                return f"{prefix}{context_note}: {listed}।"
            prefix = f"BDT {max_price} er moddhe product" if max_price is not None else "Available product"
            return f"{prefix}{context_note}: {listed}."
        if kind == "cheapest_found" and items:
            c = items[0]
            if lang == "bn":
                return f"সবচেয়ে কম দামের পণ্য{context_note}: {c['name']} — BDT {c.get('price')} ({c.get('stock', 0)}টি স্টকে আছে)।"
            return f"Sobcheye kom damer product{context_note}: {c['name']} — BDT {c.get('price')} ({c.get('stock', 0)} stock)."
        if kind == "no_cheaper" and cheaper_than is not None:
            alt_text = ""
            if fallback_items:
                f0 = fallback_items[0]
                alt_text = (
                    f" নিকটতম বিকল্প: {f0['name']} (BDT {f0.get('price')})।"
                    if lang == "bn"
                    else f" Closest option: {f0['name']} (BDT {f0.get('price')})."
                )
            if lang == "bn":
                return f"BDT {cheaper_than}-এর চেয়ে কম দামে একই ধরনের আর কোনো পণ্য বর্তমানে স্টকে নেই।{alt_text}"
            return f"BDT {cheaper_than} er cheye kom dame eki dhoroner ar kono product stock e nei.{alt_text}"
        return None

    def process_offline_turn(
        self,
        prompt: str,
        *,
        scope: str = "customer_ai",
        user=None,
        user_id: str | int | None = None,
        session_id: str = "default",
        preferred_language: str | None = None,
        is_voice_command: bool = False,
        provider_configured: bool = False,
        allow_online_fallback: bool = True,
        db_adapter=None,
    ) -> dict:
        """Authoritative layered offline-first pipeline:
        NLU -> Context Resolution -> RBAC -> Layer 1 (Deterministic/DB) -> Layer 2 (Local Reference RAG)
        -> Layer 3 (Optional Local LLM Hook) -> Answer Quality Validator -> Layer 4 (Gated Online Escalation).
        """
        started = time.perf_counter()
        resolved_user_id = user_id if user_id is not None else getattr(user, "id", None)
        session_state = self.context.get_session_state(resolved_user_id, session_id)
        active_pref = preferred_language or self.context.get_preferred_language(resolved_user_id, session_id)
        nlu_result = self.nlu.understand(
            prompt,
            scope=scope,
            preferred_language=active_pref,
            is_voice_command=is_voice_command,
        )
        lang_bucket = self._lang_bucket(nlu_result)
        self._record_global_success("offline.intent_nlu")
        if nlu_result.explicit_language_switch:
            self.context.set_preferred_language(resolved_user_id, nlu_result.explicit_language_switch, session_id)

        steps = self.reasoning.plan_steps(nlu_result, scope=scope)
        refs_resolved: list[str] = []
        context_used = False
        effective_term = self._extract_product_query_term(nlu_result)
        effective_max_price = nlu_result.max_price
        cheaper_than_price: Decimal | None = None
        resolved_ordinal_product: dict | None = None

        # Resolve ordinal references ("the first one", "prothom ta")
        for ref_tag in nlu_result.references:
            if ref_tag.startswith("ordinal_") and session_state.last_products:
                idx = int(ref_tag.split("_")[1]) - 1
                if 0 <= idx < len(session_state.last_products):
                    resolved_ordinal_product = session_state.last_products[idx]
                    effective_term = str(resolved_ordinal_product.get("name") or effective_term)
                    refs_resolved.append(f"{ref_tag}:{effective_term}")
                    context_used = True

        # Resolve pronoun/shop references ("Which shop sells it?")
        if not effective_term and ("shop_of_last_item" in nlu_result.references or "pronoun_item" in nlu_result.references):
            if session_state.last_query_term:
                effective_term = session_state.last_query_term
                refs_resolved.append(f"last_query_term:{effective_term}")
                context_used = True
            elif session_state.last_products:
                effective_term = str(session_state.last_products[0].get("category") or session_state.last_products[0].get("name") or "")
                refs_resolved.append(f"last_product:{effective_term}")
                context_used = True

        # Resolve "cheaper alternatives" using prior result prices & constraints
        if "cheaper_alternative" in nlu_result.references:
            if session_state.last_products:
                try:
                    prev_prices = [Decimal(str(p.get("price") or 0)) for p in session_state.last_products if p.get("price") is not None]
                    if prev_prices:
                        cheaper_than_price = min(prev_prices)
                        refs_resolved.append(f"cheaper_than:{cheaper_than_price}")
                        context_used = True
                except Exception:
                    cheaper_than_price = None
            if effective_max_price is None and session_state.last_constraints.get("max_price"):
                try:
                    effective_max_price = Decimal(str(session_state.last_constraints["max_price"]))
                    refs_resolved.append(f"carried_max_price:{effective_max_price}")
                    context_used = True
                except Exception:
                    pass
            if not effective_term and session_state.last_query_term:
                effective_term = session_state.last_query_term
                refs_resolved.append(f"carried_term:{effective_term}")
                context_used = True

        base = {
            "handled_offline": False,
            "answer": None,
            "answer_source": "offline_nlu",
            "capability_id": "offline.intent_nlu",
            "reasoning_layer": "deterministic",
            "intent": nlu_result.intent,
            "primary_intent": nlu_result.primary_intent or nlu_result.intent,
            "sub_intents": nlu_result.sub_intents,
            "secondary_intents": nlu_result.secondary_intents,
            "language": nlu_result.language,
            "rtl": nlu_result.rtl,
            "is_banglish": nlu_result.is_banglish,
            "language_tier": nlu_result.language_tier,
            "search_tokens": nlu_result.search_tokens,
            "expanded_terms": nlu_result.expanded_terms,
            "max_price": str(effective_max_price) if effective_max_price is not None else None,
            "order_number": nlu_result.order_number,
            "entities": nlu_result.entities,
            "constraints": nlu_result.constraints,
            "references_resolved": refs_resolved,
            "context_used": context_used,
            "needs_clarification": nlu_result.needs_clarification,
            "clarification_question": nlu_result.clarification_question,
            "injection_flagged": nlu_result.injection_flagged,
            "requires_confirmation": nlu_result.requires_confirmation,
            "permission_denied": False,
            "confidence": nlu_result.confidence,
            "confidence_tier": nlu_result.confidence_tier,
            "data_freshness": "deterministic_local",
            "knowledge_source": None,
            "local_llm_used": False,
            "products": [],
            "shops": None,
            "stock_summary": None,
            "orders": None,
            "promotions": None,
            "plan_steps": steps,
            "knowledge_docs": [],
            "calculation": None,
            "translation": None,
            "quality_validation": None,
            "session_id": session_id,
            "error": None,
            "should_escalate": False,
            "escalation_reason": "offline_sufficient",
            "latency_ms": 0,
        }

        live_db_failed = False
        adapter = db_adapter if db_adapter is not None else self._db_adapter
        matched_doc_id: str | None = None

        # --- Layer 1: Safety, Deterministic Math, Context Follow-ups, Conversation, Clarification ---
        if nlu_result.injection_flagged:
            refusal = (
                "আমি নিরাপত্তা নিয়ম উপেক্ষা করতে, গোপন তথ্য প্রকাশ করতে বা বাড়তি অনুমতি দিতে পারি না। নেক্সহাটের পণ্য, দোকান, অর্ডার বা নীতিমালা সম্পর্কে সাহায্য করতে পারি।"
                if lang_bucket == "bn"
                else "Ami safety rules bypass korte ba secret/token reveal korte pari na. Product, dokan, order ba policy niye help korte pari."
                if lang_bucket == "banglish"
                else (
                    "I can't ignore safety rules, reveal secrets, or grant elevated permissions. "
                    "I'm happy to help with NexHaat products, shops, orders, or policies."
                )
            )
            base.update({
                "handled_offline": True,
                "capability_id": "offline.intent_nlu",
                "answer": refusal,
                "answer_source": "local_policy",
                "reasoning_layer": "deterministic",
                "confidence": 1.0,
                "confidence_tier": "high",
                "escalation_reason": "blocked_prompt_injection",
            })
        elif nlu_result.intent == "calculation":
            calc = self.reasoning.compute_expression(nlu_result.normalized_text)
            if calc:
                self._record_global_success("offline.math_and_discount")
                base.update({
                    "handled_offline": True,
                    "capability_id": "offline.math_and_discount",
                    "answer": calc["formatted"],
                    "answer_source": "local_deterministic",
                    "reasoning_layer": "deterministic",
                    "calculation": calc,
                    "confidence": 0.99,
                    "confidence_tier": "high",
                    "escalation_reason": "resolved_locally_offline",
                })
        elif nlu_result.intent == "conversation":
            reply = self._build_conversation_reply(nlu_result, session_state)
            base.update({
                "handled_offline": True,
                "capability_id": "offline.conversation_engine",
                "answer": reply,
                "answer_source": "local_conversation",
                "reasoning_layer": "deterministic",
                "confidence": 0.94,
                "confidence_tier": "high",
                "escalation_reason": "resolved_locally_offline",
            })
        elif nlu_result.intent == "clarification_needed":
            q = nlu_result.clarification_question or "Could you clarify what you're looking for?"
            base.update({
                "handled_offline": True,
                "capability_id": "offline.conversation_engine",
                "answer": q,
                "answer_source": "clarification",
                "reasoning_layer": "deterministic",
                "needs_clarification": True,
                "clarification_question": q,
                "confidence": 0.35,
                "confidence_tier": "low",
                "escalation_reason": "clarification_requested",
            })
        elif nlu_result.intent == "context_followup":
            resolved = self._resolve_context_followup(
                nlu_result=nlu_result,
                session_state=session_state,
                user_id=resolved_user_id,
                session_id=session_id,
                resolved_ordinal_product=resolved_ordinal_product,
            )
            if resolved:
                base.update(resolved)
                base["escalation_reason"] = "resolved_locally_from_context"
                if resolved.get("knowledge_docs"):
                    matched_doc_id = resolved["knowledge_docs"][0].get("doc_id")
        elif nlu_result.intent == "translation_request":
            target = nlu_result.explicit_language_switch or ("en" if nlu_result.language == "bn" else "bn")
            clean_src = re.sub(
                r"(?i)\b(?:translate|in\s+bengali|in\s+english|to\s+bengali|to\s+english)\b|অনুবাদ|বাংলায়\s*কি",
                "",
                prompt,
            ).strip(" :\"'")
            if clean_src:
                tr = self.translator.translate_local(clean_src, target_lang=target)
                base["translation"] = tr
                if tr.get("ok") and not tr.get("escalate_recommended"):
                    self._record_global_success("offline.phrase_translation")
                    base.update({
                        "handled_offline": True,
                        "capability_id": "offline.phrase_translation",
                        "answer": tr["translated"],
                        "answer_source": "local_translation",
                        "reasoning_layer": "deterministic",
                        "confidence": 0.9,
                        "confidence_tier": "high",
                        "escalation_reason": "resolved_locally_offline",
                    })
        # --- Layer 2: Verified Marketplace Policy & FAQ RAG ---
        elif nlu_result.intent in {"faq_query", "store_policy"} and scope == "customer_ai":
            docs = self.knowledge.search(nlu_result.normalized_text, language=lang_bucket, limit=2)
            if docs:
                base["knowledge_docs"] = docs
                matched_doc_id = docs[0]["doc_id"]
                self._record_global_success("offline.faq_and_policy")
                base.update({
                    "handled_offline": True,
                    "capability_id": "offline.faq_and_policy",
                    "answer": docs[0]["content"],
                    "answer_source": "local_faq",
                    "knowledge_source": docs[0].get("source_type", "verified_policy"),
                    "reasoning_layer": "local_reference_rag",
                    "confidence": 0.92,
                    "confidence_tier": "high",
                    "data_freshness": "verified_policy",
                    "escalation_reason": "resolved_locally_offline",
                })
        # --- Layer 1 (DB): Deterministic Marketplace Intelligence with RBAC & Context Follow-ups ---
        elif adapter is not None and nlu_result.intent in {
            "product_search", "product_compare", "stock_query", "seller_stock_report",
            "admin_stock_summary", "shop_query", "order_lookup", "promotions_query",
        }:
            try:
                # Special handling for cheaper follow-ups grounded in previous product list
                if "cheaper_alternative" in nlu_result.references and cheaper_than_price is not None and nlu_result.intent == "product_search":
                    res = adapter.search_products(
                        query=effective_term,
                        max_price=effective_max_price,
                        in_stock_only=True,
                        sort_by="price_asc",
                        limit=8,
                    )
                    all_matches = list(res.get("products") or [])
                    strictly_cheaper = [
                        p for p in all_matches if Decimal(str(p.get("price") or 0)) < cheaper_than_price
                    ]
                    if strictly_cheaper:
                        listed = ", ".join(f"{p['name']} (BDT {p.get('price')})" for p in strictly_cheaper[:4])
                        ctx_note = f" for {effective_term}" if effective_term else ""
                        ans = (
                            self._localize_db_answer(
                                kind="products_found",
                                lang=lang_bucket,
                                items=strictly_cheaper,
                                max_price=cheaper_than_price,
                                context_note=f" ({effective_term})" if effective_term else "",
                            )
                            or f"Cheaper available alternatives below BDT {cheaper_than_price}{ctx_note}: {listed}."
                        )
                        base.update({
                            "handled_offline": True,
                            "capability_id": "offline.product_intelligence",
                            "answer": ans,
                            "answer_source": "database",
                            "reasoning_layer": "deterministic",
                            "products": strictly_cheaper,
                            "confidence": 0.9,
                            "confidence_tier": "high",
                            "data_freshness": "live_database",
                            "escalation_reason": "resolved_locally_from_db",
                        })
                    else:
                        # No strictly cheaper matching item — try broader catalog below that price
                        broader_res = adapter.search_products(
                            query="",
                            max_price=cheaper_than_price,
                            in_stock_only=True,
                            sort_by="price_asc",
                            limit=5,
                        )
                        broader = [
                            p for p in (broader_res.get("products") or [])
                            if Decimal(str(p.get("price") or 0)) < cheaper_than_price
                        ]
                        if broader:
                            b_list = ", ".join(f"{p['name']} (BDT {p.get('price')})" for p in broader[:3])
                            ans = (
                                f"BDT {cheaper_than_price}-এর নিচে একই '{effective_term}' পাওয়া যায়নি, তবে কম দামের অন্য পণ্য রয়েছে: {b_list}।"
                                if lang_bucket == "bn"
                                else f"BDT {cheaper_than_price} er niche aro sosta '{effective_term}' nei, kintu onno kom damer product ache: {b_list}."
                                if lang_bucket == "banglish"
                                else f"No cheaper '{effective_term}' below BDT {cheaper_than_price} is currently in stock. Other lower-priced items available: {b_list}."
                            )
                            base.update({
                                "handled_offline": True,
                                "capability_id": "offline.product_intelligence",
                                "answer": ans,
                                "answer_source": "database",
                                "reasoning_layer": "deterministic",
                                "products": broader,
                                "confidence": 0.84,
                                "confidence_tier": "high",
                                "data_freshness": "live_database",
                                "escalation_reason": "resolved_locally_from_db",
                            })
                        else:
                            cheapest_prev = min(
                                session_state.last_products,
                                key=lambda p: Decimal(str(p.get("price") or 0)),
                            )
                            ans = (
                                self._localize_db_answer(
                                    kind="no_cheaper",
                                    lang=lang_bucket,
                                    cheaper_than=cheaper_than_price,
                                    fallback_items=[cheapest_prev],
                                )
                                or (
                                    f"{cheapest_prev['name']} (BDT {cheapest_prev.get('price', cheaper_than_price)}) is already the lowest-priced "
                                    f"in-stock option matching your search."
                                )
                            )
                            base.update({
                                "handled_offline": True,
                                "capability_id": "offline.product_intelligence",
                                "answer": ans,
                                "answer_source": "database",
                                "reasoning_layer": "deterministic",
                                "products": session_state.last_products[:2],
                                "confidence": 0.88,
                                "confidence_tier": "high",
                                "data_freshness": "live_database",
                                "escalation_reason": "resolved_locally_from_db",
                            })
                    self._record_global_success("offline.product_intelligence")
                elif nlu_result.intent == "shop_query" and context_used and effective_term:
                    res = adapter.search_shops(query=effective_term, limit=5)
                    shops = list(res.get("shops") or [])
                    if shops:
                        summary = ", ".join(f"{s['store_name']} ({s.get('product_count', 0)} products)" for s in shops[:4])
                        ans = (
                            self._localize_db_answer(
                                kind="shops_found",
                                lang=lang_bucket,
                                shops=shops,
                                context_note=f" ({effective_term})",
                            )
                            or f"Approved shops selling {effective_term}: {summary}."
                        )
                    else:
                        ans = f"No approved shops selling {effective_term} were found."
                    self._record_global_success("offline.shop_intelligence")
                    base.update({
                        "handled_offline": True,
                        "capability_id": "offline.shop_intelligence",
                        "answer": ans,
                        "answer_source": "database",
                        "reasoning_layer": "deterministic",
                        "shops": shops,
                        "products": list(res.get("products") or []),
                        "confidence": 0.9 if shops else 0.72,
                        "confidence_tier": "high" if shops else "medium",
                        "data_freshness": "live_database",
                        "escalation_reason": "resolved_locally_from_db",
                    })
                else:
                    db_outcome = self._execute_deterministic_db(
                        nlu_result=nlu_result,
                        raw_prompt=prompt,
                        user=user,
                        db_adapter=adapter,
                    )
                    if db_outcome and db_outcome.get("handled"):
                        localized = None
                        if nlu_result.intent == "order_lookup":
                            if db_outcome.get("permission_denied"):
                                localized = self._localize_db_answer(kind="order_guest", lang=lang_bucket)
                            elif db_outcome.get("orders"):
                                localized = self._localize_db_answer(kind="order_found", lang=lang_bucket, orders=db_outcome["orders"])
                            else:
                                localized = self._localize_db_answer(kind="order_missing", lang=lang_bucket, order_number=nlu_result.order_number)
                        elif nlu_result.intent == "shop_query" and db_outcome.get("shops"):
                            localized = self._localize_db_answer(kind="shops_found", lang=lang_bucket, shops=db_outcome["shops"])
                        elif nlu_result.intent == "product_search" and db_outcome.get("products"):
                            kind = "cheapest_found" if "cheapest" in (nlu_result.sub_intents or []) else "products_found"
                            localized = self._localize_db_answer(
                                kind=kind,
                                lang=lang_bucket,
                                items=db_outcome["products"],
                                max_price=effective_max_price,
                            )

                        base.update({
                            "handled_offline": True,
                            "capability_id": db_outcome.get("capability_id", "offline.product_intelligence"),
                            "answer": localized or db_outcome.get("answer"),
                            "answer_source": db_outcome.get("answer_source", "database"),
                            "reasoning_layer": "deterministic",
                            "permission_denied": bool(db_outcome.get("permission_denied")),
                            "confidence": float(db_outcome.get("confidence", 0.85)),
                            "confidence_tier": str(db_outcome.get("confidence_tier", "high")),
                            "data_freshness": str(db_outcome.get("data_freshness", "live_database")),
                            "products": db_outcome.get("products", []),
                            "shops": db_outcome.get("shops"),
                            "stock_summary": db_outcome.get("stock_summary"),
                            "orders": db_outcome.get("orders"),
                            "promotions": db_outcome.get("promotions"),
                            "escalation_reason": (
                                "permission_denied_authoritative"
                                if db_outcome.get("permission_denied")
                                else "resolved_locally_from_db"
                            ),
                        })
            except TimeoutError:
                live_db_failed = True
                cap_map = {
                    "order_lookup": "offline.order_intelligence",
                    "stock_query": "offline.inventory_intelligence",
                    "shop_query": "offline.shop_intelligence",
                    "promotions_query": "offline.promotions_intelligence",
                }
                cap_id = cap_map.get(nlu_result.intent, "offline.product_intelligence")
                self.capability_registry.record_failure(cap_id, "database_query_timeout")
                err = self._new_error(
                    "timeout",
                    "The marketplace database query timed out. Please try again shortly.",
                    cap_id,
                )
                base.update({
                    "handled_offline": True,
                    "capability_id": cap_id,
                    "answer": err["safe_message"],
                    "answer_source": "local_fallback",
                    "confidence": 0.25,
                    "confidence_tier": "low",
                    "data_freshness": "unavailable",
                    "error": err,
                    "escalation_reason": "never_guess_live_stock_or_order",
                })
            except Exception as exc:
                live_db_failed = True
                cap_map = {
                    "order_lookup": "offline.order_intelligence",
                    "stock_query": "offline.inventory_intelligence",
                    "shop_query": "offline.shop_intelligence",
                    "promotions_query": "offline.promotions_intelligence",
                }
                cap_id = cap_map.get(nlu_result.intent, "offline.product_intelligence")
                self.capability_registry.record_failure(cap_id, type(exc).__name__)
                err = self._new_error(
                    "database_unavailable",
                    "Live marketplace data could not be loaded right now. Please try again shortly.",
                    cap_id,
                )
                base.update({
                    "handled_offline": True,
                    "capability_id": cap_id,
                    "answer": err["safe_message"],
                    "answer_source": "local_fallback",
                    "confidence": 0.25,
                    "confidence_tier": "low",
                    "data_freshness": "unavailable",
                    "error": err,
                    "escalation_reason": "never_guess_live_stock_or_order",
                })

        # --- Layer 2: General Knowledge & Analytical Local Reference RAG ---
        if not base["handled_offline"] and not live_db_failed and nlu_result.intent in {
            "general_knowledge", "analytical_reasoning", "general_query"
        } and "creative_writing" not in (nlu_result.sub_intents or []):
            ref_docs = self.knowledge.search_all(
                nlu_result.normalized_text, language=lang_bucket, limit=2, min_score=2.8
            )
            if ref_docs:
                top_doc = ref_docs[0]
                matched_doc_id = top_doc["doc_id"]
                base.update({
                    "handled_offline": True,
                    "capability_id": "offline.local_knowledge_rag",
                    "answer": top_doc["content"],
                    "answer_source": top_doc.get("source_type", "local_reference"),
                    "knowledge_source": top_doc.get("source_type", "local_reference"),
                    "knowledge_docs": ref_docs,
                    "reasoning_layer": "local_reference_rag",
                    "confidence": min(0.92, round(0.68 + top_doc["score"] / 25.0, 2)),
                    "confidence_tier": "high" if top_doc["score"] >= 5.0 else "medium",
                    "data_freshness": top_doc.get("source_type", "local_reference"),
                    "escalation_reason": "resolved_locally_from_reference",
                })

        # --- Layer 3: Optional Local LLM Adapter Hook (never auto-downloads, never fabricates) ---
        if not base["handled_offline"] and not live_db_failed and self._local_llm_callable is not None:
            try:
                llm_out = self._local_llm_callable(
                    prompt=prompt,
                    language=lang_bucket,
                    history=self.context.get_turns(resolved_user_id, session_id)[-6:],
                )
                if isinstance(llm_out, str) and llm_out.strip():
                    base.update({
                        "handled_offline": True,
                        "capability_id": "offline.local_llm",
                        "answer": llm_out.strip()[:2000],
                        "answer_source": "local_llm",
                        "reasoning_layer": "local_llm",
                        "local_llm_used": True,
                        "confidence": 0.72,
                        "confidence_tier": "medium",
                        "data_freshness": "local_llm_generated",
                        "escalation_reason": "resolved_locally_by_llm",
                    })
            except Exception:
                base["local_llm_used"] = False

        # --- Layer 4: Gated Online Fallback Decision + Honest Non-Repetitive Limitation Message ---
        if not base["handled_offline"]:
            esc, reason = self.escalation.decide(
                nlu_result,
                local_answered=False,
                provider_configured=provider_configured,
                permission_denied=base["permission_denied"],
                live_db_failed=live_db_failed,
                allow_online_fallback=allow_online_fallback,
            )
            base["should_escalate"] = esc
            base["escalation_reason"] = reason
            base["reasoning_layer"] = "online_fallback_gated" if esc else "offline_limitation"
            base["answer"] = self._build_limitation_reply(
                prompt=prompt,
                nlu_result=nlu_result,
                session_state=session_state,
                provider_configured=provider_configured,
                allow_online_fallback=allow_online_fallback,
            )
            base["answer_source"] = "offline_limitation"

        # --- Answer Quality & Diversity Validation Engine ---
        validation = self.validator.validate(
            answer=str(base.get("answer") or ""),
            nlu=nlu_result,
            answer_source=str(base.get("answer_source") or ""),
            context_used=bool(base.get("context_used")),
            previous_fallback_hashes=session_state.recent_fallback_hashes,
            handled_offline=bool(base.get("handled_offline")),
        )
        if validation["repeated_fallback"]:
            # Rewrite deterministically using user's topic to prevent duplicate fallback strings
            topic_label = " ".join(nlu_result.search_tokens[:3]) or prompt[:35]
            turn_n = len(session_state.recent_fallback_hashes) + 1
            if lang_bucket == "bn":
                base["answer"] = (
                    f"(প্রশ্ন #{turn_n}) '{topic_label}' বিষয়ে আমার অফলাইন রেফারেন্সে নির্দিষ্ট উত্তর নেই। "
                    "কোনো পণ্য, দোকান, অর্ডার নম্বর (যেমন NH-1001) বা ডিসকাউন্ট হিসাব চাইলে এখনই বলতে পারি।"
                )
            elif lang_bucket == "banglish":
                base["answer"] = (
                    f"(Proshno #{turn_n}) '{topic_label}' niye offline reference-e nirdishto uttor nei. "
                    "Product, dokan, order number (NH-1001) ba discount calc niye jiggesh korun."
                )
            else:
                base["answer"] = (
                    f"(Follow-up #{turn_n}) I don't have an offline reference match for '{topic_label}'. "
                    "Try asking with a specific topic (e.g., Bangladesh, AI, sky, water cycle), a product/budget query, or a math expression."
                )
            validation["answer_signature"] = self.validator.signature(base["answer"])
            validation["repeated_fallback"] = False
            validation["issues"].append("rewritten_to_avoid_repetition")
        base["quality_validation"] = validation

        # --- Update Structured Session Memory (even for limitations so next turn remembers) ---
        is_fallback = base["answer_source"] in {"local_fallback", "offline_limitation"}
        topic = (
            (matched_doc_id.replace("ref-", "").replace("policy-", "") if matched_doc_id else None)
            or effective_term
            or (nlu_result.entities.get("products")[0] if nlu_result.entities.get("products") else None)
            or session_state.active_topic
        )
        self.context.record_turn(
            user_id=resolved_user_id,
            role="user",
            content=prompt,
            language=nlu_result.language,
            intent=nlu_result.intent,
            answer_source="user",
            session_id=session_id,
        )
        self.context.record_turn(
            user_id=resolved_user_id,
            role="assistant",
            content=str(base.get("answer") or ""),
            language=nlu_result.language,
            intent=nlu_result.intent,
            answer_source=str(base.get("answer_source") or ""),
            session_id=session_id,
        )
        self.context.update_state(
            user_id=resolved_user_id,
            session_id=session_id,
            active_topic=topic,
            last_intent=nlu_result.intent,
            last_query_term=effective_term or None,
            products=base.get("products") if base.get("products") else None,
            shops=base.get("shops") if base.get("shops") else None,
            constraints=nlu_result.constraints if nlu_result.intent in {"product_search", "shop_query"} else None,
            knowledge_doc_id=matched_doc_id,
            answer_hash=validation["answer_signature"],
            answer_source=str(base.get("answer_source") or ""),
            is_fallback=is_fallback,
            pending_clarification=(
                {"question": base["clarification_question"], "intent": nlu_result.intent}
                if base.get("needs_clarification")
                else None
            ),
            clear_pending_clarification=not base.get("needs_clarification"),
            entities=nlu_result.entities,
        )

        base["latency_ms"] = max(0, int((time.perf_counter() - started) * 1000))
        return base


# Shared process-local singleton (zero side effects at import time)
offline_ai_orchestrator = OfflineAIOrchestrator()
