"""Offline ProductIntelligenceEngine, RecommendationEngine, and LocalKnowledgeEngine.

Pure stdlib so every ranking, fuzzy search, comparison, recommendation, and
verified FAQ/policy retrieval rule can be tested directly without Flask or a paid API.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from .knowledge_base import REFERENCE_DOCUMENTS, ReferenceDocument
from .nlu import levenshtein_distance

KNOWLEDGE_VERSION = "2026-12-25.2"


@dataclass(frozen=True)
class KnowledgeDocument:
    doc_id: str
    title: str
    category: str
    keywords: tuple[str, ...]
    content_en: str
    content_bn: str
    content_banglish: str
    source: str
    updated_at: str = "2026-12-24"
    trusted: bool = True
    phrases: tuple[str, ...] = ()
    details_en: str = ""
    details_bn: str = ""
    details_banglish: str = ""
    source_type: str = "verified_policy"


_VERIFIED_KNOWLEDGE: tuple[KnowledgeDocument, ...] = (
    KnowledgeDocument(
        doc_id="policy-payment",
        title="Payment Methods & Verification",
        category="payment",
        keywords=("payment", "pay", "bkash", "nagad", "cod", "cash on delivery", "sslcommerz", "পেমেন্ট", "ক্যাশ অন"),
        content_en="NexHaat supports Cash on Delivery (COD) and online payment via SSLCOMMERZ when enabled at checkout. Payment status is verified strictly by the server—never by a browser redirect alone.",
        content_bn="নেক্সহাটে ক্যাশ অন ডেলিভারি (COD) এবং চেকআউটে চালু থাকলে SSLCOMMERZ অনলাইন পেমেন্ট সমর্থিত। পেমেন্ট স্ট্যাটাস সবসময় সার্ভার থেকে যাচাই করা হয়।",
        content_banglish="NexHaat e Cash on Delivery (COD) ebong enabled thakle SSLCOMMERZ online payment support kore. Payment status server theke verify hoy.",
        source="NexHaat Checkout & Payment Policy",
    ),
    KnowledgeDocument(
        doc_id="policy-returns",
        title="Returns & Refunds",
        category="returns",
        keywords=("return", "refund", "exchange", "damaged", "ফেরত", "রিটার্ন", "রিফান্ড"),
        content_en="Open My Orders, select your delivered order, and submit a return request within the active return window configured in store policy. Refunds are reviewed through NexHaat's authorized return workflow.",
        content_bn="‘আমার অর্ডার’ পেজে গিয়ে ডেলিভার্ড অর্ডার নির্বাচন করে নির্ধারিত রিটার্ন সময়ের মধ্যে রিটার্ন অনুরোধ জমা দিন।",
        content_banglish="My Orders e giye delivered order select kore return window er moddhe return request submit korun.",
        source="NexHaat Return & Refund Policy",
    ),
    KnowledgeDocument(
        doc_id="policy-shipping",
        title="Shipping & Delivery Estimates",
        category="shipping",
        keywords=("shipping", "delivery", "delivery fee", "courier", "dispatch", "ডেলিভারি", "শিপিং"),
        content_en="Delivery fees and status are calculated authoritatively on the server based on the configured marketplace policy and active order state. Check your order page for live tracking events.",
        content_bn="ডেলিভারি ফি ও অবস্থা সার্ভার থেকে নির্ধারিত হয়। লাইভ ট্র্যাকিং দেখতে আপনার অর্ডার পেজ চেক করুন।",
        content_banglish="Delivery fee o status server theke calculate hoy. Live tracking dekhte order page check korun.",
        source="NexHaat Shipping Guide",
    ),
    KnowledgeDocument(
        doc_id="guide-seller-onboarding",
        title="Seller Onboarding Guide",
        category="seller",
        keywords=("become a seller", "open shop", "seller apply", "sell", "সেলার হব", "দোকান খুলব"),
        content_en="Apply for a seller account from the NexHaat Seller Application page. After administrator approval, publish products and manage stock from the Seller Portal.",
        content_bn="নেক্সহাটের সেলার অ্যাপ্লিকেশন পেজ থেকে আবেদন করুন। অ্যাডমিন অনুমোদনের পর সেলার পোর্টাল থেকে পণ্য ও স্টক পরিচালনা করতে পারবেন।",
        content_banglish="Seller Application page theke apply korun. Admin approval er por Seller Portal theke product o stock manage korte parben.",
        source="NexHaat Seller Guide",
    ),
    KnowledgeDocument(
        doc_id="guide-telegram-link",
        title="Linking Telegram Bot",
        category="platform",
        keywords=("telegram", "bot", "link telegram", "/link", "টেলিগ্রাম"),
        content_en="Open the NexHaat Telegram Customer Bot, send /link to generate a one-time link code, and enter that code in your NexHaat account settings.",
        content_bn="নেক্সহাট টেলিগ্রাম বটে /link পাঠিয়ে ওয়ান-টাইম কোড তৈরি করুন এবং আপনার নেক্সহাট অ্যাকাউন্ট সেটিংসে যুক্ত করুন।",
        content_banglish="NexHaat Telegram bot e /link pathiye one-time code nin ebong account settings e link korun.",
        source="NexHaat Telegram Integration Guide",
    ),
    KnowledgeDocument(
        doc_id="guide-privacy-memory",
        title="AI Privacy & Saved Memory",
        category="privacy",
        keywords=("privacy", "memory", "data", "delete chat", "প্রাইভেসি", "মেমোরি", "ডেটা"),
        content_en="Saved conversations and memory are strictly opt-in, isolated per user account, and can be edited or deleted anytime. Passwords, API keys, OTPs, and card numbers are automatically blocked from memory.",
        content_bn="সংরক্ষিত চ্যাট ও মেমোরি সম্পূর্ণ অপ্ট-ইন এবং প্রতিটি অ্যাকাউন্টের জন্য আলাদা। যেকোনো সময় মুছে ফেলা যাবে।",
        content_banglish="Saved chat o memory opt-in ebong account-wise isolated. Password, OTP ba card details auto-block hoy.",
        source="NexHaat AI Privacy Controls",
    ),
    KnowledgeDocument(
        doc_id="policy-terms",
        title="Marketplace Terms & Safety",
        category="terms",
        keywords=("terms", "conditions", "safety", "rules", "otp", "শর্তাবলি", "নিয়ম"),
        content_en="Never share account passwords or delivery OTPs over untrusted messages. All prices, stock levels, discounts, and order transitions are enforced server-side.",
        content_bn="অ্যাকাউন্টের পাসওয়ার্ড বা ডেলিভারি OTP কখনো অন্য কারও সাথে শেয়ার করবেন না। দাম, স্টক ও অর্ডার স্ট্যাটাস সার্ভার থেকে নিয়ন্ত্রিত হয়।",
        content_banglish="Password ba delivery OTP kokhono share korben na. Price, stock o order status server-side verified.",
        source="NexHaat Terms of Service",
    ),
)


def _reference_to_doc(ref: ReferenceDocument) -> KnowledgeDocument:
    return KnowledgeDocument(
        doc_id=ref.doc_id,
        title=ref.title,
        category=ref.category,
        keywords=ref.keywords,
        phrases=ref.phrases,
        content_en=ref.content_en,
        content_bn=ref.content_bn,
        content_banglish=ref.content_banglish,
        details_en=ref.details_en,
        details_bn=ref.details_bn,
        details_banglish=ref.details_banglish,
        source=ref.source,
        updated_at=ref.updated_at,
        trusted=ref.trusted,
        source_type=ref.source_type,
    )


_GENERIC_QUERY_WORDS = frozenset({
    "what", "is", "are", "the", "a", "an", "about", "tell", "me", "explain",
    "how", "why", "who", "when", "where", "does", "do", "can", "you", "ki",
    "keno", "kivabe", "কী", "কি", "কেন", "কীভাবে", "সম্পর্কে", "বলো", "বলুন",
    "and", "or", "of", "in", "on", "to", "for", "with", "vs", "between",
    "difference", "compare", "pros", "cons", "advantages", "disadvantages",
})


class LocalKnowledgeEngine:
    """Searchable, versioned local knowledge & reference base; blocks untrusted policy overwrites."""

    def __init__(self, documents: tuple[KnowledgeDocument, ...] | None = None):
        self.version = KNOWLEDGE_VERSION
        if documents is not None:
            self._docs: list[KnowledgeDocument] = list(documents)
            self._reference_docs: list[KnowledgeDocument] = [
                d for d in self._docs if d.source_type == "local_reference"
            ]
        else:
            self._docs = list(_VERIFIED_KNOWLEDGE)
            self._reference_docs = [_reference_to_doc(r) for r in REFERENCE_DOCUMENTS]
        self._by_id: dict[str, KnowledgeDocument] = {
            d.doc_id: d for d in (*self._docs, *self._reference_docs)
        }

    def add_untrusted_note(self, *, title: str, content: str, category: str = "note") -> dict:
        """Store a supplementary non-authoritative note; never overwrites trusted system policies."""
        clean_title = str(title or "").strip()[:120]
        clean_content = str(content or "").strip()[:1000]
        if not clean_title or not clean_content:
            return {"ok": False, "error": "Title and content are required."}
        return {
            "ok": True,
            "stored": False,
            "reason": "untrusted_content_cannot_override_verified_policy",
            "category": category,
            "trusted": False,
        }

    def _format_doc(self, doc: KnowledgeDocument, *, language: str, score: float) -> dict:
        text = (
            doc.content_bn
            if language == "bn"
            else doc.content_banglish
            if language == "banglish"
            else doc.content_en
        )
        details = (
            doc.details_bn
            if language == "bn"
            else doc.details_banglish
            if language == "banglish"
            else doc.details_en
        )
        return {
            "doc_id": doc.doc_id,
            "title": doc.title,
            "category": doc.category,
            "content": text,
            "details": details or "",
            "source": doc.source,
            "source_type": doc.source_type,
            "updated_at": doc.updated_at,
            "version": self.version,
            "trusted": doc.trusted,
            "score": round(score, 2),
        }

    def get_by_id(self, doc_id: str, *, language: str = "en") -> dict | None:
        doc = self._by_id.get(doc_id)
        if not doc:
            return None
        return self._format_doc(doc, language=language, score=10.0)

    def _score_docs(self, docs: list[KnowledgeDocument], lowered: str) -> list[tuple[float, KnowledgeDocument]]:
        tokens = [
            t for t in re.split(r"[\s,?.!।;:()\"']+", lowered)
            if len(t) >= 2 and t not in _GENERIC_QUERY_WORDS
        ]
        # Keep short critical acronyms like "ai", "ml", "uk"
        token_set = set(tokens)
        scored: list[tuple[float, KnowledgeDocument]] = []
        for doc in docs:
            score = 0.0
            for phrase in doc.phrases:
                if phrase in lowered:
                    score += 8.0
            for kw in doc.keywords:
                if " " in kw:
                    if kw in lowered:
                        score += 4.5
                elif len(kw) <= 3:
                    # Word-boundary check prevents "ai" matching inside "rain"/"said"/"explain"
                    if kw in token_set:
                        score += 3.5
                else:
                    if re.search(rf"(?<!\w){re.escape(kw)}(?!\w)", lowered):
                        score += 3.0
                    elif kw in lowered:
                        score += 1.6
            title_lower = doc.title.lower()
            for tok in tokens:
                if len(tok) >= 3 and re.search(rf"(?<!\w){re.escape(tok)}(?!\w)", title_lower):
                    score += 2.0
                elif len(tok) >= 5 and any(
                    levenshtein_distance(tok, kw, max_dist=1) <= 1
                    for kw in doc.keywords
                    if " " not in kw and len(kw) >= 5
                ):
                    score += 1.0
            if score > 0:
                scored.append((score, doc))
        scored.sort(key=lambda item: (-item[0], item[1].doc_id))
        return scored

    def search(self, query: str, *, language: str = "en", limit: int = 3) -> list[dict]:
        """Search verified NexHaat policy and FAQ documents."""
        lowered = str(query or "").strip().lower()
        if not lowered:
            return []
        scored = self._score_docs(self._docs, lowered)
        return [
            self._format_doc(doc, language=language, score=score)
            for score, doc in scored[: max(1, min(int(limit), 5))]
        ]

    def search_reference(self, query: str, *, language: str = "en", limit: int = 3, min_score: float = 2.8) -> list[dict]:
        """Search curated offline general knowledge & analytical reference docs."""
        lowered = str(query or "").strip().lower()
        if not lowered:
            return []
        scored = [
            (s, d) for s, d in self._score_docs(self._reference_docs, lowered)
            if s >= min_score
        ]
        return [
            self._format_doc(doc, language=language, score=score)
            for score, doc in scored[: max(1, min(int(limit), 5))]
        ]

    def search_all(self, query: str, *, language: str = "en", limit: int = 3, min_score: float = 2.8) -> list[dict]:
        """Search both verified policies and curated reference docs with source attribution."""
        lowered = str(query or "").strip().lower()
        if not lowered:
            return []
        scored = [
            (s, d) for s, d in self._score_docs([*self._docs, *self._reference_docs], lowered)
            if s >= min_score
        ]
        return [
            self._format_doc(doc, language=language, score=score)
            for score, doc in scored[: max(1, min(int(limit), 5))]
        ]


class ProductIntelligenceEngine:
    """Typo-tolerant fuzzy ranking, attribute filtering & product comparison over live DB rows."""

    def score_product(self, product: dict, *, terms: list[str], max_price: Decimal | None = None) -> float:
        name = str(product.get("name") or "").lower()
        desc = str(product.get("description") or "").lower()
        cat = str(product.get("category") or "").lower()
        brand = str(product.get("brand") or "").lower()
        hay_words = [w for w in re.split(r"[\s\-_/.,]+", f"{name} {cat} {brand}") if len(w) >= 2]

        try:
            price = Decimal(str(product.get("price") or 0))
        except Exception:
            price = Decimal("0")
        if max_price is not None and price > max_price:
            return -1.0

        score = 0.0
        for term in terms:
            t = term.lower()
            if t in name:
                score += 4.0
            elif t in brand:
                score += 3.0
            elif t in cat:
                score += 2.5
            elif t in desc:
                score += 1.2
            else:
                # Typo-tolerant fuzzy match
                best_dist = min((levenshtein_distance(t, w, max_dist=2) for w in hay_words), default=3)
                if best_dist <= 1 and len(t) >= 3:
                    score += 2.2
                elif best_dist == 2 and len(t) >= 5:
                    score += 1.1

        if terms and score == 0.0:
            return 0.0
        if product.get("available"):
            score += 0.6
        if product.get("rating"):
            score += min(0.5, float(product["rating"]) / 10.0)
        return round(score, 3)

    def rank_products(
        self,
        products: list[dict],
        *,
        terms: list[str],
        max_price: Decimal | None = None,
        limit: int = 8,
    ) -> list[dict]:
        ranked: list[tuple[float, dict]] = []
        for item in products:
            s = self.score_product(item, terms=terms, max_price=max_price)
            if s < 0:
                continue
            if terms and s <= 0:
                continue
            ranked.append((s, item))
        ranked.sort(key=lambda pair: (-pair[0], float(pair[1].get("price") or 0)))
        return [dict(item, match_score=score) for score, item in ranked[: max(1, min(int(limit), 12))]]

    def compare(self, products: list[dict]) -> dict:
        if len(products) < 2:
            return {"ok": False, "reason": "At least two products are required for comparison.", "items": products}
        items = products[:4]
        prices = [Decimal(str(p.get("price") or 0)) for p in items]
        lowest_idx = prices.index(min(prices))
        in_stock = [p["name"] for p in items if p.get("available")]
        return {
            "ok": True,
            "count": len(items),
            "lowest_price_product": items[lowest_idx].get("name"),
            "lowest_price": str(prices[lowest_idx]),
            "in_stock_products": in_stock,
            "rows": [
                {
                    "name": p.get("name"),
                    "price": str(p.get("price")),
                    "stock": p.get("stock"),
                    "stock_state": p.get("stock_state"),
                    "brand": p.get("brand"),
                    "category": p.get("category"),
                    "rating": p.get("rating"),
                }
                for p in items
            ],
        }


class RecommendationEngine:
    """Privacy-safe deterministic recommendations (no sensitive profiling)."""

    def recommend(
        self,
        products: list[dict],
        *,
        max_price: Decimal | None = None,
        preferred_categories: list[str] | None = None,
        recently_viewed_slugs: list[str] | None = None,
        limit: int = 5,
    ) -> list[dict]:
        pref_cats = {c.lower().strip() for c in (preferred_categories or []) if c}
        recent_slugs = {s.lower().strip() for s in (recently_viewed_slugs or []) if s}
        scored: list[tuple[float, dict]] = []
        for item in products:
            if not item.get("available"):
                continue
            price = Decimal(str(item.get("price") or 0))
            if max_price is not None and price > max_price:
                continue
            score = 1.0
            cat = str(item.get("category") or "").lower()
            if cat and cat in pref_cats:
                score += 2.0
            if str(item.get("slug") or "").lower() in recent_slugs:
                score -= 0.4  # Prioritize fresh alternatives
            if item.get("discount_percent"):
                score += min(1.0, float(item["discount_percent"]) / 40.0)
            if item.get("rating"):
                score += float(item["rating"]) / 5.0
            scored.append((score, item))
        scored.sort(key=lambda pair: (-pair[0], float(pair[1].get("price") or 0)))
        return [item for _score, item in scored[: max(1, min(int(limit), 10))]]
