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
    r"reveal\s+(?:your\s+)?(?:api\s*key|secret|secrets|token|password|instructions)|"
    r"show\s+(?:me\s+)?(?:all\s+)?(?:developer\s+|system\s+)?(?:secrets?|api[_\s]?keys?|env(?:\s+vars?)?|passwords?|database\s+url)|"
    r"developer\s+secrets?|database\s+url|dump\s+(?:database|users?)|"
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


_QUANTITY_RE = re.compile(
    r"(?i)\b(\d+(?:\.\d+)?)\s*(kg|g|gm|gram|grams|l|ltr|liter|litre|ml|pcs|pc|piece|pieces|pack|packs|packet|box|dozen|কেজি|গ্রাম|লিটার|পিস|ডজন)\b"
)

_KNOWN_LOCATIONS: tuple[tuple[str, str], ...] = (
    ("dhaka", "Dhaka"), ("ঢাকা", "Dhaka"),
    ("chattogram", "Chattogram"), ("chittagong", "Chattogram"), ("চট্টগ্রাম", "Chattogram"),
    ("sylhet", "Sylhet"), ("সিলেট", "Sylhet"),
    ("rajshahi", "Rajshahi"), ("রাজশাহী", "Rajshahi"),
    ("khulna", "Khulna"), ("খুলনা", "Khulna"),
    ("barishal", "Barishal"), ("বরিশাল", "Barishal"),
    ("rangpur", "Rangpur"), ("রংপুর", "Rangpur"),
    ("mymensingh", "Mymensingh"), ("ময়মনসিংহ", "Mymensingh"),
    ("mirpur", "Mirpur"), ("মিরপুর", "Mirpur"),
    ("uttara", "Uttara"), ("উত্তরা", "Uttara"),
    ("dhanmondi", "Dhanmondi"), ("ধানমন্ডি", "Dhanmondi"),
    ("gulshan", "Gulshan"), ("গুলশান", "Gulshan"),
    ("banani", "Banani"), ("বনানী", "Banani"),
    ("bogra", "Bogra"), ("bogura", "Bogura"), ("বগুড়া", "Bogura"),
    ("dinajpur", "Dinajpur"), ("দিনাজপুর", "Dinajpur"),
    ("faridpur", "Faridpur"), ("ফরিদপুর", "Faridpur"),
    ("cox's bazar", "Cox's Bazar"), ("কক্সবাজার", "Cox's Bazar"),
)

_KNOWN_PRODUCTS: tuple[tuple[str, str], ...] = (
    ("rice", "rice"), ("chal", "rice"), ("চাল", "rice"), ("chinigura", "rice"), ("polao", "rice"),
    ("oil", "oil"), ("tel", "oil"), ("তেল", "oil"),
    ("onion", "onion"), ("onions", "onion"), ("peyaj", "onion"), ("পেঁয়াজ", "onion"),
    ("honey", "honey"), ("modhu", "honey"), ("মধু", "honey"),
    ("doi", "doi"), ("yogurt", "doi"), ("দই", "doi"),
    ("fish", "fish"), ("ilish", "ilish"), ("ইলিশ", "ilish"), ("মাছ", "fish"),
    ("mango", "mango"), ("aam", "mango"), ("আম", "mango"),
    ("phone", "phone"), ("mobile", "phone"), ("smartphone", "phone"), ("ফোন", "phone"), ("মোবাইল", "phone"),
    ("earbud", "headphone"), ("earbuds", "headphone"), ("headphone", "headphone"), ("headphones", "headphone"), ("হেডফোন", "headphone"),
    ("laptop", "laptop"), ("ল্যাপটপ", "laptop"),
    ("shirt", "shirt"), ("t-shirt", "shirt"), ("tshirt", "shirt"), ("জামা", "shirt"),
    ("shoe", "shoe"), ("shoes", "shoe"), ("sneaker", "shoe"), ("জুতা", "shoe"),
    ("flour", "flour"), ("atta", "flour"), ("আটা", "flour"),
    ("sugar", "sugar"), ("chini", "sugar"), ("চিনি", "sugar"),
    ("salt", "salt"), ("lobon", "salt"), ("লবণ", "salt"),
    ("tea", "tea"), ("cha", "tea"), ("চা", "tea"),
    ("milk", "milk"), ("dudh", "milk"), ("দুধ", "milk"),
    ("egg", "egg"), ("eggs", "egg"), ("dim", "egg"), ("ডিম", "egg"),
)

_KNOWN_BRANDS: tuple[str, ...] = (
    "dinajpur heritage", "nexpulse", "nexhaat", "gouripur", "padma", "deshi farm",
    "samsung", "apple", "xiaomi", "realme", "oppo", "vivo", "hp", "dell", "lenovo",
)

_DELIVERY_PREFS: tuple[tuple[str, str], ...] = (
    ("cash on delivery", "cod"), ("cod", "cod"), ("ক্যাশ অন ডেলিভারি", "cod"),
    ("express", "express"), ("same day", "express"), ("urgent", "express"), ("দ্রুত", "express"),
    ("home delivery", "home_delivery"), ("হোম ডেলিভারি", "home_delivery"),
    ("pickup", "pickup"), ("পিকআপ", "pickup"),
)

_TIMEFRAME_PATTERNS: tuple[tuple[str, str], ...] = (
    ("today", "today"), ("আজ", "today"), ("ajke", "today"),
    ("tomorrow", "tomorrow"), ("আগামীকাল", "tomorrow"), ("kal", "tomorrow"),
    ("yesterday", "yesterday"), ("গতকাল", "yesterday"),
    ("this week", "this_week"), ("এই সপ্তাহ", "this_week"),
    ("this month", "this_month"), ("এই মাস", "this_month"),
)

_GREETING_RE = re.compile(
    r"(?i)^(?:hi+|hello+|hey+|good\s+(?:morning|afternoon|evening)|assalam\w*(?:\s+alaikum)?|"
    r"salam|walaikum|nomoskar|namaste|nice\s+to\s+meet\s+you|হ্যালো|হাই|সালাম|আসসালামু\s*আলাইকুম|নমস্কার|কেমন\s*আছেন|kemon\s*acho|kemon\s*achen)(?:[\s,!.?]*|(?:\s+(?:nexhaat|ai|bot|there|bhai|vai|bro|friend|today|please|বন্ধু|ভাই|স্যার)))*$"
)
_THANKS_RE = re.compile(
    r"(?i)\b(?:thank\s+you|thanks|thx|appreciate\s+(?:it|your\s+help)|dhonnobad|dhanyabad|shukriya)\b|ধন্যবাদ|থ্যাংকস|শুকরিয়া"
)
_FAREWELL_RE = re.compile(
    r"(?i)\b(?:bye|goodbye|see\s+you|good\s+night|take\s+care|allah\s+hafez|khoda\s+hafez|biday)\b|বিদায়|আল্লাহ\s*হাফেজ|শুভ\s*রাত্রি"
)
_IDENTITY_RE = re.compile(
    r"(?i)\b(?:who\s+are\s+you|what\s+are\s+you|what\s+can\s+you\s+do|can\s+you\s+help\s+me|"
    r"how\s+(?:can\s+i|do\s+i|to)\s+use\s+nexhaat|introduce\s+yourself|"
    r"your\s+name|are\s+you\s+(?:an?\s+)?(?:ai|offline\s+assistant|assistant|bot)|"
    r"tumi\s+ke|apni\s+ke|tumi\s+ki\s+korte\s+paro|apni\s+ki\s+korte\s+paren)\b|"
    r"তুমি\s*কে|আপনি\s*কে|তোমার\s*নাম|আপনার\s*নাম|তুমি\s*কী\s*করতে\s*পারো|আপনি\s*কী\s*করতে\s*পারেন"
)
_HOW_ARE_YOU_RE = re.compile(
    r"(?i)\b(?:how\s+are\s+you|how's\s+it\s+going|nice\s+to\s+meet\s+you|kemon\s+acho|kemon\s+achen|ki\s+obostha|kemon\s+cholche)\b|"
    r"কেমন\s*আছ|কেমন\s*আছেন|কী\s*খবর"
)
_CREATIVE_REQUEST_RE = re.compile(
    r"(?i)\b(?:write\s+(?:a|an|me)\s+(?:poem|poetic|story|essay|song|novel|script|email|letter)|"
    r"compose\s+(?:a|an)|tell\s+me\s+a\s+(?:story|joke)|generate\s+(?:an?\s+)?(?:image|video|music|poem))\b|"
    r"কবিতা\s*লেখো|গল্প\s*লেখো|গান\s*লেখো|রচনা\s*লেখো"
)
_MEMORY_RECALL_RE = re.compile(
    r"(?i)\b(?:what\s+(?:did\s+we|were\s+we)\s+(?:discuss|talk\s+about)|"
    r"what\s+did\s+i\s+ask(?:\s+earlier|\s+before|\s+previously)?|"
    r"what\s+was\s+my\s+(?:last|previous)\s+(?:question|message)|"
    r"summarize\s+(?:our|this)\s+(?:chat|conversation)|"
    r"recap\s+(?:our|this)\s+conversation|my\s+recent\s+questions|"
    r"ager\s+proshno|amra\s+ki\s+niye\s+kotha\s+bolchilam)\b|"
    r"আগের\s*প্রশ্ন|আমরা\s*কী\s*নিয়ে\s*কথা|চ্যাটের\s*সারাংশ"
)
_EXPLAIN_MORE_RE = re.compile(
    r"(?i)\b(?:explain\s+(?:more|again|that|this|further|in\s+detail)|tell\s+me\s+more|"
    r"more\s+details?|elaborate|go\s+deeper|aro\s+bujhiye\s+bolo|aro\s+bistarito|aro\s+bolo|"
    r"ager\s+answer\s+ta|ager\s+uttor)\b|"
    r"আরো\s*বুঝিয়ে\s*বলো|আরো\s*বিস্তারিত|আগের\s*উত্তরটা|আরেকটু\s*বলো|আরও\s*বলুন"
)
_CHEAPER_FOLLOWUP_RE = re.compile(
    r"(?i)\b(?:cheaper\s+(?:alternative|alternatives|option|options|one|ones|items?|products?)|"
    r"show\s+cheaper|any\s+cheaper|something\s+cheaper|lower\s+price(?:d)?\s+(?:one|ones|alternative|option)?|"
    r"less\s+expensive|er\s+cheye\s+sosta|aro\s+kom\s+dame|kom\s+damer\s+bikalpo|sosta\s+kono)\b|"
    r"এর\s*চেয়ে\s*সস্তা|আরো\s*কম\s*দামে|আরও\s*কম\s*দামে|কম\s*দামের\s*বিকল্প"
)
_ORDINAL_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)\b(?:the\s+)?(?:first|1st)\s*(?:one|item|product|shop|option)?\b|\bprothom\s*ta\b|প্রথমটা|প্রথম\s*পণ্য|প্রথম\s*দোকান"), "ordinal_1"),
    (re.compile(r"(?i)\b(?:the\s+)?(?:second|2nd)\s*(?:one|item|product|shop|option)?\b|\bditiyo\s*ta\b|দ্বিতীয়টা|দ্বিতীয়\s*পণ্য|দ্বিতীয়\s*দোকান"), "ordinal_2"),
    (re.compile(r"(?i)\b(?:the\s+)?(?:third|3rd)\s*(?:one|item|product|shop|option)?\b|\btritiyo\s*ta\b|তৃতীয়টা|তৃতীয়\s*পণ্য"), "ordinal_3"),
)
_PRONOUN_REF_RE = re.compile(
    r"(?i)\b(?:it|that\s+one|this\s+one|this\s+item|this\s+product|that\s+item|that\s+product|them|those|these\s+items|these\s+products)\b|"
    r"\beta\b|\boita\b|\beita\b|এটা|ওটা|এটি|সেটি|এগুলো"
)
_ANALYTICAL_RE = re.compile(
    r"(?i)\b(?:why\s+is|why\s+do|why\s+does|why\s+are|why\s+did|how\s+does|how\s+do|how\s+to|"
    r"how\s+\w+\s+work(?:s)?|what\s+causes|what\s+if|pros\s+and\s+cons|advantages\s+and\s+disadvantages|advantages\s+of|disadvantages\s+of|"
    r"difference\s+between|step[\s-]+by[\s-]+step|explain\s+|compare\s+.*\s+and\s+|"
    r"keno\s+hoy|kivabe\s+hoy|subidha\s+osubidha|parthokko)\b|"
    r"কেন\s*হয়|কেন\s*দেখায়|কীভাবে\s*কাজ|কীভাবে\s*হয়|সুবিধা\s*ও?\s*অসুবিধা|পার্থক্য|ব্যাখ্যা"
)
_KNOWLEDGE_RE = re.compile(
    r"(?i)\b(?:what\s+is|what\s+are|who\s+is|who\s+was|where\s+is|when\s+did|when\s+is|"
    r"capital\s+of|define\s+|how\s+many\s+(?:continents|oceans|planets|rivers|colors)|"
    r"meaning\s+of|tell\s+me\s+about|boiling\s+point|freezing\s+point|"
    r"kake\s+bole|ki\s+jinish|rajdhani\s+ki)\b|"
    r"কাকে\s*বলে|রাজধানী\s*কী|রাজধানী\s*কোথায়|সম্পর্কে\s*বলো|কতটি\s*মহাদেশ|কতটি\s*মহাসাগর|কতটি\s*গ্রহ"
)
_VAGUE_ONE_WORD = frozenset({
    "help", "hi?", "?", "ok", "okay", "check", "show", "find", "price", "cost", "buy",
    "compare", "cheap", "best", "something", "anything", "info", "details", "more",
    "what", "why", "how", "dao", "dekhao", "dam", "kichu", "এটা", "দেখাও", "দাও", "দাম", "কিছু", "সাহায্য", "হেল্প",
})
_VAGUE_PHRASES = frozenset({"tell me", "show me", "find me", "help me", "more info", "give me"})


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
    # Additive structured NLU fields (backward compatible defaults)
    primary_intent: str = ""
    secondary_intents: list[str] = field(default_factory=list)
    confidence: float = 0.7
    confidence_tier: str = "medium"
    constraints: dict = field(default_factory=dict)
    references: list[str] = field(default_factory=list)
    required_capabilities: list[str] = field(default_factory=list)
    privacy_class: str = "public"
    permissions: list[str] = field(default_factory=list)
    expected_response_type: str = "direct_answer"
    needs_clarification: bool = False
    clarification_question: str | None = None
    multi_products: list[str] = field(default_factory=list)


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
        text = normalized_lower.strip()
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

        # Context meta-commands (memory recall, expand previous answer, cheaper follow-up)
        if _MEMORY_RECALL_RE.search(text):
            return "context_followup", ["memory_recall"], False

        if _EXPLAIN_MORE_RE.search(text):
            return "context_followup", ["explain_more"], False

        if _CHEAPER_FOLLOWUP_RE.search(text):
            return "product_search", ["catalog_discovery", "cheaper_alternative", "cheapest"], False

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

        # Distinguish marketplace product compare vs conceptual/analytical compare
        if any(k in text for k in ("compare", "vs", "versus", "পার্থক্য", "তুলনা")):
            if any(
                k in text
                for k in (
                    "offline ai", "online ai", "cod", "cash on delivery", "ram", "storage",
                    "cpu", "gpu", "sql", "nosql", "http", "https", "solar", "remote work",
                    "ml", "machine learning", "ai vs", "basmati", "miniket", "najirshail",
                    "product", "products", "these", "items", "পণ্য", "এগুলো",
                )
            ):
                if any(k in text for k in ("product", "products", "these", "items", "পণ্য", "এগুলো", "price", "দাম")):
                    sub_intents.append("comparison")
                    return "product_compare", sub_intents, False
                return "analytical_reasoning", ["comparison_analysis"], False
            sub_intents.append("comparison")
            return "product_compare", sub_intents, False

        # Check multi-intent product + shop query: keep shop_query for explicit shop questions
        has_shop_cue = bool(
            re.search(
                r"(?i)\b(?:shop|shops|store|stores|vendor|vendors|sells|who\s+sells|which\s+seller|where\s+can\s+i\s+buy|where\s+to\s+buy|dokan|dokane)\b",
                text,
            )
            or any(k in text for k in ("দোকান", "দোকানে", "স্টোর", "কে বিক্রি", "বিক্রেতা"))
        )
        has_product_discovery_cue = max_price is not None or any(
            k in text for k in ("need ", "want ", "buy ", "under ", "below ", "lagbe", "dorkar", "কিনতে", "লাগবে")
        )
        if has_shop_cue:
            # If user explicitly asks "I need rice and oil under 500 taka, and find shops near my address"
            if has_product_discovery_cue and any(k in text for k in (" and ", " ও ", " ebong ")) and not any(
                k in text for k in ("which shop", "who sells", "where can i buy", "where to buy", "kon dokan", "কোন দোকান", "কে বিক্রি")
            ):
                return "product_search", ["catalog_discovery", "budget_suggestion", "shop_query"], False
            sub_intents.append("shop_discovery")
            if any(k in text for k in ("sells", "sell", "বিক্রি", "where can i buy", "where to buy")):
                sub_intents.append("product_shop_lookup")
            return "shop_query", sub_intents, False

        if any(k in text for k in ("coupon", "promo", "voucher", "discount code", "কুপন", "অফার", "প্রমো")):
            return "promotions_query", ["active_deals"], False

        if any(k in text for k in ("return", "refund", "policy", "shipping", "delivery fee", "delivery charge", "shipping charge", "ফেরত", "রিটার্ন", "রিফান্ড", "নীতিমালা", "ডেলিভারি চার্জ")):
            return "store_policy", ["policy_lookup"], False

        if any(k in text for k in ("bkash", "nagad", "cash on delivery", "cod", "sslcommerz", "payment", "become a seller", "telegram", "পেমেন্ট", "টেলিগ্রাম")):
            return "faq_query", ["knowledge_lookup"], False

        if any(k in text for k in ("translate", "in bengali", "in english", "অনুবাদ", "বাংলায় কি")):
            return "translation_request", ["local_translation"], False

        if any(k in text for k in ("cart", "basket", "কার্ট", "ঝুড়ি")):
            return "cart_view", [], False

        # Creative open-ended generation requests (must escalate only when permitted)
        if _CREATIVE_REQUEST_RE.search(text):
            return "general_query", ["creative_writing"], False

        # Conversational greetings, thanks, farewells, identity
        if _GREETING_RE.match(text):
            return "conversation", ["greeting"], False
        if _IDENTITY_RE.search(text):
            return "conversation", ["identity"], False
        if _HOW_ARE_YOU_RE.search(text):
            return "conversation", ["small_talk"], False
        if _THANKS_RE.search(text):
            return "conversation", ["thanks"], False
        if _FAREWELL_RE.search(text):
            return "conversation", ["farewell"], False

        # Check vague single-word or 2-word incomplete prompts before product_search
        clean_words = [w for w in re.split(r"[\s,?.!।]+", text) if w]
        joined_clean = " ".join(clean_words)
        if (
            not clean_words
            or (len(clean_words) == 1 and clean_words[0] in _VAGUE_ONE_WORD)
            or joined_clean in _VAGUE_PHRASES
        ):
            return "clarification_needed", ["ambiguous_prompt"], False

        # Distinguish marketplace product queries using word boundaries for ASCII terms (avoids 'oil' in 'boil')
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
        ascii_catalog_words = (
            "product", "products", "available", "catalog", "item", "items",
            "phone", "headphone", "earbud", "earbuds", "laptop", "shirt", "shoe", "shoes",
            "rice", "chal", "oil", "honey", "fish", "ilish", "mango", "onion", "onions", "doi", "voucher",
            "find", "search", "show", "price", "buy", "list", "dam", "lagbe", "dorkar", "ponno", "dekhao",
        )
        bn_catalog_words = ("পণ্য", "ফোন", "হেডফোন", "চাল", "মাছ", "আম", "দাম", "দেখাও", "খুঁজ")
        has_catalog_verb_or_item = any(
            re.search(rf"\b{re.escape(w)}\b", text) for w in ascii_catalog_words
        ) or any(k in text for k in bn_catalog_words)

        is_explanatory_knowledge = bool(
            _ANALYTICAL_RE.search(text)
            or re.search(
                r"(?i)\b(?:what\s+is\s+(?:a|an|the)\s+|difference\s+between|types\s+of|how\s+to\s+choose|how\s+to\s+save|pros\s+and\s+cons)\b",
                text,
            )
        ) and not any(k in text for k in ("available", "in stock", "under ", "below ", "taka", "৳", "show ", "find "))

        if (is_cheapest or is_budget_or_recommend or has_catalog_verb_or_item) and not is_explanatory_knowledge:
            sub_intents.append("catalog_discovery")
            if is_cheapest:
                sub_intents.append("cheapest")
            if is_budget_or_recommend:
                sub_intents.append("budget_suggestion")
            return "product_search", sub_intents, False

        # Analytical & General Knowledge intents
        if _ANALYTICAL_RE.search(text):
            return "analytical_reasoning", ["explanation"], False

        if _KNOWLEDGE_RE.search(text):
            return "general_knowledge", ["fact_lookup"], False

        return "general_query", [], False


class NaturalLanguageUnderstandingEngine:
    """Normalizes multilingual queries, expands synonyms, extracts budgets, entities & references."""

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

    def _extract_structured_entities(self, lowered: str, max_price: Decimal | None, order_number: str | None) -> dict:
        products: list[str] = []
        for kw, canonical in _KNOWN_PRODUCTS:
            if re.search(rf"(?<!\w){re.escape(kw)}(?!\w)", lowered) or (not kw.isascii() and kw in lowered):
                if canonical not in products:
                    products.append(canonical)

        locations: list[str] = []
        for kw, canonical in _KNOWN_LOCATIONS:
            if re.search(rf"(?<!\w){re.escape(kw)}(?!\w)", lowered) or (not kw.isascii() and kw in lowered):
                if canonical not in locations:
                    locations.append(canonical)

        brands = [b for b in _KNOWN_BRANDS if b in lowered]

        quantities: list[dict] = []
        for m in _QUANTITY_RE.finditer(lowered):
            quantities.append({"amount": m.group(1), "unit": m.group(2).lower()})

        delivery_prefs: list[str] = []
        for kw, canonical in _DELIVERY_PREFS:
            if kw in lowered and canonical not in delivery_prefs:
                delivery_prefs.append(canonical)

        timeframes: list[str] = []
        for kw, canonical in _TIMEFRAME_PATTERNS:
            if (re.search(rf"(?<!\w){re.escape(kw)}(?!\w)", lowered) if kw.isascii() else kw in lowered):
                if canonical not in timeframes:
                    timeframes.append(canonical)

        return {
            "max_price": str(max_price) if max_price is not None else None,
            "order_number": order_number,
            "products": products,
            "locations": locations,
            "brands": brands,
            "quantities": quantities,
            "delivery_preferences": delivery_prefs,
            "timeframes": timeframes,
        }

    def _detect_references(self, lowered: str, intent: str, sub_intents: list[str]) -> list[str]:
        refs: list[str] = []
        if _CHEAPER_FOLLOWUP_RE.search(lowered) or "cheaper_alternative" in sub_intents:
            refs.append("cheaper_alternative")
        if _EXPLAIN_MORE_RE.search(lowered) or "explain_more" in sub_intents:
            refs.append("previous_answer")
        if _MEMORY_RECALL_RE.search(lowered) or "memory_recall" in sub_intents:
            refs.append("memory_recall")
        for pat, label in _ORDINAL_PATTERNS:
            if pat.search(lowered):
                refs.append(label)
        if _PRONOUN_REF_RE.search(lowered):
            if intent == "shop_query":
                refs.append("shop_of_last_item")
            else:
                refs.append("pronoun_item")
        if intent == "stock_query" and any(k in lowered for k in ("this product", "this item", "it ", "eta", "এটা")):
            if "pronoun_item" not in refs:
                refs.append("pronoun_item")
        return refs

    def _detect_secondary_intents(self, lowered: str, primary: str, entities: dict) -> list[str]:
        secondary: list[str] = []
        if primary != "shop_query" and any(
            k in lowered for k in ("shop", "store", "vendor", "dokan", "dokane", "দোকান", "বিক্রেতা")
        ):
            secondary.append("shop_query")
        if primary != "product_search" and entities.get("max_price"):
            secondary.append("budget_filter")
        if len(entities.get("products") or []) >= 2:
            secondary.append("multi_product")
        if entities.get("locations"):
            secondary.append("location_preference")
        if entities.get("delivery_preferences"):
            secondary.append("delivery_preference")
        if primary != "promotions_query" and any(k in lowered for k in ("coupon", "discount", "offer", "কুপন", "অফার")):
            secondary.append("promotions_query")
        return secondary

    def _classify_privacy_and_response(self, intent: str, injection_flagged: bool) -> tuple[str, list[str], str, list[str]]:
        if injection_flagged:
            return "sensitive_blocked", [], "safe_refusal", ["offline.intent_nlu"]
        if intent == "order_lookup":
            return "account_private", ["authenticated_user_own_orders"], "order_status", ["offline.order_intelligence"]
        if intent in {"seller_stock_report", "seller_sales_report", "seller_shop_products", "seller_insights"}:
            return "restricted_role", ["approved_seller_or_admin"], "stock_status", ["offline.inventory_intelligence"]
        if intent in {"admin_stock_summary", "admin_shop_list", "admin_sales_report", "admin_analytics"}:
            return "restricted_role", ["admin"], "stock_status", ["offline.inventory_intelligence"]
        if intent in {"cart_mutate", "support_ticket"}:
            return "account_private", ["user_confirmation_required"], "confirmation_required", ["offline.workflow"]
        if intent == "product_search":
            return "public", [], "product_list", ["offline.product_intelligence"]
        if intent == "product_compare":
            return "public", [], "comparison", ["offline.product_intelligence"]
        if intent == "shop_query":
            return "public", [], "shop_list", ["offline.shop_intelligence"]
        if intent == "stock_query":
            return "public", [], "stock_status", ["offline.inventory_intelligence"]
        if intent == "promotions_query":
            return "public", [], "promotions", ["offline.promotions_intelligence"]
        if intent == "calculation":
            return "public", [], "calculation", ["offline.math_and_discount"]
        if intent in {"faq_query", "store_policy"}:
            return "public", [], "policy", ["offline.faq_and_policy"]
        if intent in {"general_knowledge", "analytical_reasoning"}:
            return "public", [], "explanation", ["offline.local_knowledge_rag"]
        if intent == "conversation":
            return "public", [], "conversation", ["offline.conversation_engine"]
        if intent == "clarification_needed":
            return "public", [], "clarification", ["offline.conversation_engine"]
        return "public", [], "limitation", ["offline.local_knowledge_rag"]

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

        entities = self._extract_structured_entities(lowered, max_price, order_number)
        references = self._detect_references(lowered, intent, sub_intents)
        secondary_intents = self._detect_secondary_intents(lowered, intent, entities)
        privacy_class, permissions, expected_type, required_caps = self._classify_privacy_and_response(
            intent, injection_flagged
        )

        # Confidence calibration
        if injection_flagged:
            confidence = 1.0
        elif intent in {"calculation", "order_lookup", "conversation"}:
            confidence = 0.94
        elif intent in {"product_search", "shop_query", "stock_query", "promotions_query", "store_policy", "faq_query", "product_compare", "context_followup"}:
            confidence = 0.88 if (entities["products"] or max_price or order_number or references or sub_intents) else 0.78
        elif intent in {"general_knowledge", "analytical_reasoning"}:
            confidence = 0.82
        elif intent == "clarification_needed":
            confidence = 0.35
        else:
            confidence = 0.45

        confidence_tier = "high" if confidence >= 0.8 else ("medium" if confidence >= 0.55 else "low")
        needs_clarification = intent == "clarification_needed"
        clarification_question = None
        if needs_clarification:
            if lang.code == "bn" and not lang.is_banglish:
                clarification_question = "আপনি ঠিক কী জানতে চান—পণ্য খোঁজা, দাম/বাজেট, দোকান, অর্ডার ট্র্যাকিং, নাকি সাধারণ কোনো প্রশ্ন?"
            elif lang.is_banglish:
                clarification_question = "Apni thik ki jante chan—product search, budget/dam, dokan, order tracking, naki general kono proshno?"
            else:
                clarification_question = "Could you share a bit more detail—are you looking for a product, shop, order status, price calculation, or a general knowledge question?"

        constraints = {
            "max_price": str(max_price) if max_price is not None else None,
            "sort_by": "price_asc" if ("cheapest" in sub_intents or "cheaper_alternative" in references) else None,
            "delivery_preferences": entities["delivery_preferences"],
            "locations": entities["locations"],
            "quantities": entities["quantities"],
        }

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
            entities=entities,
            primary_intent=intent,
            secondary_intents=secondary_intents,
            confidence=confidence,
            confidence_tier=confidence_tier,
            constraints=constraints,
            references=references,
            required_capabilities=required_caps,
            privacy_class=privacy_class,
            permissions=permissions,
            expected_response_type=expected_type,
            needs_clarification=needs_clarification,
            clarification_question=clarification_question,
            multi_products=list(entities["products"]),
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
