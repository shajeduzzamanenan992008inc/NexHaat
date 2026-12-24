/**
 * Pure TypeScript 56-language capability registry, script/RTL detector,
 * Banglish normalizer, speech transcript cleaner, and safe local math/discount
 * calculator (zero eval, zero external API calls).
 *
 * Mirrors `app/ai/offline/languages.py` honestly:
 * - `verified_rules`: tested detection, normalization & marketplace rules (`bn`, `en`, `hi`).
 * - `script_and_normalization`: Unicode script/RTL detection; optional pack needed for native generation.
 * - `registry_only`: metadata registered; optional pack needed for native generation.
 */

export type OfflineLanguageTier = 'verified_rules' | 'script_and_normalization' | 'registry_only';

export interface OfflineLanguageEntry {
  code: string;
  name: string;
  nativeName: string;
  script: string;
  rtl: boolean;
  supportTier: OfflineLanguageTier;
  browserSttHint: boolean;
  browserTtsHint: boolean;
  bcp47: string;
}

export interface OfflineLanguageDetection {
  code: string;
  script: string;
  rtl: boolean;
  isBanglish: boolean;
  isMixed: boolean;
  supportTier: OfflineLanguageTier;
  bcp47: string;
}

export interface LocalCalculationResult {
  expression: string;
  value: number;
  kind: 'arithmetic' | 'discount' | 'percentage';
  formatted: string;
}

const RAW_SPECS: ReadonlyArray<
  readonly [string, string, string, string, boolean, OfflineLanguageTier, boolean, boolean, string]
> = [
  ['bn', 'Bengali', 'বাংলা', 'bengali', false, 'verified_rules', true, true, 'bn-BD'],
  ['en', 'English', 'English', 'latin', false, 'verified_rules', true, true, 'en-US'],
  ['hi', 'Hindi', 'हिन्दी', 'devanagari', false, 'verified_rules', true, true, 'hi-IN'],
  ['ur', 'Urdu', 'اردو', 'arabic', true, 'script_and_normalization', true, false, 'ur-PK'],
  ['ar', 'Arabic', 'العربية', 'arabic', true, 'script_and_normalization', true, true, 'ar-SA'],
  ['es', 'Spanish', 'Español', 'latin', false, 'registry_only', true, true, 'es-ES'],
  ['fr', 'French', 'Français', 'latin', false, 'registry_only', true, true, 'fr-FR'],
  ['de', 'German', 'Deutsch', 'latin', false, 'registry_only', true, true, 'de-DE'],
  ['pt', 'Portuguese', 'Português', 'latin', false, 'registry_only', true, true, 'pt-BR'],
  ['zh', 'Chinese', '中文', 'han', false, 'script_and_normalization', true, true, 'zh-CN'],
  ['ja', 'Japanese', '日本語', 'japanese', false, 'script_and_normalization', true, true, 'ja-JP'],
  ['ko', 'Korean', '한국어', 'hangul', false, 'script_and_normalization', true, true, 'ko-KR'],
  ['id', 'Indonesian', 'Bahasa Indonesia', 'latin', false, 'registry_only', true, true, 'id-ID'],
  ['ms', 'Malay', 'Bahasa Melayu', 'latin', false, 'registry_only', true, true, 'ms-MY'],
  ['tr', 'Turkish', 'Türkçe', 'latin', false, 'registry_only', true, true, 'tr-TR'],
  ['fa', 'Persian', 'فارسی', 'arabic', true, 'script_and_normalization', true, false, 'fa-IR'],
  ['ru', 'Russian', 'Русский', 'cyrillic', false, 'script_and_normalization', true, true, 'ru-RU'],
  ['it', 'Italian', 'Italiano', 'latin', false, 'registry_only', true, true, 'it-IT'],
  ['nl', 'Dutch', 'Nederlands', 'latin', false, 'registry_only', true, true, 'nl-NL'],
  ['th', 'Thai', 'ไทย', 'thai', false, 'script_and_normalization', true, true, 'th-TH'],
  ['vi', 'Vietnamese', 'Tiếng Việt', 'latin', false, 'registry_only', true, true, 'vi-VN'],
  ['ne', 'Nepali', 'नेपाली', 'devanagari', false, 'script_and_normalization', false, false, 'ne-NP'],
  ['ta', 'Tamil', 'தமிழ்', 'tamil', false, 'script_and_normalization', true, true, 'ta-IN'],
  ['te', 'Telugu', 'తెలుగు', 'telugu', false, 'script_and_normalization', true, true, 'te-IN'],
  ['mr', 'Marathi', 'मराठी', 'devanagari', false, 'script_and_normalization', false, false, 'mr-IN'],
  ['gu', 'Gujarati', 'ગુજરાતી', 'gujarati', false, 'script_and_normalization', false, false, 'gu-IN'],
  ['pa', 'Punjabi', 'ਪੰਜਾਬੀ', 'gurmukhi', false, 'script_and_normalization', false, false, 'pa-IN'],
  ['si', 'Sinhala', 'සිංහල', 'sinhala', false, 'script_and_normalization', false, false, 'si-LK'],
  ['my', 'Burmese', 'မြန်မာ', 'myanmar', false, 'script_and_normalization', false, false, 'my-MM'],
  ['km', 'Khmer', 'ខ្មែរ', 'khmer', false, 'script_and_normalization', false, false, 'km-KH'],
  ['lo', 'Lao', 'ລາວ', 'lao', false, 'script_and_normalization', false, false, 'lo-LA'],
  ['fil', 'Filipino', 'Filipino', 'latin', false, 'registry_only', true, false, 'fil-PH'],
  ['sw', 'Swahili', 'Kiswahili', 'latin', false, 'registry_only', false, false, 'sw-KE'],
  ['am', 'Amharic', 'አማርኛ', 'ethiopic', false, 'script_and_normalization', false, false, 'am-ET'],
  ['he', 'Hebrew', 'עברית', 'hebrew', true, 'script_and_normalization', true, true, 'he-IL'],
  ['el', 'Greek', 'Ελληνικά', 'greek', false, 'script_and_normalization', true, true, 'el-GR'],
  ['pl', 'Polish', 'Polski', 'latin', false, 'registry_only', true, true, 'pl-PL'],
  ['uk', 'Ukrainian', 'Українська', 'cyrillic', false, 'script_and_normalization', true, false, 'uk-UA'],
  ['ro', 'Romanian', 'Română', 'latin', false, 'registry_only', true, true, 'ro-RO'],
  ['hu', 'Hungarian', 'Magyar', 'latin', false, 'registry_only', true, true, 'hu-HU'],
  ['cs', 'Czech', 'Čeština', 'latin', false, 'registry_only', true, true, 'cs-CZ'],
  ['sk', 'Slovak', 'Slovenčina', 'latin', false, 'registry_only', true, false, 'sk-SK'],
  ['bg', 'Bulgarian', 'Български', 'cyrillic', false, 'script_and_normalization', true, false, 'bg-BG'],
  ['sr', 'Serbian', 'Српски', 'cyrillic', false, 'script_and_normalization', false, false, 'sr-RS'],
  ['hr', 'Croatian', 'Hrvatski', 'latin', false, 'registry_only', false, false, 'hr-HR'],
  ['sv', 'Swedish', 'Svenska', 'latin', false, 'registry_only', true, true, 'sv-SE'],
  ['no', 'Norwegian', 'Norsk', 'latin', false, 'registry_only', true, true, 'nb-NO'],
  ['da', 'Danish', 'Dansk', 'latin', false, 'registry_only', true, true, 'da-DK'],
  ['fi', 'Finnish', 'Suomi', 'latin', false, 'registry_only', true, true, 'fi-FI'],
  ['ga', 'Irish', 'Gaeilge', 'latin', false, 'registry_only', false, false, 'ga-IE'],
  ['ps', 'Pashto', 'پښتو', 'arabic', true, 'script_and_normalization', false, false, 'ps-AF'],
  ['ha', 'Hausa', 'Hausa', 'latin', false, 'registry_only', false, false, 'ha-NG'],
  ['yo', 'Yoruba', 'Yorùbá', 'latin', false, 'registry_only', false, false, 'yo-NG'],
  ['uz', 'Uzbek', 'Oʻzbek', 'latin', false, 'registry_only', false, false, 'uz-UZ'],
  ['kk', 'Kazakh', 'Қазақ', 'cyrillic', false, 'script_and_normalization', false, false, 'kk-KZ'],
  ['az', 'Azerbaijani', 'Azərbaycan', 'latin', false, 'registry_only', false, false, 'az-AZ'],
];

export const OFFLINE_LANGUAGES: readonly OfflineLanguageEntry[] = RAW_SPECS.map(
  ([code, name, nativeName, script, rtl, supportTier, browserSttHint, browserTtsHint, bcp47]) => ({
    code,
    name,
    nativeName,
    script,
    rtl,
    supportTier,
    browserSttHint,
    browserTtsHint,
    bcp47,
  }),
);

export const OFFLINE_LANGUAGE_COUNT = OFFLINE_LANGUAGES.length;

const LANGUAGE_MAP = new Map<string, OfflineLanguageEntry>(
  OFFLINE_LANGUAGES.map((entry) => [entry.code, entry]),
);

const SCRIPT_PATTERNS: ReadonlyArray<readonly [string, string, RegExp]> = [
  ['bengali', 'bn', /[\u0980-\u09FF]/],
  ['devanagari', 'hi', /[\u0900-\u097F]/],
  ['tamil', 'ta', /[\u0B80-\u0BFF]/],
  ['telugu', 'te', /[\u0C00-\u0C7F]/],
  ['gujarati', 'gu', /[\u0A80-\u0AFF]/],
  ['gurmukhi', 'pa', /[\u0A00-\u0A7F]/],
  ['sinhala', 'si', /[\u0D80-\u0DFF]/],
  ['thai', 'th', /[\u0E00-\u0E7F]/],
  ['lao', 'lo', /[\u0E80-\u0EFF]/],
  ['myanmar', 'my', /[\u1000-\u109F]/],
  ['khmer', 'km', /[\u1780-\u17FF]/],
  ['ethiopic', 'am', /[\u1200-\u137F]/],
  ['hebrew', 'he', /[\u0590-\u05FF]/],
  ['greek', 'el', /[\u0370-\u03FF]/],
  ['cyrillic', 'ru', /[\u0400-\u04FF]/],
  ['hangul', 'ko', /[\uAC00-\uD7AF\u1100-\u11FF]/],
  ['japanese', 'ja', /[\u3040-\u30FF]/],
  ['han', 'zh', /[\u4E00-\u9FFF]/],
  ['arabic', 'ar', /[\u0600-\u06FF\u0750-\u077F]/],
];

const BANGLISH_TOKENS = new Set([
  'amar', 'amr', 'ami', 'amake', 'tumi', 'apni', 'lagbe', 'dorkar', 'dekhaw',
  'dekhan', 'kothay', 'khuje', 'bhalo', 'valo', 'korte', 'chai', 'moddhe',
  'niche', 'taka', 'tk', 'hajar', 'hazar', 'kom', 'ache', 'nai', 'korbo',
  'dao', 'din', 'dokan', 'dokane', 'ponno', 'dam', 'koto', 'bangla', 'banglay',
  'uttar', 'obostha', 'sob', 'ajker', 'toiri', 'koro', 'bistarito', 'bolo',
]);

const BANGLISH_TO_BN: Record<string, string> = {
  amar: 'আমার',
  amake: 'আমাকে',
  ami: 'আমি',
  lagbe: 'লাগবে',
  dorkar: 'দরকার',
  dekhaw: 'দেখাও',
  dekhan: 'দেখান',
  khuje: 'খুঁজে',
  dao: 'দাও',
  din: 'দিন',
  dam: 'দাম',
  koto: 'কত',
  taka: 'টাকা',
  takar: 'টাকার',
  hajar: 'হাজার',
  hazar: 'হাজার',
  moddhe: 'মধ্যে',
  niche: 'নিচে',
  kom: 'কম',
  ache: 'আছে',
  nai: 'নেই',
  bhalo: 'ভালো',
  valo: 'ভালো',
  dokan: 'দোকান',
  dokane: 'দোকানে',
  ponno: 'পণ্য',
  order: 'অর্ডার',
  obostha: 'অবস্থা',
  stock: 'স্টক',
  return: 'রিটার্ন',
  refund: 'রিফান্ড',
  delivery: 'ডেলিভারি',
  payment: 'পেমেন্ট',
  banglay: 'বাংলায়',
  uttar: 'উত্তর',
  bolo: 'বলো',
};

const EN_TO_BN_PHRASES: ReadonlyArray<readonly [string, string]> = [
  ['cash on delivery', 'ক্যাশ অন ডেলিভারি'],
  ['out of stock', 'স্টক শেষ'],
  ['low stock', 'কম স্টক'],
  ['in stock', 'স্টকে আছে'],
  ['add to cart', 'কার্টে যোগ করুন'],
  ['return policy', 'রিটার্ন নীতিমালা'],
  ['delivery fee', 'ডেলিভারি চার্জ'],
  ['order status', 'অর্ডারের অবস্থা'],
  ['discount', 'ছাড়'],
  ['available', 'পাওয়া যাচ্ছে'],
  ['price', 'দাম'],
  ['product', 'পণ্য'],
  ['shop', 'দোকান'],
  ['order', 'অর্ডার'],
  ['stock', 'স্টক'],
  ['hello', 'হ্যালো'],
  ['thank you', 'ধন্যবাদ'],
];

const PASHTO_MARKERS = ['ښ', 'ږ', 'ډ', 'ټ', 'ڼ', 'ځ', 'څ', 'ې', 'ۍ'];
const URDU_MARKERS = ['ہے', 'ہیں', 'میں', 'کیا', 'نہیں', 'پاکستان', 'روپے', 'ٹ', 'ڈ', 'ڑ', 'ے', 'ں'];
const PERSIAN_MARKERS = ['است', 'می', 'های', 'گ', 'چ', 'پ', 'ژ', 'ی', 'ک'];

const BN_DIGIT_OFFSET = 0x09e6;
const HI_DIGIT_OFFSET = 0x0966;
const AR_DIGIT_OFFSET = 0x0660;

export function getLanguageEntry(code?: string | null): OfflineLanguageEntry | undefined {
  if (!code) return undefined;
  const normalized = code.trim().toLowerCase();
  if (normalized === 'banglish') return LANGUAGE_MAP.get('bn');
  return LANGUAGE_MAP.get(normalized);
}

export function isRtlLanguage(code?: string | null): boolean {
  return Boolean(getLanguageEntry(code)?.rtl);
}

export function normalizeUnicodeDigits(input: string): string {
  return String(input || '')
    .normalize('NFC')
    .replace(/[\u09E6-\u09EF]/g, (ch) => String(ch.charCodeAt(0) - BN_DIGIT_OFFSET))
    .replace(/[\u0966-\u096F]/g, (ch) => String(ch.charCodeAt(0) - HI_DIGIT_OFFSET))
    .replace(/[\u0660-\u0669]/g, (ch) => String(ch.charCodeAt(0) - AR_DIGIT_OFFSET));
}

export function normalizeBanglishText(input: string): string {
  return String(input || '')
    .split(/\s+/)
    .map((tok) => {
      const stripped = tok.replace(/^[.,!?;:"'()]+|[.,!?;:"'()]+$/g, '').toLowerCase();
      return BANGLISH_TO_BN[stripped] ?? tok;
    })
    .join(' ');
}

export function detectOfflineLanguage(text: string, preferredLanguage?: string): OfflineLanguageDetection {
  const raw = String(text || '').trim();
  if (!raw) {
    const entry = getLanguageEntry(preferredLanguage) ?? LANGUAGE_MAP.get('en')!;
    return {
      code: entry.code,
      script: entry.script,
      rtl: entry.rtl,
      isBanglish: false,
      isMixed: false,
      supportTier: entry.supportTier,
      bcp47: entry.bcp47,
    };
  }

  const hasLatin = /[A-Za-z]/.test(raw);
  const matches = SCRIPT_PATTERNS.filter(([, , re]) => re.test(raw));
  if (matches.length > 0) {
    const [scriptName, defaultCode] = matches[0];
    let code = defaultCode;
    if (scriptName === 'arabic') {
      if (PASHTO_MARKERS.some((m) => raw.includes(m))) code = 'ps';
      else if (URDU_MARKERS.some((m) => raw.includes(m))) code = 'ur';
      else if (PERSIAN_MARKERS.some((m) => raw.includes(m))) code = 'fa';
    }
    const entry = LANGUAGE_MAP.get(code) ?? LANGUAGE_MAP.get('en')!;
    return {
      code: entry.code,
      script: entry.script,
      rtl: entry.rtl,
      isBanglish: false,
      isMixed: hasLatin || matches.length > 1,
      supportTier: entry.supportTier,
      bcp47: entry.bcp47,
    };
  }

  const words = raw
    .split(/\s+/)
    .map((w) => w.replace(/^[.,!?;:"'()]+|[.,!?;:"'()]+$/g, '').toLowerCase())
    .filter(Boolean);
  const banglishHits = words.filter((w) => BANGLISH_TOKENS.has(w)).length;
  if (banglishHits >= 1 && (banglishHits / Math.max(1, words.length) >= 0.2 || banglishHits >= 2)) {
    const bn = LANGUAGE_MAP.get('bn')!;
    return {
      code: 'bn',
      script: 'latin',
      rtl: false,
      isBanglish: true,
      isMixed: true,
      supportTier: bn.supportTier,
      bcp47: bn.bcp47,
    };
  }

  const fallback =
    raw.length <= 6 && getLanguageEntry(preferredLanguage)
      ? getLanguageEntry(preferredLanguage)!
      : LANGUAGE_MAP.get('en')!;
  return {
    code: fallback.code,
    script: fallback.script,
    rtl: fallback.rtl,
    isBanglish: false,
    isMixed: false,
    supportTier: fallback.supportTier,
    bcp47: fallback.bcp47,
  };
}

export function normalizeSpeechTranscript(raw: string, languageHint?: string): string {
  const cleaned = normalizeUnicodeDigits(String(raw || '').trim())
    .replace(/\b(?:bdt|tk|taka)\s*(\d)/gi, 'BDT $1')
    .replace(/\s+/g, ' ')
    .trim();
  if (!cleaned) return '';
  if (/[.?!।]$/.test(cleaned)) return cleaned;
  const detected = detectOfflineLanguage(cleaned, languageHint);
  const isQuestion = /^(?:what|where|when|how|which|who|can|do|is|are|show|কত|কোথায়|কোথায়|কি|কী|কেন|কখন|কোন)/i.test(
    cleaned,
  );
  if (isQuestion) return `${cleaned}?`;
  return `${cleaned}${detected.code === 'bn' && !detected.isBanglish ? '।' : '.'}`;
}

export function translateLocalPhrase(
  text: string,
  targetLang: 'bn' | 'en',
): { translated: string; matched: boolean; source: string } {
  const raw = String(text || '').trim();
  if (!raw) return { translated: '', matched: false, source: 'en' };
  const detected = detectOfflineLanguage(raw);
  if (targetLang === 'bn' && detected.isBanglish) {
    return { translated: normalizeBanglishText(raw), matched: true, source: 'banglish' };
  }
  if (targetLang === 'bn') {
    let out = raw;
    let matched = false;
    for (const [en, bn] of EN_TO_BN_PHRASES) {
      const re = new RegExp(`\\b${en.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\b`, 'gi');
      if (re.test(out)) {
        out = out.replace(re, bn);
        matched = true;
      }
    }
    return { translated: out, matched, source: detected.code };
  }
  let out = raw;
  let matched = false;
  for (const [en, bn] of EN_TO_BN_PHRASES) {
    if (out.includes(bn)) {
      out = out.split(bn).join(en);
      matched = true;
    }
  }
  return { translated: out, matched, source: detected.code };
}

/** Safe recursive-descent arithmetic evaluator (zero `eval` / `Function`). */
function evaluateSafeArithmetic(expr: string): number | null {
  const tokens = expr.match(/\d+(?:\.\d+)?|[+\-*/()%]/g);
  if (!tokens || tokens.join('') !== expr.replace(/\s+/g, '')) return null;
  if (tokens.length > 48) return null;

  let pos = 0;
  const peek = () => tokens[pos];
  const consume = () => tokens[pos++];

  const parseExpr = (): number | null => {
    let left = parseTerm();
    if (left === null) return null;
    while (peek() === '+' || peek() === '-') {
      const op = consume();
      const right = parseTerm();
      if (right === null) return null;
      left = op === '+' ? left + right : left - right;
    }
    return left;
  };

  const parseTerm = (): number | null => {
    let left = parseFactor();
    if (left === null) return null;
    while (peek() === '*' || peek() === '/' || peek() === '%') {
      const op = consume();
      const right = parseFactor();
      if (right === null) return null;
      if ((op === '/' || op === '%') && right === 0) return null;
      left = op === '*' ? left * right : op === '/' ? left / right : left % right;
    }
    return left;
  };

  const parseFactor = (): number | null => {
    const tok = peek();
    if (!tok) return null;
    if (tok === '+' || tok === '-') {
      consume();
      const val = parseFactor();
      return val === null ? null : tok === '-' ? -val : val;
    }
    if (tok === '(') {
      consume();
      const inner = parseExpr();
      if (inner === null || consume() !== ')') return null;
      return inner;
    }
    if (/^\d+(?:\.\d+)?$/.test(tok)) {
      consume();
      const num = Number(tok);
      return Number.isFinite(num) ? num : null;
    }
    return null;
  };

  const result = parseExpr();
  if (result === null || pos !== tokens.length || !Number.isFinite(result)) return null;
  return Math.round(result * 10000) / 10000;
}

export function computeLocalMathOrDiscount(rawInput: string): LocalCalculationResult | null {
  const text = normalizeUnicodeDigits(String(rawInput || '').trim());
  if (!text) return null;

  // Discount patterns: "20% off 1500", "20% discount on 1500", "discount 20% on 1500"
  const discountMatch =
    text.match(/(\d+(?:\.\d+)?)\s*%\s*(?:off|discount|ছাড়)\s*(?:on|of|from)?\s*(?:bdt|tk|৳|\$)?\s*(\d+(?:,\d{3})*(?:\.\d+)?)/i) ??
    text.match(/(?:discount|ছাড়)\s*(\d+(?:\.\d+)?)\s*%\s*(?:on|of|from)?\s*(?:bdt|tk|৳|\$)?\s*(\d+(?:,\d{3})*(?:\.\d+)?)/i);
  if (discountMatch) {
    const pct = Number(discountMatch[1]);
    const price = Number(discountMatch[2].replace(/,/g, ''));
    if (Number.isFinite(pct) && Number.isFinite(price) && pct >= 0 && pct <= 100 && price >= 0) {
      const savings = Math.round(((price * pct) / 100) * 100) / 100;
      const finalPrice = Math.round((price - savings) * 100) / 100;
      return {
        expression: `${price} - ${pct}%`,
        value: finalPrice,
        kind: 'discount',
        formatted: `${pct}% off ${price.toLocaleString()} saves **${savings.toLocaleString()}** — final total: **${finalPrice.toLocaleString()}** (calculated offline).`,
      };
    }
  }

  // Percentage patterns: "15% of 2000"
  const pctMatch = text.match(/(\d+(?:\.\d+)?)\s*%\s*of\s*(?:bdt|tk|৳|\$)?\s*(\d+(?:,\d{3})*(?:\.\d+)?)/i);
  if (pctMatch) {
    const pct = Number(pctMatch[1]);
    const base = Number(pctMatch[2].replace(/,/g, ''));
    if (Number.isFinite(pct) && Number.isFinite(base)) {
      const val = Math.round(((base * pct) / 100) * 10000) / 10000;
      return {
        expression: `${pct}% of ${base}`,
        value: val,
        kind: 'percentage',
        formatted: `${pct}% of ${base.toLocaleString()} = **${val.toLocaleString()}** (calculated offline).`,
      };
    }
  }

  // Direct arithmetic (optionally prefixed with "calculate", "what is", "compute")
  const cleanedExpr = text
    .replace(/^(?:what\s+is|calculate|compute|solve|eval|evaluate)\s+/i, '')
    .replace(/[?=]+$/g, '')
    .replace(/×/g, '*')
    .replace(/÷/g, '/')
    .replace(/,/g, '')
    .trim();

  if (!/^[0-9+\-*/().%\s]+$/.test(cleanedExpr) || !/[+\-*/%]/.test(cleanedExpr)) {
    return null;
  }

  const value = evaluateSafeArithmetic(cleanedExpr);
  if (value === null) return null;
  return {
    expression: cleanedExpr,
    value,
    kind: 'arithmetic',
    formatted: `${cleanedExpr} = **${value.toLocaleString()}** (calculated offline).`,
  };
}
