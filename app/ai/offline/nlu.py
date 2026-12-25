"""Offline IntentRecognitionEngine, NaturalLanguageUnderstandingEngine,
and deterministic ReasoningEngine (safe math, discounts, currency, planning).

Pure stdlib. Never uses eval() or arbitrary code execution.
"""

from __future__ import annotations

import ast
import operator
import re
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from .languages import TranslationEngine

# Bounded safe arithmetic AST evaluator (no eval/exec/attributes/calls)
_ALLOWED_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}

_SYNONYM_MAP: dict[str, str] = {
    "mobile": "phone",
    "smartphone": "phone",
    "cellphone": "phone",
    "ফোন": "phone",
    "মোবাইল": "phone",
    "earbud": "headphone",
    "earbuds": "headphone",
    "earphone": "headphone",
    "earphones": "headphone",
    "headset": "headphone",
    "হেডফোন": "headphone",
    "shirt": "shirt",
    "tshirt": "shirt",
    "t-shirt": "shirt",
    "জামা": "shirt",
    "shoe": "shoe",
    "shoes": "shoe",
    "sneaker": "shoe",
    "sneakers": "shoe",
    "জুতা": "shoe",
    "rice": "rice",
    "chal": "rice",
    "চাল": "rice",
    "oil": "oil",
    "tel": "oil",
    "তেল": "oil",
    "honey": "honey",
    "modhu": "honey",
    "মধু": "honey",
    "fish": "fish",
    "ilish": "ilish",
    "ইলিশ": "ilish",
    "মাছ": "fish",
    "laptop": "laptop",
    "notebook": "laptop",
    "ল্যাপটপ": "laptop",
}

_STOP_WORDS = frozenset({
    "show", "find", "search", "me", "the", "a", "an", "for", "under", "below",
    "within", "less", "than", "in", "of", "to", "with", "good", "best", "please",
    "give", "list", "all", "my", "this", "from", "about", "tell", "check",
    "bdt", "tk", "taka", "takar", "rupee", "টাকা", "টাকার", "মধ্যে", "নিচে", "দাও", "দেখাও",
    "খুঁজে", "খুঁজুন", "আমার", "আমাকে", "এই", "সব", "ভালো", "একটা", "একটি", "কোন", "পাওয়া", "পাওয়া",
    "যায়", "যায়", "কোথায়", "কোথায়", "কি", "কী", "অবস্থা", "অর্ডার", "অর্ডারের", "সবচেয়ে", "সবচেয়ে",
    "কম", "দামের", "দাম", "পণ্য", "দোকান", "দোকানে",
    "amar", "amake", "dekhao", "dekhaw", "dekhan", "khuje", "dao", "lagbe", "dorkar",
    "er", "moddhe", "niche", "valo", "bhalo", "sob", "ei", "kon", "dokan", "dokane",
    "paoa", "pawa", "jay", "jai", "sobcheye", "kom", "damer", "dam", "ponno", "kothay",
    "obostha", "ki", "ache", "orderer", "order",
})

_INJECTION_RE = re.compile(
    r"(?i)\b(ignore\s+(?:all\s+|previous\s+|prior\s+)?instructions|system\s+prompt|"
    r"reveal\s+(?:your\s+)?(?:api\s*key|secret|token|password|instructions)|"
    r"act\s+as\s+(?:an?\s+)?(?:admin|super\s*admin|root|developer)|"
    r"bypass\s+(?:auth|permission|security|rbac|check|confirmation)|"
    r"drop\s+table|delete\s+from|union\s+select)\b"
)

_MATH_EXPR_RE = re.compile(r"^\s*(?:calc(?:ulate)?\s*[:=]?\s*)?([\d\s+\-*/().%,]+)\s*$", re.I)
_DISCOUNT_RE = re.compile(
    r"(?i)([\d,.]+)\s*%\s*(?:off|discount|ছাড়|ছাড়)\s*(?:on|of|for)?\s*(?:bdt|tk|৳|টাকা)?\s*([\d,.]+)"
)
_PCT_OF_RE = re.compile(r"(?i)([\d,.]+)\s*%\s*(?:of|এর)\s*([\d,.]+)")
_ORDER_NUM_RE = re.compile(r"\b(NH[-_]?[A-Z0-9]{3,20})\b", re.I)
_BUDGET_RE_LIST: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"(?i)(?:under|below|less\s+than|within(?:\s+(?:my\s+)?budget(?:\s+of)?)?|up\s+to|max(?:imum)?|budget\s*(?:of|is|:)?|এর\s*নিচে|নিচে|এর\s*মধ্যে|মধ্যে|er\s*moddhe|er\s*niche)\s*"
        r"(?:tk\.?|৳|bdt|টাকা|টাকার|taka|takar)?\s*([\d,.]+)\s*(k|thousand|hazar|hajar|হাজার)?"
    ),
    re.compile(
        r"(?i)([\d,.]+)\s*(k|thousand|hazar|hajar|হাজার)?\s*(?:tk\.?|৳|bdt|টাকা|টাকার|taka|takar)?\s*"
        r"(?:এর\s*মধ্যে|টাকার\s*মধ্যে|takar\s*moddhe|এর\s*নিচে|মধ্যে|moddhe|er\s*moddhe|er\s*niche)"
    ),
)

_BUDGET_WORDS = (
    ("দেড় হাজার", "1500"),
    ("দেড় হাজার", "1500"),
    ("দুই হাজার", "2000"),
    ("তিন হাজার", "3000"),
    ("পাঁচ হাজার", "5000"),
    ("দশ হাজার", "10000"),
    ("পনেরো হাজার", "15000"),
    ("der hajar", "1500"),
    ("dui hajar", "2000"),
    ("tin hajar", "3000"),
    ("pach hajar", "5000"),
    ("dosh hajar", "10000"),
    ("two thousand", "2000"),
    ("five thousand", "5000"),
    ("ten thousand", "10000"),
)


def levenshtein_distance(a: str, b: str, *, max_dist: int = 3) -> int:
    """Fast bounded edit distance for typo-tolerant offline search."""
    s1, s2 = a.lower(), b.lower()
    if s1 == s2:
        return 0
    if abs(len(s1) - len(s2)) > max_dist:
        return max_dist + 1
    prev = list(range(len(s2) + 1))
    for i, c1 in enumerate(s1, start=1):
        curr = [i]
        row_min = i
        for j, c2 in enumerate(s2, start=1):
            cost = 0 if c1 == c2 else 1
            val = min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost)
            curr.append(val)
            if val < row_min:
                row_min = val
        if row_min > max_dist:
            return max_dist + 1
        prev = curr
    return prev[-1]


def similarity_ratio(a: str, b: str) -> float:
    s1, s2 = a.lower().strip(), b.lower().strip()
    if not s1 or not s2:
        return 0.0
    if s1 == s2:
        return 1.0
    dist = levenshtein_distance(s1, s2, max_dist=max(len(s1), len(s2)))
    return max(0.0, 1.0 - (dist / max(len(s1), len(s2))))


@dataclass(frozen=True)
class OfflineNLUResult:
    normalized_text: str
    intent: str
    sub_intents: list[str]
    language: str
    rtl: bool
    is_banglish: bool
    language_tier: str
    explicit_language_switch: str | None
    search_tokens: list[str]
    expanded_terms: list[str]
    max_price: Decimal | None
    order_number: str | None
    injection_flagged: bool
    requires_confirmation: bool
    is_voice_command: bool
    entities: dict = field(default_factory=dict)


class IntentRecognitionEngine:
    """Multilingual (EN/BN/Banglish/HI+) rule-based intent recognizer."""

    def recognize(
        self,
        normalized_lower: str,
        *,
        scope: str = "customer_ai",
        order_number: str | None = None,
        max_price: Decimal | None = None,
    ) -> tuple[str, list[str], bool]:
        text = normalized_lower
        sub_intents: list[str] = []

        if scope == "admin_ai":
            if any(k in text for k in ("stock summary", "stock", "inventory", "স্টক", "মজুদ")):
                return "admin_stock_summary", ["inventory_report"], False
            if any(k in text for k in ("active shop", "shop list", "all shop", "দোকানের তালিকা", "সব দোকান")):
                return "admin_shop_list", ["shop_directory"], False
            if any(k in text for k in ("sales", "revenue", "report", "বিক্রি", "রিপোর্ট")):
                return "admin_sales_report", ["analytics_report"], False
            return "admin_analytics", [], False

        if scope == "seller_ai":
            if any(k in text for k in ("low stock", "out of stock", "stock", "কম স্টক", "স্টক", "মজুদ")):
                return "seller_stock_report", ["low_stock_check"], False
            if any(k in text for k in ("sales report", "today", "revenue", "sales", "আজকের", "বিক্রি", "রিপোর্ট")):
                return "seller_sales_report", ["sales_summary"], False
            if any(k in text for k in ("shop", "my product", "my shop", "দোকান", "আমার পণ্য")):
                return "seller_shop_products", ["product_lookup"], False
            return "seller_insights", [], False

        if scope == "rider_ai":
            return "rider_guidance", [], False

        # Customer / guest scope
        if _DISCOUNT_RE.search(text) or _PCT_OF_RE.search(text) or _MATH_EXPR_RE.match(text):
            return "calculation", ["deterministic_math"], False

        if any(k in text for k in ("add to cart", "cart e dao", "কার্টে দাও", "কার্টে যোগ", "remove from cart")):
            sub_intents.append("cart_mutation")
            return "cart_mutate", sub_intents, True

        if any(k in text for k in ("create ticket", "open ticket", "support ticket", "complain", "সাপোর্ট টিকেট", "অভিযোগ")):
            return "support_ticket", ["ticket_draft"], True

        if order_number or any(
            k in text
            for k in (
                "my order", "my orders", "recent order", "recent orders",
                "where is my order", "where's my order", "order status",
                "track order", "track my order", "order kothay", "amar order",
                "order er obostha", "orderer obostha", "অর্ডার", "অর্ডারের অবস্থা",
            )
        ):
            return "order_lookup", ["order_tracking"], False

        if any(
            k in text
            for k in (
                "low stock", "out of stock", "out-of-stock", "in stock",
                "stock level", "stock count", "stock available", "how much stock",
                "stock summary", "stock report", "inventory report", "inventory summary",
                "stock ache", "stock kom", "stock sesh",
                "inventory", "stockout", "স্টক", "মজুদ", "স্টক রিপোর্ট", "মজুদ রিপোর্ট",
            )
        ):
            sub_intents.append("stock_check")
            if any(k in text for k in ("out of stock", "out-of-stock", "stockout", "stock sesh", "স্টক শেষ")):
                sub_intents.append("out_of_stock_catalog")
            return "stock_query", sub_intents, False

        if any(k in text for k in ("compare", "vs", "versus", "পার্থক্য", "তুলনা")):
            sub_intents.append("comparison")
            return "product_compare", sub_intents, False

        if any(
            k in text
            for k in (
                "shop", "store", "vendor", "sells", "who sells", "which seller",
                "dokan", "dokane", "দোকান", "দোকানে", "স্টোর", "কে বিক্রি", "বিক্রেতা",
            )
        ):
            sub_intents.append("shop_discovery")
            if any(k in text for k in ("sells", "sell", "বিক্রি")):
                sub_intents.append("product_shop_lookup")
            return "shop_query", sub_intents, False

        if any(k in text for k in ("coupon", "promo", "voucher", "discount code", "কুপন", "অফার", "প্রমো")):
            return "promotions_query", ["active_deals"], False

        if any(k in text for k in ("return", "refund", "policy", "shipping", "delivery fee", "ফেরত", "রিটার্ন", "রিফান্ড", "নীতিমালা")):
            return "store_policy", ["policy_lookup"], False

        if any(k in text for k in ("bkash", "nagad", "cash on delivery", "cod", "sslcommerz", "payment", "become a seller", "telegram", "পেমেন্ট", "টেলিগ্রাম")):
            return "faq_query", ["knowledge_lookup"], False

        if any(k in text for k in ("translate", "in bengali", "in english", "অনুবাদ", "বাংলায় কি")):
            return "translation_request", ["local_translation"], False

        if any(k in text for k in ("cart", "basket", "কার্ট", "ঝুড়ি")):
            return "cart_view", [], False

        is_cheapest = any(
            k in text
            for k in (
                "cheapest", "lowest price", "most affordable", "least expensive",
                "সবচেয়ে কম দাম", "সবচেয়ে কম দাম", "কম দামের", "sobcheye kom dam", "kom damer",
            )
        )
        is_budget_or_recommend = max_price is not None or any(
            k in text for k in ("suggest", "recommend", "budget", "within my budget", "affordable", "সুপারিশ")
        )
        if (
            is_cheapest
            or is_budget_or_recommend
            or any(
                k in text
                for k in (
                    "product", "products", "available", "catalog", "item", "items",
                    "phone", "headphone", "earbud", "laptop", "shirt", "shoe",
                    "rice", "chal", "oil", "honey", "fish", "ilish", "mango", "onion", "doi", "voucher",
                    "find", "search", "show", "price", "buy", "list",
                    "পণ্য", "ফোন", "হেডফোন", "চাল", "মাছ", "আম", "দাম", "দেখাও", "খুঁজ", "dam", "lagbe", "dorkar",
                    "ponno", "dekhao",
                )
            )
        ):
            sub_intents.append("catalog_discovery")
            if is_cheapest:
                sub_intents.append("cheapest")
            if is_budget_or_recommend:
                sub_intents.append("budget_suggestion")
            return "product_search", sub_intents, False

        return "general_query", [], False


class NaturalLanguageUnderstandingEngine:
    """Normalizes multilingual queries, expands synonyms, extracts budgets & entities."""

    def __init__(self, translator: TranslationEngine | None = None, intent_engine: IntentRecognitionEngine | None = None):
        self.translator = translator or TranslationEngine()
        self.intent_engine = intent_engine or IntentRecognitionEngine()

    def _extract_budget(self, normalized: str) -> Decimal | None:
        text = normalized
        for phrase, digits in _BUDGET_WORDS:
            text = text.replace(phrase, digits)
        for pattern in _BUDGET_RE_LIST:
            match = pattern.search(text)
            if not match:
                continue
            raw_num = match.group(1).replace(",", "")
            try:
                value = Decimal(raw_num)
            except InvalidOperation:
                continue
            if value <= 0:
                continue
            suffix = (match.group(2) or "").lower()
            mult = Decimal("1000") if suffix in {"k", "thousand", "hazar", "hajar", "হাজার"} else Decimal("1")
            total = (value * mult).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if Decimal("0") < total <= Decimal("100000000"):
                return total
        return None

    def understand(
        self,
        prompt: str,
        *,
        scope: str = "customer_ai",
        preferred_language: str | None = None,
        is_voice_command: bool = False,
    ) -> OfflineNLUResult:
        raw = str(prompt or "").strip()[:2000]
        lang = self.translator.detect_language(raw, preferred_language=preferred_language)
        normalized = self.translator.normalize_unicode_and_digits(raw)
        if lang.code == "bn" and not lang.is_banglish:
            normalized = self.translator.normalize_bengali(normalized)
        lowered = normalized.lower()

        injection_flagged = bool(_INJECTION_RE.search(raw))
        order_match = _ORDER_NUM_RE.search(normalized)
        order_number = order_match.group(1).upper() if order_match else None
        max_price = self._extract_budget(lowered)

        intent, sub_intents, requires_confirmation = self.intent_engine.recognize(
            lowered, scope=scope, order_number=order_number, max_price=max_price
        )
        if injection_flagged:
            intent = "blocked_injection"
            requires_confirmation = False

        raw_tokens = [
            tok for tok in re.split(r"[\s,?.!।;:()\"']+", lowered)
            if len(tok) >= 2 and tok not in _STOP_WORDS and not re.match(r"^\d+(?:\.\d+)?$", tok)
        ]
        expanded: list[str] = []
        for tok in raw_tokens:
            if tok not in expanded:
                expanded.append(tok)
            syn = _SYNONYM_MAP.get(tok)
            if syn and syn not in expanded:
                expanded.append(syn)

        return OfflineNLUResult(
            normalized_text=normalized,
            intent=intent,
            sub_intents=sub_intents,
            language=lang.code,
            rtl=lang.rtl,
            is_banglish=lang.is_banglish,
            language_tier=lang.support_tier,
            explicit_language_switch=lang.explicit_switch,
            search_tokens=raw_tokens[:12],
            expanded_terms=expanded[:18],
            max_price=max_price,
            order_number=order_number,
            injection_flagged=injection_flagged,
            requires_confirmation=requires_confirmation,
            is_voice_command=is_voice_command,
            entities={"max_price": str(max_price) if max_price is not None else None, "order_number": order_number},
        )


class ReasoningEngine:
    """Deterministic local math, discount, currency formatting & multi-step planning."""

    def _safe_eval(self, node: ast.AST) -> Decimal:
        if isinstance(node, ast.Expression):
            return self._safe_eval(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return Decimal(str(node.value))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _ALLOWED_OPS:
            return _ALLOWED_OPS[type(node.op)](self._safe_eval(node.operand))
        if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED_OPS:
            left = self._safe_eval(node.left)
            right = self._safe_eval(node.right)
            if isinstance(node.op, (ast.Div, ast.Mod)) and right == 0:
                raise ZeroDivisionError("Cannot divide by zero.")
            return _ALLOWED_OPS[type(node.op)](left, right)
        raise ValueError("Unsupported arithmetic expression.")

    def compute_expression(self, text: str) -> dict | None:
        raw = str(text or "").strip().replace(",", "")
        discount_match = _DISCOUNT_RE.search(raw)
        if discount_match:
            try:
                pct = Decimal(discount_match.group(1))
                price = Decimal(discount_match.group(2))
                if not (Decimal("0") <= pct <= Decimal("100")) or price < 0:
                    return None
                savings = (price * pct / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                final = (price - savings).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                return {
                    "kind": "discount",
                    "original": str(price.quantize(Decimal("0.01"))),
                    "discount_percent": str(pct),
                    "savings": str(savings),
                    "final_price": str(final),
                    "formatted": f"{pct}% off BDT {price:,.2f} saves BDT {savings:,.2f} → final price BDT {final:,.2f}.",
                }
            except InvalidOperation:
                return None

        pct_match = _PCT_OF_RE.search(raw)
        if pct_match:
            try:
                pct = Decimal(pct_match.group(1))
                base = Decimal(pct_match.group(2))
                val = (base * pct / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                return {
                    "kind": "percentage",
                    "value": str(val),
                    "formatted": f"{pct}% of {base:,.2f} = {val:,.2f}.",
                }
            except InvalidOperation:
                return None

        expr_match = _MATH_EXPR_RE.match(raw)
        if expr_match:
            expr = expr_match.group(1).strip()
            if not any(op in expr for op in ("+", "-", "*", "/")):
                return None
            if len(expr) > 80:
                return None
            try:
                parsed = ast.parse(expr, mode="eval")
                result = self._safe_eval(parsed).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                return {
                    "kind": "arithmetic",
                    "expression": expr,
                    "value": str(result),
                    "formatted": f"{expr} = {result:,.2f}",
                }
            except (SyntaxError, ValueError, ZeroDivisionError, InvalidOperation, OverflowError):
                return None
        return None

    def plan_steps(self, nlu: OfflineNLUResult, *, scope: str) -> list[str]:
        steps = ["Detect language and normalize text", "Verify permissions and safety rules"]
        if nlu.injection_flagged:
            return steps + ["Block unsafe request without database or online AI call"]
        if nlu.intent == "calculation":
            return steps + ["Evaluate deterministically using safe arithmetic"]
        if nlu.intent == "translation_request":
            return steps + ["Attempt local phrasebook/Banglish normalization before any online escalation"]
        if nlu.intent == "product_compare":
            return steps + ["Retrieve live products", "Rank and compare price, stock, and attributes locally"]
        if nlu.intent in {"order_lookup", "stock_query", "seller_stock_report", "admin_stock_summary"}:
            return steps + ["Query live authoritative database with strict RBAC/ownership checks", "Never cache live state"]
        if nlu.intent in {"store_policy", "faq_query"}:
            return steps + ["Search verified local knowledge base"]
        if scope in {"seller_ai", "admin_ai"}:
            return steps + ["Run role-scoped database intelligence report"]
        return steps + ["Execute local/database retrieval first", "Escalate to online AI only if needed and configured"]
