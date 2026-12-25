"""OfflineAIOrchestrator and domain intelligence engines for NexHaat.

Pure stdlib at import time so every engine can be unit-tested independently
without Flask, SQLAlchemy, a GPU, or paid cloud AI APIs. Live database queries
delegate lazily to `app.ai.knowledge` only when explicitly invoked in a Flask
app context.
"""

from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass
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

    def __init__(self, *, db_adapter=None):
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
        self.capability_registry = OfflineCapabilityRegistry()
        self._db_adapter = db_adapter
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
        """Authoritative offline-first pipeline: NLU -> RBAC -> Capability -> Deterministic DB/Local -> Escalation."""
        started = time.perf_counter()
        resolved_user_id = user_id if user_id is not None else getattr(user, "id", None)
        active_pref = preferred_language or self.context.get_preferred_language(resolved_user_id, session_id)
        nlu_result = self.nlu.understand(
            prompt,
            scope=scope,
            preferred_language=active_pref,
            is_voice_command=is_voice_command,
        )
        self._record_global_success("offline.intent_nlu")
        if nlu_result.explicit_language_switch:
            self.context.set_preferred_language(resolved_user_id, nlu_result.explicit_language_switch, session_id)

        steps = self.reasoning.plan_steps(nlu_result, scope=scope)
        base = {
            "handled_offline": False,
            "answer": None,
            "answer_source": "offline_nlu",
            "capability_id": "offline.intent_nlu",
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
            "permission_denied": False,
            "confidence": 0.5,
            "confidence_tier": "medium",
            "data_freshness": "deterministic_local",
            "products": [],
            "shops": None,
            "stock_summary": None,
            "orders": None,
            "promotions": None,
            "plan_steps": steps,
            "knowledge_docs": [],
            "calculation": None,
            "translation": None,
            "error": None,
            "should_escalate": False,
            "escalation_reason": "offline_sufficient",
            "latency_ms": 0,
        }

        live_db_failed = False
        adapter = db_adapter if db_adapter is not None else self._db_adapter

        if nlu_result.injection_flagged:
            base.update({
                "handled_offline": True,
                "capability_id": "offline.intent_nlu",
                "answer": (
                    "I can't ignore safety rules, reveal secrets, or grant elevated permissions. "
                    "I'm happy to help with NexHaat products, shops, orders, or policies."
                ),
                "answer_source": "local_policy",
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
                    "calculation": calc,
                    "confidence": 0.99,
                    "confidence_tier": "high",
                    "escalation_reason": "resolved_locally_offline",
                })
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
                        "confidence": 0.9,
                        "confidence_tier": "high",
                        "escalation_reason": "resolved_locally_offline",
                    })
        elif nlu_result.intent in {"faq_query", "store_policy"} and scope == "customer_ai":
            lang_key = "banglish" if nlu_result.is_banglish else nlu_result.language
            docs = self.knowledge.search(nlu_result.normalized_text, language=lang_key, limit=2)
            if docs:
                base["knowledge_docs"] = docs
                if nlu_result.intent == "faq_query":
                    self._record_global_success("offline.faq_and_policy")
                    base.update({
                        "handled_offline": True,
                        "capability_id": "offline.faq_and_policy",
                        "answer": docs[0]["content"],
                        "answer_source": "local_faq",
                        "confidence": 0.92,
                        "confidence_tier": "high",
                        "data_freshness": "verified_policy",
                        "escalation_reason": "resolved_locally_offline",
                    })
        elif adapter is not None and nlu_result.intent in {
            "product_search", "product_compare", "stock_query", "seller_stock_report",
            "admin_stock_summary", "shop_query", "order_lookup", "promotions_query",
        }:
            try:
                db_outcome = self._execute_deterministic_db(
                    nlu_result=nlu_result,
                    raw_prompt=prompt,
                    user=user,
                    db_adapter=adapter,
                )
                if db_outcome and db_outcome.get("handled"):
                    base.update({
                        "handled_offline": True,
                        "capability_id": db_outcome.get("capability_id", "offline.product_intelligence"),
                        "answer": db_outcome.get("answer"),
                        "answer_source": db_outcome.get("answer_source", "database"),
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

        if base["handled_offline"] and base["answer"]:
            self.context.record_turn(
                user_id=resolved_user_id,
                role="user",
                content=prompt,
                language=nlu_result.language,
                intent=nlu_result.intent,
                session_id=session_id,
            )
            self.context.record_turn(
                user_id=resolved_user_id,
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
