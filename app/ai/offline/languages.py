"""56-language capability registry, script/RTL detection, Bengali & Banglish
normalization, and local verified phrase translation engine.

Pure stdlib. Every language entry reports its ACTUAL verified support tier:
- `verified_rules`: Tested detection, normalization, FAQ, intent & response rules.
- `script_and_normalization`: Unicode script detection + RTL + basic normalization;
  requires optional local translation/LLM pack for native generation.
- `registry_only`: Metadata registered; Latin-script disambiguation and native
  generation require optional local language/translation pack.

Never claims native-quality fluency for untested languages.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

# 56 priority languages requested for NexHaat Omega-Class Offline AI.
# Tuple format: (code, name, native_name, script, rtl, support_tier, stt_hint, tts_hint, sample_bcp47)
_LANGUAGE_SPECS: tuple[tuple[str, str, str, str, bool, str, bool, bool, str], ...] = (
    ("bn", "Bengali", "বাংলা", "bengali", False, "verified_rules", True, True, "bn-BD"),
    ("en", "English", "English", "latin", False, "verified_rules", True, True, "en-US"),
    ("hi", "Hindi", "हिन्दी", "devanagari", False, "verified_rules", True, True, "hi-IN"),
    ("ur", "Urdu", "اردو", "arabic", True, "script_and_normalization", True, False, "ur-PK"),
    ("ar", "Arabic", "العربية", "arabic", True, "script_and_normalization", True, True, "ar-SA"),
    ("es", "Spanish", "Español", "latin", False, "registry_only", True, True, "es-ES"),
    ("fr", "French", "Français", "latin", False, "registry_only", True, True, "fr-FR"),
    ("de", "German", "Deutsch", "latin", False, "registry_only", True, True, "de-DE"),
    ("pt", "Portuguese", "Português", "latin", False, "registry_only", True, True, "pt-BR"),
    ("zh", "Chinese", "中文", "han", False, "script_and_normalization", True, True, "zh-CN"),
    ("ja", "Japanese", "日本語", "japanese", False, "script_and_normalization", True, True, "ja-JP"),
    ("ko", "Korean", "한국어", "hangul", False, "script_and_normalization", True, True, "ko-KR"),
    ("id", "Indonesian", "Bahasa Indonesia", "latin", False, "registry_only", True, True, "id-ID"),
    ("ms", "Malay", "Bahasa Melayu", "latin", False, "registry_only", True, True, "ms-MY"),
    ("tr", "Turkish", "Türkçe", "latin", False, "registry_only", True, True, "tr-TR"),
    ("fa", "Persian", "فارسی", "arabic", True, "script_and_normalization", True, False, "fa-IR"),
    ("ru", "Russian", "Русский", "cyrillic", False, "script_and_normalization", True, True, "ru-RU"),
    ("it", "Italian", "Italiano", "latin", False, "registry_only", True, True, "it-IT"),
    ("nl", "Dutch", "Nederlands", "latin", False, "registry_only", True, True, "nl-NL"),
    ("th", "Thai", "ไทย", "thai", False, "script_and_normalization", True, True, "th-TH"),
    ("vi", "Vietnamese", "Tiếng Việt", "latin", False, "registry_only", True, True, "vi-VN"),
    ("ne", "Nepali", "नेपाली", "devanagari", False, "script_and_normalization", False, False, "ne-NP"),
    ("ta", "Tamil", "தமிழ்", "tamil", False, "script_and_normalization", True, True, "ta-IN"),
    ("te", "Telugu", "తెలుగు", "telugu", False, "script_and_normalization", True, True, "te-IN"),
    ("mr", "Marathi", "मराठी", "devanagari", False, "script_and_normalization", False, False, "mr-IN"),
    ("gu", "Gujarati", "ગુજરાતી", "gujarati", False, "script_and_normalization", False, False, "gu-IN"),
    ("pa", "Punjabi", "ਪੰਜਾਬੀ", "gurmukhi", False, "script_and_normalization", False, False, "pa-IN"),
    ("si", "Sinhala", "සිංහල", "sinhala", False, "script_and_normalization", False, False, "si-LK"),
    ("my", "Burmese", "မြန်မာ", "myanmar", False, "script_and_normalization", False, False, "my-MM"),
    ("km", "Khmer", "ខ្មែរ", "khmer", False, "script_and_normalization", False, False, "km-KH"),
    ("lo", "Lao", "ລາວ", "lao", False, "script_and_normalization", False, False, "lo-LA"),
    ("fil", "Filipino", "Filipino", "latin", False, "registry_only", True, False, "fil-PH"),
    ("sw", "Swahili", "Kiswahili", "latin", False, "registry_only", False, False, "sw-KE"),
    ("am", "Amharic", "አማርኛ", "ethiopic", False, "script_and_normalization", False, False, "am-ET"),
    ("he", "Hebrew", "עברית", "hebrew", True, "script_and_normalization", True, True, "he-IL"),
    ("el", "Greek", "Ελληνικά", "greek", False, "script_and_normalization", True, True, "el-GR"),
    ("pl", "Polish", "Polski", "latin", False, "registry_only", True, True, "pl-PL"),
    ("uk", "Ukrainian", "Українська", "cyrillic", False, "script_and_normalization", True, False, "uk-UA"),
    ("ro", "Romanian", "Română", "latin", False, "registry_only", True, True, "ro-RO"),
    ("hu", "Hungarian", "Magyar", "latin", False, "registry_only", True, True, "hu-HU"),
    ("cs", "Czech", "Čeština", "latin", False, "registry_only", True, True, "cs-CZ"),
    ("sk", "Slovak", "Slovenčina", "latin", False, "registry_only", True, False, "sk-SK"),
    ("bg", "Bulgarian", "Български", "cyrillic", False, "script_and_normalization", True, False, "bg-BG"),
    ("sr", "Serbian", "Српски", "cyrillic", False, "script_and_normalization", False, False, "sr-RS"),
    ("hr", "Croatian", "Hrvatski", "latin", False, "registry_only", False, False, "hr-HR"),
    ("sv", "Swedish", "Svenska", "latin", False, "registry_only", True, True, "sv-SE"),
    ("no", "Norwegian", "Norsk", "latin", False, "registry_only", True, True, "nb-NO"),
    ("da", "Danish", "Dansk", "latin", False, "registry_only", True, True, "da-DK"),
    ("fi", "Finnish", "Suomi", "latin", False, "registry_only", True, True, "fi-FI"),
    ("ga", "Irish", "Gaeilge", "latin", False, "registry_only", False, False, "ga-IE"),
    ("ps", "Pashto", "پښتو", "arabic", True, "script_and_normalization", False, False, "ps-AF"),
    ("ha", "Hausa", "Hausa", "latin", False, "registry_only", False, False, "ha-NG"),
    ("yo", "Yoruba", "Yorùbá", "latin", False, "registry_only", False, False, "yo-NG"),
    ("uz", "Uzbek", "Oʻzbek", "latin", False, "registry_only", False, False, "uz-UZ"),
    ("kk", "Kazakh", "Қазақ", "cyrillic", False, "script_and_normalization", False, False, "kk-KZ"),
    ("az", "Azerbaijani", "Azərbaycan", "latin", False, "registry_only", False, False, "az-AZ"),
)


@dataclass(frozen=True)
class LanguageCapability:
    code: str
    name: str
    native_name: str
    script: str
    rtl: bool
    support_tier: str
    browser_stt_hint: bool
    browser_tts_hint: bool
    bcp47: str
    offline_pack_installed: bool = False

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "name": self.name,
            "native_name": self.native_name,
            "script": self.script,
            "rtl": self.rtl,
            "support_tier": self.support_tier,
            "browser_stt_hint": self.browser_stt_hint,
            "browser_tts_hint": self.browser_tts_hint,
            "bcp47": self.bcp47,
            "offline_pack_installed": self.offline_pack_installed,
            "native_generation_verified": self.support_tier == "verified_rules",
        }


LANGUAGE_REGISTRY: dict[str, LanguageCapability] = {
    code: LanguageCapability(
        code=code,
        name=name,
        native_name=native_name,
        script=script,
        rtl=rtl,
        support_tier=support_tier,
        browser_stt_hint=stt_hint,
        browser_tts_hint=tts_hint,
        bcp47=bcp47,
    )
    for code, name, native_name, script, rtl, support_tier, stt_hint, tts_hint, bcp47 in _LANGUAGE_SPECS
}

# Script detection ranges (pure Unicode, zero dependencies)
_SCRIPT_PATTERNS: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    ("bengali", "bn", re.compile(r"[\u0980-\u09FF]")),
    ("devanagari", "hi", re.compile(r"[\u0900-\u097F]")),
    ("tamil", "ta", re.compile(r"[\u0B80-\u0BFF]")),
    ("telugu", "te", re.compile(r"[\u0C00-\u0C7F]")),
    ("gujarati", "gu", re.compile(r"[\u0A80-\u0AFF]")),
    ("gurmukhi", "pa", re.compile(r"[\u0A00-\u0A7F]")),
    ("sinhala", "si", re.compile(r"[\u0D80-\u0DFF]")),
    ("thai", "th", re.compile(r"[\u0E00-\u0E7F]")),
    ("lao", "lo", re.compile(r"[\u0E80-\u0EFF]")),
    ("myanmar", "my", re.compile(r"[\u1000-\u109F]")),
    ("khmer", "km", re.compile(r"[\u1780-\u17FF]")),
    ("ethiopic", "am", re.compile(r"[\u1200-\u137F]")),
    ("hebrew", "he", re.compile(r"[\u0590-\u05FF]")),
    ("greek", "el", re.compile(r"[\u0370-\u03FF]")),
    ("cyrillic", "ru", re.compile(r"[\u0400-\u04FF]")),
    ("hangul", "ko", re.compile(r"[\uAC00-\uD7AF\u1100-\u11FF]")),
    ("japanese", "ja", re.compile(r"[\u3040-\u30FF]")),
    ("han", "zh", re.compile(r"[\u4E00-\u9FFF]")),
    ("arabic", "ar", re.compile(r"[\u0600-\u06FF\u0750-\u077F]")),
)

_BANGLISH_TOKENS = frozenset({
    "amar", "amr", "ami", "amake", "tumi", "apni", "lagbe", "dorkar", "dekhaw",
    "dekhan", "kothay", "khuje", "bhalo", "valo", "korte", "chai", "moddhe",
    "niche", "taka", "tk", "hajar", "hazar", "kom", "ache", "nai", "korbo",
    "dao", "din", "dokan", "dokane", "ponno", "dam", "koto", "bangla", "banglay",
    "uttar", "obostha", "sob", "ajker", "toiri", "koro", "bistarito", "bolo",
})

_URDU_MARKERS = frozenset({"ہے", "ہیں", "میں", "کیا", "نہیں", "پاکستان", "روپے", "ٹ", "ڈ", "ڑ", "ے", "ں"})
_PERSIAN_MARKERS = frozenset({"است", "می", "های", "گ", "چ", "پ", "ژ", "ی", "ک"})
_PASHTO_MARKERS = frozenset({"ښ", "ږ", "ډ", "ټ", "ڼ", "ځ", "څ", "ې", "ۍ"})

# Common Bengali orthographic spelling normalizations (Unicode composed/equivalent forms)
_BN_SPELLING_MAP: tuple[tuple[str, str], ...] = (
    ("য়", "য়"),
    ("ড়", "ড়"),
    ("ঢ়", "ঢ়"),
    ("কী", "কি"),
    ("প্রোডাক্ট", "পণ্য"),
    ("প্রডাক্ট", "পণ্য"),
    ("অর্ডার", "অর্ডার"),
    ("ফেরৎ", "ফেরত"),
    ("ঝুড়ি", "ঝুড়ি"),
    ("বাড়ী", "বাড়ি"),
    ("শপিং", "কেনাকাটা"),
)

# Verified Banglish -> Bengali lexicon for normalization & retrieval
_BANGLISH_TO_BN: dict[str, str] = {
    "amar": "আমার",
    "amake": "আমাকে",
    "ami": "আমি",
    "lagbe": "লাগবে",
    "dorkar": "দরকার",
    "dekhaw": "দেখাও",
    "dekhan": "দেখান",
    "khuje": "খুঁজে",
    "dao": "দাও",
    "din": "দিন",
    "dam": "দাম",
    "koto": "কত",
    "taka": "টাকা",
    "takar": "টাকার",
    "hajar": "হাজার",
    "hazar": "হাজার",
    "moddhe": "মধ্যে",
    "niche": "নিচে",
    "kom": "কম",
    "ache": "আছে",
    "nai": "নেই",
    "bhalo": "ভালো",
    "valo": "ভালো",
    "dokan": "দোকান",
    "dokane": "দোকানে",
    "ponno": "পণ্য",
    "order": "অর্ডার",
    "obostha": "অবস্থা",
    "stock": "স্টক",
    "phone": "ফোন",
    "mobile": "মোবাইল",
    "headphone": "হেডফোন",
    "cart": "কার্ট",
    "return": "রিটার্ন",
    "refund": "রিফান্ড",
    "delivery": "ডেলিভারি",
    "payment": "পেমেন্ট",
    "banglay": "বাংলায়",
    "uttar": "উত্তর",
    "bolo": "বলো",
    "bistarito": "বিস্তারিত",
    "sob": "সব",
    "ajker": "আজকের",
}

# Verified local commerce phrase translations (no paid API calls)
_LOCAL_EN_TO_BN: tuple[tuple[str, str], ...] = (
    ("cash on delivery", "ক্যাশ অন ডেলিভারি"),
    ("out of stock", "স্টক শেষ"),
    ("low stock", "কম স্টক"),
    ("in stock", "স্টকে আছে"),
    ("add to cart", "কার্টে যোগ করুন"),
    ("return policy", "রিটার্ন নীতিমালা"),
    ("delivery fee", "ডেলিভারি চার্জ"),
    ("order status", "অর্ডারের অবস্থা"),
    ("sign in", "সাইন ইন করুন"),
    ("active shop", "সক্রিয় দোকান"),
    ("discount", "ছাড়"),
    ("available", "পাওয়া যাচ্ছে"),
    ("price", "দাম"),
    ("product", "পণ্য"),
    ("shop", "দোকান"),
    ("order", "অর্ডার"),
    ("stock", "স্টক"),
    ("hello", "হ্যালো"),
    ("thank you", "ধন্যবাদ"),
)

_LOCAL_BN_TO_EN: tuple[tuple[str, str], ...] = tuple((bn, en) for en, bn in _LOCAL_EN_TO_BN)

_SWITCH_LANG_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)\b(?:reply|answer|respond|speak|switch\s+to)\s+(?:in\s+)?bengali\b|\bbangla[ye]?\s+uttar\b|বাংলা[য়য়]\s*উত্তর|বাংলা[য়য়]\s*বলো"), "bn"),
    (re.compile(r"(?i)\b(?:reply|answer|respond|speak|switch\s+to)\s+(?:in\s+)?english\b|ইংরেজিতে\s*উত্তর|english\s*e\s*uttar"), "en"),
    (re.compile(r"(?i)\b(?:reply|answer|respond|speak|switch\s+to)\s+(?:in\s+)?hindi\b|हिन्दी\s*में\s*उत्तर"), "hi"),
    (re.compile(r"(?i)\b(?:reply|answer|respond|speak|switch\s+to)\s+(?:in\s+)?arabic\b"), "ar"),
    (re.compile(r"(?i)\b(?:reply|answer|respond|speak|switch\s+to)\s+(?:in\s+)?urdu\b"), "ur"),
)

_DIGITS_MAP = str.maketrans("০১২৩৪৫৬৭৮৯०१२३४५६७८९٠١٢٣٤٥٦٧٨٩", "012345678901234567890123456789")


@dataclass(frozen=True)
class LanguageDetectionResult:
    code: str
    script: str
    rtl: bool
    is_banglish: bool
    is_mixed: bool
    support_tier: str
    explicit_switch: str | None = None
    confidence: float = 0.8


class TranslationEngine:
    """Offline 56-language registry, detector, normalizer & local translator."""

    def registry_summary(self) -> dict:
        tiers: dict[str, int] = {}
        rtl_codes: list[str] = []
        for entry in LANGUAGE_REGISTRY.values():
            tiers[entry.support_tier] = tiers.get(entry.support_tier, 0) + 1
            if entry.rtl:
                rtl_codes.append(entry.code)
        return {
            "total_languages": len(LANGUAGE_REGISTRY),
            "tiers": tiers,
            "rtl_languages": sorted(rtl_codes),
            "verified_native_rule_languages": sorted(
                c for c, e in LANGUAGE_REGISTRY.items() if e.support_tier == "verified_rules"
            ),
            "note": (
                "Only verified_rules languages have tested offline detection, normalization, "
                "and marketplace response rules. Other registered languages require optional "
                "local translation/LLM packs for native-quality generation."
            ),
        }

    def list_languages(self) -> list[dict]:
        return [entry.to_dict() for entry in LANGUAGE_REGISTRY.values()]

    def get_language(self, code: str) -> LanguageCapability | None:
        return LANGUAGE_REGISTRY.get(str(code or "").strip().lower())

    def detect_explicit_switch(self, text: str) -> str | None:
        raw = str(text or "")
        for pattern, lang_code in _SWITCH_LANG_PATTERNS:
            if pattern.search(raw):
                return lang_code
        return None

    def normalize_unicode_and_digits(self, text: str) -> str:
        normalized = unicodedata.normalize("NFC", str(text or ""))
        return normalized.translate(_DIGITS_MAP)

    def normalize_bengali(self, text: str) -> str:
        out = unicodedata.normalize("NFC", str(text or ""))
        for src, dst in _BN_SPELLING_MAP:
            out = out.replace(src, dst)
        return out

    def normalize_banglish_to_bengali(self, text: str) -> str:
        tokens = str(text or "").split()
        converted = []
        for tok in tokens:
            stripped = tok.strip(".,!?;:\"'()")
            mapped = _BANGLISH_TO_BN.get(stripped.lower())
            converted.append(mapped if mapped else tok)
        return " ".join(converted)

    def detect_language(
        self,
        text: str,
        *,
        preferred_language: str | None = None,
    ) -> LanguageDetectionResult:
        raw = str(text or "").strip()
        if not raw:
            fallback = preferred_language if preferred_language in LANGUAGE_REGISTRY else "en"
            entry = LANGUAGE_REGISTRY[fallback]
            return LanguageDetectionResult(
                code=entry.code,
                script=entry.script,
                rtl=entry.rtl,
                is_banglish=False,
                is_mixed=False,
                support_tier=entry.support_tier,
                confidence=0.5,
            )

        explicit = self.detect_explicit_switch(raw)
        has_latin = bool(re.search(r"[A-Za-z]", raw))
        matched_scripts: list[tuple[str, str]] = []
        for script_name, default_code, pattern in _SCRIPT_PATTERNS:
            if pattern.search(raw):
                matched_scripts.append((script_name, default_code))

        if matched_scripts:
            script_name, code = matched_scripts[0]
            if script_name == "arabic":
                if any(ch in raw for ch in _PASHTO_MARKERS):
                    code = "ps"
                elif any(tok in raw for tok in _URDU_MARKERS):
                    code = "ur"
                elif any(tok in raw for tok in _PERSIAN_MARKERS):
                    code = "fa"
            entry = LANGUAGE_REGISTRY.get(code, LANGUAGE_REGISTRY["en"])
            return LanguageDetectionResult(
                code=entry.code,
                script=entry.script,
                rtl=entry.rtl,
                is_banglish=False,
                is_mixed=has_latin or len(matched_scripts) > 1,
                support_tier=entry.support_tier,
                explicit_switch=explicit,
                confidence=0.92,
            )

        # Pure Latin script — distinguish Banglish vs English (or honor explicit preference)
        words = [w.strip(".,!?;:\"'()").lower() for w in raw.split() if w.strip()]
        banglish_hits = sum(1 for w in words if w in _BANGLISH_TOKENS)
        if banglish_hits >= 1 and (banglish_hits / max(1, len(words)) >= 0.2 or banglish_hits >= 2):
            bn_entry = LANGUAGE_REGISTRY["bn"]
            return LanguageDetectionResult(
                code="bn",
                script="latin",
                rtl=False,
                is_banglish=True,
                is_mixed=True,
                support_tier=bn_entry.support_tier,
                explicit_switch=explicit,
                confidence=0.86,
            )

        if explicit and explicit in LANGUAGE_REGISTRY:
            entry = LANGUAGE_REGISTRY[explicit]
            return LanguageDetectionResult(
                code=entry.code,
                script=entry.script,
                rtl=entry.rtl,
                is_banglish=False,
                is_mixed=False,
                support_tier=entry.support_tier,
                explicit_switch=explicit,
                confidence=0.95,
            )

        default_code = "en"
        if preferred_language in LANGUAGE_REGISTRY and len(raw) <= 6:
            default_code = preferred_language
        entry = LANGUAGE_REGISTRY[default_code]
        return LanguageDetectionResult(
            code=entry.code,
            script=entry.script,
            rtl=entry.rtl,
            is_banglish=False,
            is_mixed=False,
            support_tier=entry.support_tier,
            explicit_switch=explicit,
            confidence=0.82 if default_code == "en" else 0.6,
        )

    def translate_local(self, text: str, *, source_lang: str | None = None, target_lang: str = "bn") -> dict:
        """Best-effort offline commerce phrase translation without paid APIs."""
        raw = str(text or "").strip()[:1000]
        if not raw:
            return {"ok": False, "error": "Text is required.", "method": "none", "offline": True}

        target = str(target_lang or "en").strip().lower()
        detected = self.detect_language(raw)
        src = (source_lang or ("banglish" if detected.is_banglish else detected.code)).strip().lower()

        if src not in LANGUAGE_REGISTRY and src != "banglish":
            src = detected.code
        if target not in LANGUAGE_REGISTRY:
            return {
                "ok": False,
                "error": f"Unsupported target language '{target}'.",
                "source_lang": src,
                "target_lang": target,
                "method": "unsupported",
                "offline": True,
            }

        if src == target:
            return {
                "ok": True,
                "translated": raw,
                "source_lang": src,
                "target_lang": target,
                "method": "identity",
                "offline": True,
                "quality_tier": "exact",
            }

        if src == "banglish" and target == "bn":
            converted = self.normalize_banglish_to_bengali(raw)
            return {
                "ok": True,
                "translated": converted,
                "source_lang": "banglish",
                "target_lang": "bn",
                "method": "local_lexicon_banglish_to_bn",
                "offline": True,
                "quality_tier": "phrase_lexicon",
            }

        if src == "en" and target == "bn":
            out = raw
            matched = 0
            for en_phrase, bn_phrase in _LOCAL_EN_TO_BN:
                pattern = re.compile(re.escape(en_phrase), re.I)
                if pattern.search(out):
                    out = pattern.sub(bn_phrase, out)
                    matched += 1
            return {
                "ok": True,
                "translated": out,
                "source_lang": "en",
                "target_lang": "bn",
                "method": "local_commerce_phrasebook" if matched else "fallback_untranslated",
                "offline": True,
                "quality_tier": "phrase_lexicon" if matched else "unavailable_offline",
                "escalate_recommended": matched == 0,
            }

        if src == "bn" and target == "en":
            out = self.normalize_bengali(raw)
            matched = 0
            for bn_phrase, en_phrase in _LOCAL_BN_TO_EN:
                if bn_phrase in out:
                    out = out.replace(bn_phrase, en_phrase)
                    matched += 1
            return {
                "ok": True,
                "translated": out,
                "source_lang": "bn",
                "target_lang": "en",
                "method": "local_commerce_phrasebook" if matched else "fallback_untranslated",
                "offline": True,
                "quality_tier": "phrase_lexicon" if matched else "unavailable_offline",
                "escalate_recommended": matched == 0,
            }

        return {
            "ok": True,
            "translated": raw,
            "source_lang": src,
            "target_lang": target,
            "method": "fallback_untranslated",
            "offline": True,
            "quality_tier": "unavailable_offline",
            "escalate_recommended": True,
            "note": (
                f"Offline neural translation pack for {src}->{target} is not installed. "
                "Original text preserved; optional online escalation can be used when configured."
            ),
        }
