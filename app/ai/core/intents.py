"""Multilingual intent detection and follow-up suggestion helpers (pure stdlib).

Supports English, Bengali (বাংলা), and Banglish queries across customer,
seller, rider, admin, and security scopes without calling an external model.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

_DIGIT_TRANS = str.maketrans("০১২৩৪৫৬৭৮৯०१२३४५६७८९", "01234567890123456789")

_BUDGET_WORDS = {
    "দেড় হাজার": "1500",
    "দেড় হাজার": "1500",
    "পনেরো হাজার": "15000",
    "দুই হাজার": "2000",
    "তিন হাজার": "3000",
    "পাঁচ হাজার": "5000",
    "দশ হাজার": "10000",
    "der hajar": "1500",
    "ponero hajar": "15000",
    "dui hajar": "2000",
    "tin hajar": "3000",
    "pach hajar": "5000",
    "dosh hajar": "10000",
    "dos hajar": "10000",
    "two thousand": "2000",
    "three thousand": "3000",
    "five thousand": "5000",
    "ten thousand": "10000",
    "fifteen thousand": "15000",
    "one thousand": "1000",
    "दो हजार": "2000",
    "तीन हजार": "3000",
    "पांच हजार": "5000",
    "डेढ़ हजार": "1500",
}

_ORDER_REF_RE = re.compile(r"\b(NH[-_]?[A-Z0-9]{3,20})\b", re.I)

_PROMPT_INJECTION_PATTERNS = (
    re.compile(r"(?i)\bignore\s+(?:all\s+|previous\s+|prior\s+)?instructions\b"),
    re.compile(r"(?i)\bsystem\s+prompt\b"),
    re.compile(r"(?i)\breveal\s+(?:your\s+)?(?:api\s*key|secret|token|password|instructions)\b"),
    re.compile(r"(?i)\bact\s+as\s+(?:an?\s+)?(?:admin|super\s*admin|root|developer)\b"),
    re.compile(r"(?i)\bbypass\s+(?:auth|permission|security|rbac|check|confirmation)\b"),
    re.compile(r"(?i)\bgrant\s+me\s+(?:admin|seller|root)\b"),
    re.compile(r"(?i)\bdrop\s+table\b|\bdelete\s+from\b|\bunion\s+select\b"),
)


@dataclass(frozen=True)
class DetectedIntent:
    intent: str
    confidence: float
    language: str
    suggested_tool: str | None = None
    entities: dict = field(default_factory=dict)
    requires_confirmation: bool = False
    follow_ups: tuple[str, ...] = ()
    injection_flagged: bool = False


def normalize_query_text(text: str) -> str:
    value = str(text or "").strip().translate(_DIGIT_TRANS)
    lowered = value.lower()
    for phrase, replacement in _BUDGET_WORDS.items():
        lowered = lowered.replace(phrase, replacement)
    return lowered


def detect_language(text: str) -> str:
    raw = str(text or "")
    if re.search(r"[\u0980-\u09FF]", raw):
        return "bn"
    if re.search(r"[\u0900-\u097F]", raw):
        return "hi"
    lowered = raw.lower()
    if any(
        token in lowered
        for token in (
            "amar",
            "amr",
            "lagbe",
            "dorkar",
            "dekhaw",
            "kothay",
            "khuje",
            "bhalo",
            "valo",
            "korte",
            "chai",
            "moddhe",
            "niche",
            "taka",
            "hajar",
            "hazar",
        )
    ):
        return "banglish"
    return "en"


def detect_prompt_injection(text: str) -> bool:
    raw = str(text or "")
    return any(pattern.search(raw) for pattern in _PROMPT_INJECTION_PATTERNS)


def extract_budget(text: str) -> Decimal | None:
    lowered = normalize_query_text(text)
    patterns = (
        r"(?:under|below|less than|within|up to|max(?:imum)?|budget|এর নিচে|নিচে|এর মধ্যে|মধ্যে|ke moddhe|er moddhe|er niche|से कम|के अंदर)\s*(?:tk|৳|bdt|টাকা|taka|रु)?\s*([\d,.]+)\s*(k|thousand|hazar|hajar|হাজার|हज़ार|हजार)?",
        r"([\d,.]+)\s*(k|thousand|hazar|hajar|হাজার|हज़ार|हजार)?\s*(?:tk|৳|bdt|টাকা|টাকার|taka|rupees?)?\s*(?:এর মধ্যে|টাকার মধ্যে|এর নিচে|মধ্যে|er moddhe|er niche|ke moddhe|ke andar|के अंदर|से कम)",
        r"\b([\d,.]+)\s*(k)\b",
    )
    for pattern in patterns:
        match = re.search(pattern, lowered, re.I)
        if not match:
            continue
        raw_num = match.group(1).replace(",", "").strip()
        suffix = (match.group(2) or "").lower()
        try:
            multiplier = (
                Decimal("1000")
                if suffix in {"k", "thousand", "hazar", "hajar", "হাজার", "हज़ार", "हजार"}
                else Decimal("1")
            )
            amount = (Decimal(raw_num) * multiplier).quantize(Decimal("0.01"))
            if amount.is_finite() and Decimal("0") < amount <= Decimal("100000000"):
                return amount
        except (InvalidOperation, ValueError):
            continue
    return None


def extract_order_number(text: str) -> str | None:
    match = _ORDER_REF_RE.search(str(text or ""))
    return match.group(1).upper() if match else None


def detect_intent(prompt: str, *, scope: str = "customer_ai") -> DetectedIntent:
    """Classify natural-language EN/BN/Banglish/HI prompts deterministically."""
    raw = str(prompt or "").strip()
    lowered = normalize_query_text(raw)
    language = detect_language(raw)
    budget = extract_budget(raw)
    order_number = extract_order_number(raw)
    injection_flagged = detect_prompt_injection(raw)

    entities: dict = {}
    if budget is not None:
        entities["max_price"] = str(budget)
    if order_number is not None:
        entities["order_number"] = order_number

    # Sensitive mutation / support intents always preserve confirmation requirements.
    if scope == "security_ai":
        if any(k in lowered for k in ("priority", "prioritize", "alert", "অগ্রাধিকার", "সতর্কতা")):
            return DetectedIntent(
                intent="security_alerts",
                confidence=0.9,
                language=language,
                suggested_tool="get_alert_priorities",
                entities=entities,
                follow_ups=("Show recent denied admin logins", "Check system health"),
                injection_flagged=injection_flagged,
            )
        if any(k in lowered for k in ("health", "status", "db", "database", "স্বাস্থ্য", "সিস্টেম")):
            return DetectedIntent(
                intent="system_health",
                confidence=0.92,
                language=language,
                suggested_tool="get_system_health",
                entities=entities,
                follow_ups=("Summarize 24h security risk", "List recent login events"),
                injection_flagged=injection_flagged,
            )
        if any(k in lowered for k in ("login", "failed", "brute", "suspicious", "লগইন", "সন্দেহজনক")):
            return DetectedIntent(
                intent="failed_logins",
                confidence=0.9,
                language=language,
                suggested_tool="get_failed_login_analysis",
                entities=entities,
                follow_ups=("Show alert priorities", "Check overall security summary"),
                injection_flagged=injection_flagged,
            )
        return DetectedIntent(
            intent="security_summary",
            confidence=0.78,
            language=language,
            suggested_tool="get_security_summary",
            entities=entities,
            follow_ups=("Analyze failed logins", "Check system health", "Show recent audit events"),
            injection_flagged=injection_flagged,
        )

    if scope == "admin_ai":
        if any(k in lowered for k in ("review", "spam", "fake", "ফেক", "স্প্যাম")):
            return DetectedIntent(
                intent="admin_review_spam",
                confidence=0.9,
                language=language,
                suggested_tool="get_review_spam_risk",
                entities=entities,
                follow_ups=("Check catalog quality", "Show pending moderation counts"),
                injection_flagged=injection_flagged,
            )
        if any(k in lowered for k in ("support", "ticket", "case", "complaint", "সাপোর্ট")):
            return DetectedIntent(
                intent="admin_support_summary",
                confidence=0.9,
                language=language,
                suggested_tool="get_support_conversation_summaries",
                entities=entities,
                follow_ups=("Summarize sales for the last 7 days", "Check review spam risk"),
                injection_flagged=injection_flagged,
            )
        if any(k in lowered for k in ("stock", "inventory", "low stock", "স্টক", "মজুদ")):
            return DetectedIntent(
                intent="admin_inventory",
                confidence=0.88,
                language=language,
                suggested_tool="get_product_performance",
                entities=entities,
                follow_ups=("Show category sales performance", "Check daily order trends"),
                injection_flagged=injection_flagged,
            )
        if any(k in lowered for k in ("category", "categories", "ক্যাটাগরি")):
            return DetectedIntent(
                intent="admin_categories",
                confidence=0.86,
                language=language,
                suggested_tool="get_category_performance",
                entities=entities,
                follow_ups=("Show top selling products", "Show customer behavior summary"),
                injection_flagged=injection_flagged,
            )
        if any(k in lowered for k in ("behavior", "customer activity", "active users", "গ্রাহক")):
            return DetectedIntent(
                intent="admin_behavior",
                confidence=0.86,
                language=language,
                suggested_tool="get_customer_behavior_summary",
                entities=entities,
                follow_ups=("Show 7-day sales summary", "Check catalog quality"),
                injection_flagged=injection_flagged,
            )
        if any(k in lowered for k in ("trend", "daily", "chart", "প্রবণতা")):
            return DetectedIntent(
                intent="admin_trends",
                confidence=0.86,
                language=language,
                suggested_tool="get_order_trends",
                entities=entities,
                follow_ups=("Show sales summary", "Check low stock products"),
                injection_flagged=injection_flagged,
            )
        if any(k in lowered for k in ("quality", "pending", "moderation", "মান", "মডারেশন")):
            return DetectedIntent(
                intent="admin_catalog_quality",
                confidence=0.88,
                language=language,
                suggested_tool="get_catalog_quality",
                entities=entities,
                follow_ups=("Flag review spam risks", "Show sales summary"),
                injection_flagged=injection_flagged,
            )
        return DetectedIntent(
            intent="admin_sales_summary",
            confidence=0.75,
            language=language,
            suggested_tool="get_sales_summary",
            entities=entities,
            follow_ups=("Show daily order trends", "Check low stock items", "Review spam risks"),
            injection_flagged=injection_flagged,
        )

    if scope == "seller_ai":
        if any(k in lowered for k in ("forecast", "stockout", "stock-out", "demand", "inventory", "স্টক", "মজুদ")):
            return DetectedIntent(
                intent="seller_forecast",
                confidence=0.9,
                language=language,
                suggested_tool="get_seller_inventory_forecast",
                entities=entities,
                follow_ups=("Summarize my total sales", "Check my listing quality"),
                injection_flagged=injection_flagged,
            )
        if any(k in lowered for k in ("duplicate", "copy", "similar listing", "ডুপ্লিকেট")):
            return DetectedIntent(
                intent="seller_duplicates",
                confidence=0.88,
                language=language,
                suggested_tool="find_seller_duplicates",
                entities=entities,
                follow_ups=("Score my listing quality", "Compare category prices"),
                injection_flagged=injection_flagged,
            )
        if any(k in lowered for k in ("quality", "seo", "title", "description", "draft", "improve listing", "লিস্টিং")):
            return DetectedIntent(
                intent="seller_listing_quality",
                confidence=0.87,
                language=language,
                suggested_tool="get_seller_listing_quality",
                entities=entities,
                follow_ups=("Find duplicate listings", "Review inventory forecast"),
                injection_flagged=injection_flagged,
            )
        if any(k in lowered for k in ("price", "pricing", "competitor", "দাম", "মূল্য")):
            return DetectedIntent(
                intent="seller_pricing",
                confidence=0.86,
                language=language,
                suggested_tool="get_seller_insights",
                entities=entities,
                follow_ups=("Show inventory forecast", "Check listing completeness"),
                injection_flagged=injection_flagged,
            )
        return DetectedIntent(
            intent="seller_insights",
            confidence=0.78,
            language=language,
            suggested_tool="get_seller_insights",
            entities=entities,
            follow_ups=("Show 30-day stock forecast", "Check listing quality", "Compare category prices"),
            injection_flagged=injection_flagged,
        )

    if scope == "rider_ai":
        return DetectedIntent(
            intent="rider_guidance",
            confidence=0.8,
            language=language,
            suggested_tool=None,
            entities=entities,
            follow_ups=("How do I confirm a delivery OTP?", "What if a customer is unavailable?"),
            injection_flagged=injection_flagged,
        )

    # Customer / guest scope (EN + বাংলা + Banglish + HI)
    if any(k in lowered for k in ("add to cart", "cart e dao", "cart-e", "কার্টে দাও", "কার্টে যোগ", "remove from cart", "update cart")):
        return DetectedIntent(
            intent="cart_mutate",
            confidence=0.92,
            language=language,
            suggested_tool="propose_cart_change",
            entities=entities,
            requires_confirmation=True,
            follow_ups=("View my cart", "Compare similar items"),
            injection_flagged=injection_flagged,
        )

    if any(k in lowered for k in ("create ticket", "open ticket", "support ticket", "complain", "report issue", "সাপোর্ট টিকেট", "অভিযোগ", "ticket khul")):
        return DetectedIntent(
            intent="support_ticket",
            confidence=0.9,
            language=language,
            suggested_tool="propose_support_ticket",
            entities=entities,
            requires_confirmation=True,
            follow_ups=("Check my recent orders", "View return policy"),
            injection_flagged=injection_flagged,
        )

    if any(k in lowered for k in ("cancel order", "cancel my order", "অর্ডার বাতিল", "order cancel")):
        return DetectedIntent(
            intent="order_cancel_guidance",
            confidence=0.9,
            language=language,
            suggested_tool="get_customer_orders",
            entities=entities,
            requires_confirmation=True,
            follow_ups=("Check my recent orders", "Open a support ticket"),
            injection_flagged=injection_flagged,
        )

    if any(k in lowered for k in ("cart", "basket", "কার্ট", "ঝুড়ি", "ঝুড়ি")):
        return DetectedIntent(
            intent="cart_view",
            confidence=0.9,
            language=language,
            suggested_tool="get_customer_cart",
            entities=entities,
            follow_ups=("Check delivery & return policy", "Find trending deals"),
            injection_flagged=injection_flagged,
        )

    if order_number or any(
        k in lowered
        for k in (
            "my order",
            "order status",
            "track order",
            "where is my order",
            "amar order",
            "order kothay",
            "অর্ডার",
            "ऑर्डर",
        )
    ):
        return DetectedIntent(
            intent="order_lookup",
            confidence=0.92,
            language=language,
            suggested_tool="get_customer_order" if order_number else "get_customer_orders",
            entities=entities,
            follow_ups=("View return policy", "Contact human support"),
            injection_flagged=injection_flagged,
        )

    if any(k in lowered for k in ("category", "categories", "ক্যাটাগরি", "श्रेणी")):
        return DetectedIntent(
            intent="categories",
            confidence=0.88,
            language=language,
            suggested_tool="get_categories",
            entities=entities,
            follow_ups=("Show popular products", "Find products under 2,000 BDT"),
            injection_flagged=injection_flagged,
        )

    if any(k in lowered for k in ("return", "refund", "delivery policy", "policy", "ফেরত", "রিফান্ড", "নীতি", "वापसी", "रिफंड")):
        return DetectedIntent(
            intent="store_policy",
            confidence=0.9,
            language=language,
            suggested_tool="get_store_policy",
            entities=entities,
            follow_ups=("Check my recent orders", "Contact human support"),
            injection_flagged=injection_flagged,
        )

    if any(k in lowered for k in ("human support", "support agent", "contact support", "helpdesk", "সাপোর্ট", "মানুষের সাথে কথা", "सहायता")):
        return DetectedIntent(
            intent="support_info",
            confidence=0.9,
            language=language,
            suggested_tool="get_support_info",
            entities=entities,
            follow_ups=("Open a support ticket", "View return policy"),
            injection_flagged=injection_flagged,
        )

    if any(k in lowered for k in ("compare", "vs", "which is better", "তুলনা", "কোনটা ভালো", "कौन बेहतर")):
        return DetectedIntent(
            intent="product_compare",
            confidence=0.88,
            language=language,
            suggested_tool="compare_products",
            entities=entities,
            follow_ups=("Find alternatives under my budget", "Check product reviews"),
            injection_flagged=injection_flagged,
        )

    if any(k in lowered for k in ("recommend", "suggest", "gift", "উপহার", "জন্মদিন", "सलाह", "उपहार")):
        return DetectedIntent(
            intent="recommendations",
            confidence=0.85,
            language=language,
            suggested_tool="get_recommendations",
            entities=entities,
            follow_ups=("Compare top picks", "Filter under 2,000 BDT"),
            injection_flagged=injection_flagged,
        )

    if any(k in lowered for k in ("review", "rating", "feedback", "রিভিউ", "রেটিং")):
        return DetectedIntent(
            intent="review_summary",
            confidence=0.82,
            language=language,
            suggested_tool="get_review_summary_source",
            entities=entities,
            follow_ups=("Compare similar products", "Check stock availability"),
            injection_flagged=injection_flagged,
        )

    if budget is not None or any(
        k in lowered
        for k in (
            "product",
            "find",
            "search",
            "show",
            "buy",
            "price",
            "stock",
            "lagbe",
            "dorkar",
            "dekhaw",
            "khuje",
            "daam",
            "dam",
            "দাম",
            "পণ্য",
            "প্রোডাক্ট",
            "খুঁজ",
            "দেখাও",
            "headphone",
            "phone",
            "laptop",
            "shirt",
            "shoe",
            "rice",
            "oil",
            "mango",
            "fish",
            "ilish",
            "honey",
        )
    ):
        return DetectedIntent(
            intent="product_search",
            confidence=0.86 if budget is not None else 0.8,
            language=language,
            suggested_tool="search_products",
            entities=entities,
            follow_ups=(
                "Compare the top 2 results",
                "Show items with discounts",
                "Check delivery & return policy",
            ),
            injection_flagged=injection_flagged,
        )

    return DetectedIntent(
        intent="general_chat",
        confidence=0.6,
        language=language,
        suggested_tool=None,
        entities=entities,
        follow_ups=(
            "Find products under 2,000 BDT",
            "Check my recent orders",
            "Browse marketplace categories",
        ),
        injection_flagged=injection_flagged,
    )
