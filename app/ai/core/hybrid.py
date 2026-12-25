"""Database-First Hybrid AI routing, measurable confidence scoring, FAQ lookup,
and minimum-context sanitization for safe online AI escalation.

Pure stdlib so every routing and confidence rule can be unit-tested directly
without requiring Flask or an external AI API key.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from .guardrails import redact_personal_data
from .intents import DetectedIntent, normalize_query_text

# Canonical routing categories for NexHaat Database-First Hybrid AI.
CAT_DATABASE_QUERY = "DATABASE_QUERY"
CAT_PRODUCT_SEARCH = "PRODUCT_SEARCH"
CAT_STOCK_QUERY = "STOCK_QUERY"
CAT_SHOP_QUERY = "SHOP_QUERY"
CAT_ORDER_QUERY = "ORDER_QUERY"
CAT_POLICY_QUERY = "POLICY_QUERY"
CAT_FAQ_QUERY = "FAQ_QUERY"
CAT_GENERAL_KNOWLEDGE = "GENERAL_KNOWLEDGE"
CAT_COMPLEX_REASONING = "COMPLEX_REASONING"
CAT_MULTI_STEP_TASK = "MULTI_STEP_TASK"
CAT_AMBIGUOUS_QUERY = "AMBIGUOUS_QUERY"
CAT_UNSUPPORTED_QUERY = "UNSUPPORTED_QUERY"

ALL_ROUTE_CATEGORIES = frozenset({
    CAT_DATABASE_QUERY,
    CAT_PRODUCT_SEARCH,
    CAT_STOCK_QUERY,
    CAT_SHOP_QUERY,
    CAT_ORDER_QUERY,
    CAT_POLICY_QUERY,
    CAT_FAQ_QUERY,
    CAT_GENERAL_KNOWLEDGE,
    CAT_COMPLEX_REASONING,
    CAT_MULTI_STEP_TASK,
    CAT_AMBIGUOUS_QUERY,
    CAT_UNSUPPORTED_QUERY,
})

# Categories that must always be resolved locally from authoritative DB / logic first.
DATABASE_FIRST_CATEGORIES = frozenset({
    CAT_DATABASE_QUERY,
    CAT_PRODUCT_SEARCH,
    CAT_STOCK_QUERY,
    CAT_SHOP_QUERY,
    CAT_ORDER_QUERY,
    CAT_POLICY_QUERY,
    CAT_FAQ_QUERY,
})

_COMPLEX_REASONING_RE = re.compile(
    r"(?i)\b(explain\s+(?:in\s+detail|why|how\s+to\s+grow)|strategy|marketing\s+plan|"
    r"step[- ]by[- ]step|pros\s+and\s+cons|write\s+(?:a|an|me)\b|draft\s+(?:a|an)\s+(?:email|post|ad|caption|blog)|"
    r"summarize\s+the\s+market|deep\s+analysis|business\s+plan|swot|essay|story|poem)\b"
    r"|বিস্তারিত\s*ব্যাখ্যা|কৌশল|মার্কেটিং\s*প্ল্যান|রচনা|কবিতা|লিখে\s*দাও"
)

_MULTI_STEP_FIXED_PHRASES = (
    "and then",
    "after that",
    "plan my",
    "build a full",
    "multiple steps",
)
_MULTI_STEP_ORDERED_PHRASES = (
    ("compare", "and create"),
    ("first", "then"),
)


def _is_word_char(char: str) -> bool:
    return char == "_" or char.isalnum()


def _has_word_boundaries(text: str, start: int, end: int) -> bool:
    before_ok = start == 0 or _is_word_char(text[start - 1]) != _is_word_char(text[start])
    after_ok = end == len(text) or _is_word_char(text[end - 1]) != _is_word_char(text[end])
    return before_ok and after_ok


def _contains_word_phrase(text: str, phrase: str) -> bool:
    start = 0
    while True:
        index = text.find(phrase, start)
        if index == -1:
            return False
        if _has_word_boundaries(text, index, index + len(phrase)):
            return True
        start = index + 1


def _contains_ordered_phrase(
    text: str, first: str, last: str, *, word_boundaries: bool = True
) -> bool:
    start = 0
    first_end = -1
    while True:
        index = text.find(first, start)
        if index == -1:
            return False
        end = index + len(first)
        if (
            (not word_boundaries or _has_word_boundaries(text, index, end))
            and end < len(text)
            and text[end] == " "
        ):
            first_end = end
            break
        start = index + 1

    search_from = first_end + 3
    position = text.find(last, search_from)
    while position != -1:
        end = position + len(last)
        if text[position - 1] == " " and (
            not word_boundaries or _has_word_boundaries(text, position, end)
        ):
            return True
        position = text.find(last, position + 1)
    return False


def _is_multi_step_request(raw: str) -> bool:
    text = " ".join(raw.lower().split())
    if not text:
        return False
    if "ধাপে ধাপে" in text:
        return True
    if _contains_ordered_phrase(text, "তারপর", "এবং", word_boundaries=False):
        return True
    if any(_contains_word_phrase(text, phrase) for phrase in _MULTI_STEP_FIXED_PHRASES):
        return True
    return any(
        _contains_ordered_phrase(text, first, last)
        for first, last in _MULTI_STEP_ORDERED_PHRASES
    )

_EXPLICIT_AI_RE = re.compile(
    r"(?i)\b(ask\s+(?:ai|gemini|online)|use\s+(?:online|advanced)\s+ai|deep\s+think|think\s+harder)\b"
)

_SHOP_QUERY_RE = re.compile(
    r"(?i)\b(shop|store|vendor|merchant|boutique|seller\s+page|from\s+which\s+shop|"
    r"dokane|dokan|store\s+products|shop\s+products)\b"
    r"|দোকান|দোকানে|স্টোর|স্টোরে|শপ|কোন\s*দোকান"
)

_STOCK_QUERY_RE = re.compile(
    r"(?i)\b(low\s*stock|out\s*of\s*stock|in\s*stock|stock\s*level|stock\s*count|inventory|"
    r"how\s+many\s+left|available\s+stock|stockout|stock\s+kom|stock\s+ache|stock\s+shes)\b"
    r"|স্টক|মজুদ|কম\s*স্টক|শেষ\s*হয়ে|আছে\s*কিনা"
)

_PROMO_QUERY_RE = re.compile(
    r"(?i)\b(coupon|promo(?:\s*code)?|voucher|discount\s*code|active\s*deal|offer|flash\s*sale|promotion)\b"
    r"|কুপন|অফার|ডিসকাউন্ট|ছাড়|ছাড়|প্রমো"
)

_FAQ_ENTRIES: tuple[tuple[tuple[str, ...], dict[str, str]], ...] = (
    (
        ("payment method", "how to pay", "bkash", "nagad", "cash on delivery", "cod", "sslcommerz", "পেমেন্ট", "কিভাবে টাকা", "ক্যাশ অন"),
        {
            "en": "NexHaat supports Cash on Delivery (COD) and online payment via SSLCOMMERZ where enabled at checkout. Payment status is verified strictly by the server—never rely on a browser redirect alone.",
            "bn": "নেক্সহাটে ক্যাশ অন ডেলিভারি (COD) এবং চেকআউটে চালু থাকলে SSLCOMMERZ-এর মাধ্যমে অনলাইন পেমেন্ট সমর্থিত। পেমেন্ট স্ট্যাটাস সবসময় সার্ভার থেকে যাচাই করা হয়।",
            "banglish": "NexHaat-e Cash on Delivery (COD) ebong checkout-e enabled thakle SSLCOMMERZ online payment support kore. Payment status server theke verify hoy.",
        },
    ),
    (
        ("how to return", "return process", "return order", "ফেরত কিভাবে", "রিটার্ন কিভাবে", "kivabe return"),
        {
            "en": "Open My Orders, select your delivered order, and submit a return request within the active return window configured in store policy. Refunds are reviewed and processed through NexHaat's authorized return workflow.",
            "bn": "‘আমার অর্ডার’ পেজে গিয়ে ডেলিভার্ড অর্ডারটি নির্বাচন করুন এবং স্টোর পলিসির নির্ধারিত রিটার্ন সময়ের মধ্যে রিটার্ন রিকোয়েস্ট জমা দিন।",
            "banglish": "My Orders e giye delivered order select korun ebong store policy er return window er moddhe return request submit korun.",
        },
    ),
    (
        ("become a seller", "how to sell", "open shop", "seller apply", "সেলার হব", "দোকান খুলব", "kivabe sell"),
        {
            "en": "You can apply for a seller account from the NexHaat Seller Application page. Once an administrator approves your store profile, you can publish products and manage your inventory from the Seller Portal.",
            "bn": "নেক্সহাটের সেলার অ্যাপ্লিকেশন পেজ থেকে সেলার অ্যাকাউন্টের জন্য আবেদন করতে পারেন। অ্যাডমিন অনুমোদনের পর সেলার পোর্টাল থেকে পণ্য ও স্টক পরিচালনা করতে পারবেন।",
            "banglish": "NexHaat Seller Application page theke apply korte parben. Admin approval er por Seller Portal theke product o stock manage kora jabe.",
        },
    ),
    (
        ("link telegram", "telegram bot", "টেলিগ্রাম", "telegram connect"),
        {
            "en": "Open the NexHaat Telegram Customer Bot and send /link to generate a one-time link code, then enter it inside your NexHaat account settings to check orders and cart securely.",
            "bn": "নেক্সহাট টেলিগ্রাম কাস্টমার বটে /link কমান্ড দিয়ে ওয়ান-টাইম কোড তৈরি করুন এবং আপনার নেক্সহাট অ্যাকাউন্টে যুক্ত করুন।",
            "banglish": "NexHaat Telegram bot e /link pathiye one-time code nin, tarpor account settings e link korun.",
        },
    ),
    (
        ("how to order", "place order", "checkout", "অর্ডার করব", "কিভাবে অর্ডার", "kivabe order"),
        {
            "en": "Browse or search products, add available items to your cart, review quantities and delivery details at checkout, select COD or SSLCOMMERZ, and confirm your order. Order totals are always calculated on the server.",
            "bn": "পণ্য খুঁজে কার্টে যোগ করুন, চেকআউটে ঠিকানা ও পরিমাণ যাচাই করে COD অথবা SSLCOMMERZ বেছে অর্ডার নিশ্চিত করুন।",
            "banglish": "Product khuje cart e add korun, checkout e address o quantity check kore COD ba SSLCOMMERZ diye order confirm korun.",
        },
    ),
)

_GREETING_RE = re.compile(r"(?i)^(?:hi|hello|hey|assalamu\s*alaikum|salam|হাই|হ্যালো|সালাম|নমস্কার|help|sahajjo|সাহায্য)[!.? ]*$")


@dataclass(frozen=True)
class HybridRouteDecision:
    category: str
    language: str
    requires_live_db: bool
    explicit_ai_requested: bool
    reason: str
    intent: str


@dataclass(frozen=True)
class ConfidenceAssessment:
    score: float
    tier: str  # "high" | "medium" | "low"
    signals: dict[str, float] = field(default_factory=dict)
    explanation: str = ""


def match_local_faq(prompt: str, language: str = "en") -> str | None:
    """Return a verified static FAQ answer without calling any AI provider."""
    lowered = normalize_query_text(prompt)
    lang_key = "bn" if language == "bn" else ("banglish" if language == "banglish" else "en")
    for keywords, answers in _FAQ_ENTRIES:
        if any(kw in lowered for kw in keywords):
            return answers.get(lang_key) or answers["en"]
    return None


def classify_hybrid_route(
    prompt: str,
    *,
    scope: str,
    detected: DetectedIntent,
) -> HybridRouteDecision:
    """Classify every EN/BN/Banglish request into a Database-First Hybrid AI route."""
    raw = str(prompt or "").strip()
    lowered = normalize_query_text(raw)
    explicit_ai = bool(_EXPLICIT_AI_RE.search(raw))

    if detected.injection_flagged:
        return HybridRouteDecision(
            category=CAT_UNSUPPORTED_QUERY,
            language=detected.language,
            requires_live_db=False,
            explicit_ai_requested=False,
            reason="safety_policy_blocked",
            intent=detected.intent,
        )

    if scope == "security_ai":
        return HybridRouteDecision(
            category=CAT_DATABASE_QUERY,
            language=detected.language,
            requires_live_db=True,
            explicit_ai_requested=False,
            reason="security_scope_local",
            intent=detected.intent,
        )

    if scope == "rider_ai":
        return HybridRouteDecision(
            category=CAT_FAQ_QUERY,
            language=detected.language,
            requires_live_db=False,
            explicit_ai_requested=False,
            reason="rider_guidance_local",
            intent=detected.intent,
        )

    if scope in {"seller_ai", "admin_ai"}:
        if _COMPLEX_REASONING_RE.search(raw) or explicit_ai:
            return HybridRouteDecision(
                category=CAT_COMPLEX_REASONING,
                language=detected.language,
                requires_live_db=True,
                explicit_ai_requested=explicit_ai,
                reason="complex_reasoning_over_authorized_data",
                intent=detected.intent,
            )
        if _STOCK_QUERY_RE.search(lowered):
            return HybridRouteDecision(
                category=CAT_STOCK_QUERY,
                language=detected.language,
                requires_live_db=True,
                explicit_ai_requested=False,
                reason="authorized_stock_query",
                intent=detected.intent,
            )
        return HybridRouteDecision(
            category=CAT_DATABASE_QUERY,
            language=detected.language,
            requires_live_db=True,
            explicit_ai_requested=False,
            reason="authorized_role_analytics",
            intent=detected.intent,
        )

    # Customer / Guest scope — prioritize live database queries over online AI.
    if _is_multi_step_request(raw) and not detected.entities.get("order_number"):
        return HybridRouteDecision(
            category=CAT_MULTI_STEP_TASK,
            language=detected.language,
            requires_live_db=True,
            explicit_ai_requested=explicit_ai,
            reason="multi_step_synthesis",
            intent=detected.intent,
        )

    if _COMPLEX_REASONING_RE.search(raw) or explicit_ai:
        return HybridRouteDecision(
            category=CAT_COMPLEX_REASONING,
            language=detected.language,
            requires_live_db=False,
            explicit_ai_requested=explicit_ai,
            reason="complex_or_explicit_ai",
            intent=detected.intent,
        )

    if detected.intent in {"order_lookup", "order_cancel_guidance"} or detected.entities.get("order_number"):
        return HybridRouteDecision(
            category=CAT_ORDER_QUERY,
            language=detected.language,
            requires_live_db=True,
            explicit_ai_requested=False,
            reason="live_order_lookup",
            intent=detected.intent,
        )

    if _STOCK_QUERY_RE.search(lowered):
        return HybridRouteDecision(
            category=CAT_STOCK_QUERY,
            language=detected.language,
            requires_live_db=True,
            explicit_ai_requested=False,
            reason="live_stock_lookup",
            intent="stock_query",
        )

    if _SHOP_QUERY_RE.search(lowered):
        return HybridRouteDecision(
            category=CAT_SHOP_QUERY,
            language=detected.language,
            requires_live_db=True,
            explicit_ai_requested=False,
            reason="live_shop_lookup",
            intent="shop_query",
        )

    if _PROMO_QUERY_RE.search(lowered):
        return HybridRouteDecision(
            category=CAT_DATABASE_QUERY,
            language=detected.language,
            requires_live_db=True,
            explicit_ai_requested=False,
            reason="live_promotions_lookup",
            intent="promotions_query",
        )

    if detected.intent == "store_policy":
        return HybridRouteDecision(
            category=CAT_POLICY_QUERY,
            language=detected.language,
            requires_live_db=True,
            explicit_ai_requested=False,
            reason="verified_store_policy",
            intent=detected.intent,
        )

    if detected.intent == "support_info" or match_local_faq(raw, detected.language) is not None:
        return HybridRouteDecision(
            category=CAT_FAQ_QUERY,
            language=detected.language,
            requires_live_db=False,
            explicit_ai_requested=False,
            reason="deterministic_faq_match",
            intent=detected.intent,
        )

    if detected.intent in {
        "product_search",
        "product_compare",
        "recommendations",
        "categories",
        "review_summary",
        "cart_view",
        "cart_mutate",
    }:
        return HybridRouteDecision(
            category=CAT_PRODUCT_SEARCH if detected.intent != "cart_view" else CAT_DATABASE_QUERY,
            language=detected.language,
            requires_live_db=True,
            explicit_ai_requested=False,
            reason="live_catalog_query",
            intent=detected.intent,
        )

    if _GREETING_RE.match(raw) or len(raw) <= 3:
        return HybridRouteDecision(
            category=CAT_AMBIGUOUS_QUERY,
            language=detected.language,
            requires_live_db=False,
            explicit_ai_requested=False,
            reason="short_or_greeting",
            intent=detected.intent,
        )

    return HybridRouteDecision(
        category=CAT_GENERAL_KNOWLEDGE,
        language=detected.language,
        requires_live_db=False,
        explicit_ai_requested=False,
        reason="general_non_db_query",
        intent=detected.intent,
    )


def evaluate_answer_confidence(
    *,
    intent_reliability: float,
    entity_resolved: bool,
    result_complete: bool,
    data_freshness: float,
    permission_verified: bool,
    tool_succeeded: bool,
) -> ConfidenceAssessment:
    """Compute a transparent, measurable confidence score from weighted signals.

    Weights sum strictly to 1.00:
    - intent_reliability:  0.20
    - entity_resolved:     0.20
    - result_complete:     0.20
    - data_freshness:      0.15
    - permission_verified: 0.15
    - tool_succeeded:      0.10
    """
    signals = {
        "intent_reliability": round(max(0.0, min(1.0, float(intent_reliability))), 3),
        "entity_resolved": 1.0 if entity_resolved else 0.3,
        "result_complete": 1.0 if result_complete else 0.25,
        "data_freshness": round(max(0.0, min(1.0, float(data_freshness))), 3),
        "permission_verified": 1.0 if permission_verified else 0.0,
        "tool_succeeded": 1.0 if tool_succeeded else 0.0,
    }
    score = (
        signals["intent_reliability"] * 0.20
        + signals["entity_resolved"] * 0.20
        + signals["result_complete"] * 0.20
        + signals["data_freshness"] * 0.15
        + signals["permission_verified"] * 0.15
        + signals["tool_succeeded"] * 0.10
    )
    score = round(max(0.0, min(1.0, score)), 3)
    if not permission_verified:
        tier = "high"  # Authoritative denial — do NOT escalate around RBAC.
        explanation = "Access denied authoritatively by server permissions."
    elif score >= 0.72:
        tier = "high"
        explanation = "Resolved directly from verified local/database records."
    elif score >= 0.45:
        tier = "medium"
        explanation = "Partial match; clarification or additional retrieval may help."
    else:
        tier = "low"
        explanation = "Insufficient verified local data to answer completely."
    return ConfidenceAssessment(score=score, tier=tier, signals=signals, explanation=explanation)


def should_escalate_to_online(
    route: HybridRouteDecision,
    confidence: ConfidenceAssessment,
    *,
    provider_configured: bool,
    permission_denied: bool = False,
    db_retrieval_failed: bool = False,
) -> tuple[bool, str]:
    """Decide whether to escalate to paid online AI.

    Hard invariants:
    - Never escalate to bypass a permission denial.
    - Never escalate to let an AI guess failed stock/price/order values.
    - Never escalate for ordinary database-first queries resolved locally.
    - Never escalate if no online provider is configured.
    """
    if permission_denied:
        return False, "permission_denied_authoritative"
    if route.category == CAT_UNSUPPORTED_QUERY:
        return False, "unsupported_or_safety_blocked"
    if db_retrieval_failed and route.category in {CAT_STOCK_QUERY, CAT_ORDER_QUERY}:
        return False, "never_guess_live_stock_or_order"
    if not provider_configured:
        return False, "provider_not_configured"
    if route.explicit_ai_requested:
        return True, "explicit_user_request"
    if route.category in {CAT_COMPLEX_REASONING, CAT_MULTI_STEP_TASK}:
        return True, f"route_{route.category.lower()}"
    if route.category == CAT_GENERAL_KNOWLEDGE:
        return True, "general_knowledge_outside_db"
    if route.category in DATABASE_FIRST_CATEGORIES and confidence.tier in {"high", "medium"}:
        return False, "answered_locally_from_db"
    if confidence.tier == "low" and route.category not in {CAT_STOCK_QUERY, CAT_ORDER_QUERY}:
        return True, "low_confidence_fallback"
    return False, "local_sufficient"


def minimize_provider_context(facts: dict | None, *, max_chars: int = 3200) -> dict:
    """Strip secrets/PII and bound context strictly before sending to an online provider."""
    if not isinstance(facts, dict):
        return {}
    blocked_keys = {
        "api_key", "secret", "password", "password_hash", "token", "access_token",
        "authorization", "cookie", "session", "database_url", "email", "phone",
        "address", "nid", "card", "otp", "token_hash",
    }

    def _clean(value):
        if isinstance(value, dict):
            return {
                str(k): _clean(v)
                for k, v in value.items()
                if str(k).lower() not in blocked_keys
            }
        if isinstance(value, list):
            return [_clean(item) for item in value[:12]]
        if isinstance(value, str):
            return redact_personal_data(value)[:500]
        return value

    cleaned = _clean(facts)
    encoded = json.dumps(cleaned, ensure_ascii=False, default=str)
    if len(encoded) <= max_chars:
        return cleaned
    return {"truncated_summary": encoded[: max(200, max_chars - 40)]}
