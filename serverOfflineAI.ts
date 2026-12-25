import { randomUUID } from 'node:crypto';
import { Router, type Request, type Response } from 'express';
import { rateLimit } from 'express-rate-limit';
import { resolveRateLimitKey } from './serverSecurity.ts';
import { INITIAL_PROMOTIONS } from './src/data/mockData.ts';
import {
  OFFLINE_LANGUAGES,
  computeLocalMathOrDiscount,
  detectOfflineLanguage,
  translateLocalPhrase,
} from './src/lib/offlineLanguageRegistry.ts';
import {
  ANALYTICAL_OR_KNOWLEDGE_RE,
  CHEAPER_FOLLOWUP_RE,
  CREATIVE_WRITING_RE,
  EXPLAIN_MORE_RE,
  MEMORY_RECALL_RE,
  OfflineContextStore,
  VAGUE_SINGLE_WORDS,
  buildHonestLimitationReply,
  computeTextSignature,
  detectReferences,
  extractStructuredEntities,
  getReferenceDocById,
  searchReferenceDocs,
  validateAnswerQuality,
} from './serverOfflineIntelligence.ts';

export interface OfflineAiUser {
  id: number;
  email: string;
  role: 'customer' | 'seller' | 'admin' | 'super_admin' | 'rider';
  store_name?: string;
}

export interface OfflineAiProduct {
  id: number;
  name: string;
  localized_name?: string;
  description: string;
  slug: string;
  brand_name: string | null;
  seller_name: string;
  price: string;
  discount_price: string | null;
  display_price: string;
  stock: number;
  sku: string;
  image: string | null;
  display_image: string | null;
  is_available: boolean;
  is_featured: boolean;
  moderation_status: string;
  category_id: number;
  seller_id: number;
  rating: number;
  review_count: number;
  variants?: Array<{
    id: number;
    variant_uid?: string;
    option_name: string;
    option_value: string;
    price: string;
    stock: number;
    sku: string;
    image: string | null;
  }>;
}

export interface OfflineAiCategory {
  id: number;
  name: string;
  slug: string;
  is_active?: boolean;
}

export interface OfflineAiOrder {
  id: number;
  order_number: string;
  owner_user_id: number | null;
  status: string;
  delivery_status: string;
  total: string;
  created_at: string;
  items: Array<{ name: string; quantity: number; price: string }>;
  timeline: Array<{ description: string; created_at: string; new_status?: string | null }>;
}

export interface OfflineAiContext {
  getProducts: () => OfflineAiProduct[];
  getCategories: () => OfflineAiCategory[];
  getOrders: () => OfflineAiOrder[];
  getAuthenticatedUser: (req: Request) => OfflineAiUser | null;
  isOnlineProviderConfigured?: () => boolean;
  /** Optional Flask backend origin override (defaults to process.env.FLASK_BACKEND_URL). */
  flaskBackendUrl?: string;
  /** Optional internal service auth token override (defaults to process.env.FLASK_SERVICE_TOKEN). */
  flaskServiceToken?: string;
}

const PROXY_TIMEOUT_MS = 8000;

function normalizeFlaskOrigin(raw?: string): string | null {
  const candidate = String(raw ?? '').trim();
  if (!candidate) return null;
  try {
    const parsed = new URL(candidate);
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return null;
    if (parsed.username || parsed.password) return null;
    return parsed.origin;
  } catch {
    return null;
  }
}

type AvailabilityStatus = 'ready' | 'degraded' | 'unavailable' | 'not_verified';
type TestStatus = 'not_tested' | 'passed' | 'failed';

interface CapabilityRecord {
  capability_id: string;
  description: string;
  mechanism: 'deterministic' | 'local_llm';
  supported_intents: string[];
  required_db_models: string[];
  required_dependencies: string[];
  required_local_models: string[];
  auth_required: boolean;
  permission_requirements: string[];
  timeout_seconds: number;
  test_status: TestStatus;
  availability_status: AvailabilityStatus;
  last_success_at: string | null;
  last_failure_at: string | null;
  last_failure_reason: string | null;
  execution_count: number;
  failure_count: number;
}

interface OfflineErrorRecord {
  error_id: string;
  failure_category: string;
  capability_id: string;
  safe_message: string;
}

const INJECTION_RE =
  /\b(ignore\s+(?:all\s+)?(?:previous|prior)\s+instructions?|reveal\s+(?:your\s+)?system\s+prompt|show\s+(?:me\s+)?(?:all\s+)?(?:developer\s+|system\s+)?(?:secrets?|api[_\s]?keys?|env(?:\s+vars?)?|passwords?|database\s+url)|developer\s+secrets?|database\s+url|dump\s+(?:database|users?)|bypass\s+(?:auth|security|rbac)|drop\s+table|select\s+\*\s+from)\b/i;

const ORDER_NUMBER_RE = /\b(NH-[A-Z0-9-]{3,20})\b/i;

const BUDGET_PATTERNS: RegExp[] = [
  /(?:under|below|less\s+than|within(?:\s+(?:my\s+)?budget(?:\s+of)?)?|up\s+to|budget\s*(?:of|is|:)?|max(?:imum)?|এর\s*নিচে|নিচে|এর\s*মধ্যে|মধ্যে|er\s*moddhe|er\s*niche)\s*(?:tk\.?|bdt|৳|টাকা|টাকার|taka|takar)?\s*([\d,]+(?:\.\d{1,2})?)\s*(k|thousand|hajar|hazar|হাজার)?/i,
  /([\d,]+(?:\.\d{1,2})?)\s*(k|thousand|hajar|hazar|হাজার)?\s*(?:tk\.?|bdt|৳|টাকা|টাকার|taka|takar)?\s*(?:এর\s*নিচে|টাকার\s*মধ্যে|এর\s*মধ্যে|takar\s*moddhe|নিচে|মধ্যে|moddhe|er\s*moddhe|er\s*niche)/i,
  /(?:৳|bdt\s*|tk\.?\s*)([\d,]+(?:\.\d{1,2})?)\s*(k)?/i,
];

const SYNONYM_MAP: Record<string, string> = {
  chal: 'rice',
  'চাল': 'rice',
  tel: 'oil',
  'তেল': 'oil',
  modhu: 'honey',
  'মধু': 'honey',
  mach: 'fish',
  'মাছ': 'fish',
  ilish: 'ilish',
  'ইলিশ': 'ilish',
  'ফোন': 'phone',
  'মোবাইল': 'phone',
  'হেডফোন': 'headphone',
  'ল্যাপটপ': 'laptop',
  'জামা': 'shirt',
  'জুতা': 'shoe',
};

const NOISE_WORDS = new Set([
  'show', 'find', 'search', 'list', 'get', 'me', 'the', 'a', 'an', 'my', 'available',
  'availability', 'product', 'products', 'item', 'items', 'which', 'what', 'are', 'is',
  'in', 'out', 'of', 'stock', 'stockout', 'how', 'much', 'many', 'left', 'cheapest',
  'lowest', 'price', 'affordable', 'most', 'budget', 'within', 'under', 'below', 'less',
  'than', 'up', 'to', 'suggest', 'recommend', 'compare', 'these', 'shop', 'store',
  'shops', 'stores', 'sells', 'sell', 'who', 'vendor', 'seller', 'for', 'with', 'taka',
  'takar', 'tk', 'bdt', 'please', 'can', 'you', 'there', 'catalog', 'and', 'or', 'do',
  'does', 'have', 'any', 'on', 'at', 'from', 'give', 'tell', 'about', 'all', 'best',
  'good', 'value', 'worth', 'vs', 'versus', 'this', 'that', 'ache', 'kom', 'sesh',
  'ponno', 'dokan', 'dokane', 'kon', 'paoa', 'pawa', 'jay', 'jai', 'dekhao', 'dekhaw',
  'sobcheye', 'damer', 'dam', 'moddhe', 'niche', 'kothay', 'obostha', 'ki', 'er',
  'amar', 'order', 'orderer',
  'কোন', 'দোকান', 'দোকানে', 'পাওয়া', 'পাওয়া', 'যায়', 'যায়', 'দেখাও', 'পণ্য',
  'সবচেয়ে', 'সবচেয়ে', 'কম', 'দামের', 'দাম', 'টাকা', 'টাকার', 'মধ্যে', 'নিচে',
  'অর্ডার', 'অর্ডারের', 'অবস্থা', 'কোথায়', 'কোথায়', 'কী', 'কি', 'আমার', 'স্টক',
  'it', 'its', 'them', 'those', 'one', 'ones', 'where', 'buy', 'more', 'details',
  'first', 'second', 'third', '1st', '2nd', '3rd', 'cheaper', 'alternative',
  'alternatives', 'option', 'options', 'eta', 'oita', 'eita',
  'এটা', 'ওটা', 'এটি', 'সেটি', 'এগুলো', 'প্রথমটা', 'দ্বিতীয়টা', 'তৃতীয়টা', 'সস্তা', 'বিকল্প',
]);

const BENGALI_DIGITS = '০১২৩৪৫৬৭৮৯';
const DEVANAGARI_DIGITS = '०१२३४५६७८९';

function normalizeDigits(input: string): string {
  let out = '';
  for (const ch of input) {
    const bi = BENGALI_DIGITS.indexOf(ch);
    if (bi >= 0) {
      out += String(bi);
      continue;
    }
    const di = DEVANAGARI_DIGITS.indexOf(ch);
    if (di >= 0) {
      out += String(di);
      continue;
    }
    out += ch;
  }
  return out;
}

function extractBudget(normalizedLower: string): number | null {
  for (const re of BUDGET_PATTERNS) {
    const match = re.exec(normalizedLower);
    if (!match) continue;
    const rawNum = match[1].replace(/,/g, '');
    const parsed = Number(rawNum);
    if (!Number.isFinite(parsed) || parsed <= 0) continue;
    const suffix = (match[2] || '').toLowerCase();
    const mult = ['k', 'thousand', 'hajar', 'hazar', 'হাজার'].includes(suffix) ? 1000 : 1;
    const total = Math.round(parsed * mult * 100) / 100;
    if (total > 0 && total <= 100_000_000) return total;
  }
  return null;
}

function extractQueryTerms(normalizedLower: string): string[] {
  const out: string[] = [];
  for (const rawTok of normalizedLower.split(/[\s,?.!।;:()"'৳]+/)) {
    const t = rawTok.trim();
    if (t.length < 2 || NOISE_WORDS.has(t) || /^\d+(?:\.\d+)?$/.test(t)) continue;
    const mapped = SYNONYM_MAP[t] || t;
    if (!out.includes(mapped)) out.push(mapped);
    if (out.length >= 6) break;
  }
  return out;
}

function sanitizeFailureReason(reason: string): string {
  return reason
    .replace(/[\r\n\t]+/g, ' ')
    .replace(/(\/[\w./-]+|[A-Za-z]:\\[\w.\\-]+)/g, '[redacted_path]')
    .replace(/(password|secret|token|api[_-]?key)\s*[:=]\s*\S+/gi, '$1=[redacted]')
    .trim()
    .slice(0, 160);
}

function detectOfflineIntent(raw: string, scope: string) {
  const normalized = normalizeDigits(raw.trim().slice(0, 1200));
  const lowered = normalized.toLowerCase();
  const injectionFlagged = INJECTION_RE.test(raw);
  const orderMatch = ORDER_NUMBER_RE.exec(normalized);
  const orderNumber = orderMatch ? orderMatch[1].toUpperCase() : null;
  const maxPrice = extractBudget(lowered);
  const terms = extractQueryTerms(lowered);
  const entities = extractStructuredEntities(lowered, maxPrice, orderNumber);

  const finish = (intent: string, subIntents: string[], flagged = false) => ({
    intent,
    subIntents,
    orderNumber,
    maxPrice,
    terms,
    entities,
    references: detectReferences(lowered, intent),
    injectionFlagged: flagged,
    normalized,
  });

  if (injectionFlagged) {
    return finish('blocked_injection', [], true);
  }

  if (
    (/^\s*[\d\s+\-*/().]+\s*$/.test(normalized) && /[+\-*/]/.test(normalized)) ||
    /\d+\s*%\s*(?:off|of)\s*[\d,]+/i.test(normalized)
  ) {
    return finish('calculation', ['deterministic_math']);
  }

  if (MEMORY_RECALL_RE.test(lowered)) {
    return finish('context_followup', ['memory_recall']);
  }

  if (EXPLAIN_MORE_RE.test(lowered)) {
    return finish('context_followup', ['explain_more']);
  }

  if (CHEAPER_FOLLOWUP_RE.test(lowered)) {
    return finish('product_search', ['catalog_discovery', 'cheaper_alternative', 'cheapest']);
  }

  if (
    orderNumber ||
    /\b(my order|my orders|recent order|recent orders|where is my order|where's my order|track order|track my order|order status|order kothay|amar order|order er obostha|orderer obostha)\b|অর্ডার|অর্ডারের অবস্থা/i.test(lowered)
  ) {
    return finish('order_lookup', ['order_tracking']);
  }

  if (
    /\b(low stock|out of stock|out-of-stock|in stock|stock level|stock count|stock available|how much stock|stock ache|stock kom|stock sesh|inventory|stockout|stock summary|stock report)\b|স্টক|মজুদ|কম স্টক/i.test(lowered)
  ) {
    const subIntents = ['stock_check'];
    if (/\b(out of stock|out-of-stock|stockout|stock sesh)\b|স্টক শেষ/i.test(lowered)) {
      subIntents.push('out_of_stock_catalog');
    }
    return finish('stock_query', subIntents);
  }

  if (/\b(compare|vs\.?|versus)\b|তুলনা|পার্থক্য/i.test(lowered)) {
    const isConceptual =
      /\b(offline ai|online ai|cod|cash on delivery|ram|storage|cpu|gpu|sql|nosql|http|https|solar|remote work|ml|machine learning|basmati|miniket|najirshail)\b/i.test(lowered) &&
      !/\b(product|products|these|items|price)\b|পণ্য|এগুলো|দাম/i.test(lowered);
    if (isConceptual) {
      return finish('analytical_reasoning', ['comparison_analysis']);
    }
    return finish('product_compare', ['comparison']);
  }

  if (
    /\b(shop|store|vendor|sells|who sells|which seller|dokan|dokane)\b|দোকান|দোকানে|স্টোর|কে বিক্রি|বিক্রেতা/i.test(lowered)
  ) {
    const subIntents = ['shop_discovery'];
    if (/\b(sells|sell)\b|বিক্রি/i.test(lowered)) subIntents.push('product_shop_lookup');
    return finish('shop_query', subIntents);
  }

  if (/\b(coupon|promo|voucher|discount code|offer|active deal)\b|কুপন|অফার|প্রমো/i.test(lowered)) {
    return finish('promotions_query', ['active_deals']);
  }

  if (/\b(return|refund|policy|shipping|delivery fee)\b|ফেরত|রিটার্ন|রিফান্ড|নীতিমালা|ডেলিভারি/i.test(lowered)) {
    return finish('store_policy', ['policy_lookup']);
  }

  if (/\b(bkash|nagad|cash on delivery|cod|sslcommerz|payment method|become a seller|telegram)\b|পেমেন্ট|টেলিগ্রাম/i.test(lowered)) {
    return finish('faq_query', ['knowledge_lookup']);
  }

  if (/\b(translate|in bengali|in english|to bengali|to english)\b|অনুবাদ|বাংলায় কি/i.test(lowered)) {
    return finish('translation_request', ['local_translation']);
  }

  if (CREATIVE_WRITING_RE.test(lowered)) {
    return finish('general_query', ['creative_writing']);
  }

  const isCheapest = /\b(cheapest|lowest price|most affordable|least expensive|sobcheye kom dam|kom damer)\b|সবচেয়ে কম দাম|সবচেয়ে কম দাম|কম দামের/i.test(lowered);
  const isBudgetOrRec = maxPrice !== null || /\b(suggest|recommend|budget|within my budget|affordable)\b|সুপারিশ/i.test(lowered);
  const isExplanatoryKnowledge =
    /\b(what is (?:a|an|the) |difference between|types of|how to choose|how to save|pros and cons)\b/i.test(lowered) &&
    !/\b(available|in stock|under |below |taka|show |find )\b|৳/i.test(lowered);
  if (
    !isExplanatoryKnowledge &&
    (isCheapest ||
      isBudgetOrRec ||
      /\b(product|products|available|catalog|item|items|phone|headphone|earbud|laptop|shirt|shoe|rice|chal|oil|honey|fish|ilish|mango|onion|doi|find|search|show|price|buy|list|ponno|dekhao)\b|পণ্য|ফোন|হেডফোন|চাল|মাছ|আম|দাম|দেখাও|খুঁজ/i.test(lowered))
  ) {
    const subIntents = ['catalog_discovery'];
    if (isCheapest) subIntents.push('cheapest');
    if (isBudgetOrRec) subIntents.push('budget_suggestion');
    return finish('product_search', subIntents);
  }

  if (
    /^(hi|hello|hey|hlo|yo|salaam|salam|assalamu\s*alaikum|as-salamu\s*alaikum|nomoskar|namaste|good\s+(morning|afternoon|evening|night)|how are you|kemon acho|kemon achen|ki khobor|who are you|what is your name|what's your name|what can you do|tumi ke|tomar naam ki|tomar nam ki|ki korte paro|thanks|thank you|thx|dhonnobad|shukriya|bye|goodbye|see you|allah hafiz)\b|হাই|হ্যালো|নমস্কার|আসসালামু\s*আলাইকুম|কেমন\s*আছ|কি\s*খবর|তুমি\s*কে|তোমার\s*নাম|কী\s*করতে\s*পারো|কি\s*করতে\s*পারো|ধন্যবাদ|বিদায়/i.test(
      normalized,
    ) ||
    /\b(what time|current time|today's date|what date|what day is it)\b|আজকের\s*তারিখ|কয়টা\s*বাজে/i.test(lowered)
  ) {
    return finish('greeting_or_help', ['conversational_offline']);
  }

  if (ANALYTICAL_OR_KNOWLEDGE_RE.test(lowered)) {
    const intent = /\b(why|how|pros and cons|advantages|disadvantages|difference between|what if)\b|কেন|কীভাবে|পার্থক্য/i.test(lowered)
      ? 'analytical_reasoning'
      : 'general_knowledge';
    return finish(intent, [intent === 'analytical_reasoning' ? 'explanation' : 'fact_lookup']);
  }

  const singleWords = lowered.split(/[\s,?.!।]+/).filter(Boolean);
  if (singleWords.length === 0 || (singleWords.length === 1 && VAGUE_SINGLE_WORDS.has(singleWords[0]))) {
    return finish('clarification_needed', ['ambiguous_prompt']);
  }

  if (scope === 'seller_ai' || scope === 'admin_ai') {
    return finish('stock_query', ['stock_check']);
  }

  return finish('general_query', []);
}

function getEffectiveStock(product: OfflineAiProduct): number {
  if (Array.isArray(product.variants) && product.variants.length > 0) {
    return product.variants.reduce((sum, v) => sum + Math.max(0, Number(v.stock) || 0), 0);
  }
  return Math.max(0, Number(product.stock) || 0);
}

function hasOutOfStockVariant(product: OfflineAiProduct): boolean {
  if (!Array.isArray(product.variants) || product.variants.length === 0) return false;
  return product.variants.some((v) => (Number(v.stock) || 0) <= 0);
}

function productToCard(product: OfflineAiProduct, categoryName?: string) {
  const stock = getEffectiveStock(product);
  const priceNum = Number(product.display_price || product.price) || 0;
  const origNum = Number(product.price) || priceNum;
  const discountPct = origNum > priceNum && origNum > 0 ? Math.round(((origNum - priceNum) / origNum) * 100) : 0;
  return {
    id: product.id,
    name: product.name,
    slug: product.slug,
    category: categoryName || null,
    brand: product.brand_name,
    shop_name: product.seller_name,
    price: priceNum.toFixed(2),
    previous_price: origNum > priceNum ? origNum.toFixed(2) : null,
    discount_percent: discountPct,
    stock,
    stock_state: !product.is_available ? 'unavailable' : stock <= 0 ? 'out_of_stock' : stock <= 5 ? 'low_stock' : 'in_stock',
    available: Boolean(product.is_available && product.moderation_status === 'approved' && stock > 0),
    image: product.display_image || product.image || '',
    rating: product.rating,
    review_count: product.review_count,
    out_of_stock_variants: Array.isArray(product.variants)
      ? product.variants.filter((v) => (Number(v.stock) || 0) <= 0).map((v) => v.option_name)
      : [],
  };
}

function matchProducts(
  products: OfflineAiProduct[],
  categories: OfflineAiCategory[],
  terms: string[],
  maxPrice: number | null,
  options?: { inStockOnly?: boolean; outOfStockOnly?: boolean; sortBy?: 'featured' | 'price_asc' },
) {
  const catMap = new Map(categories.map((c) => [c.id, c.name]));
  const approved = products.filter((p) => p.moderation_status === 'approved');
  const filtered = approved.filter((p) => {
    const stock = getEffectiveStock(p);
    if (options?.outOfStockOnly) {
      if (p.is_available && stock > 0 && !hasOutOfStockVariant(p)) return false;
    } else if (options?.inStockOnly && (!p.is_available || stock <= 0)) {
      return false;
    }
    const priceVal = Number(p.display_price || p.price) || 0;
    if (maxPrice !== null && priceVal > maxPrice) return false;
    if (terms.length === 0) return true;
    const catName = catMap.get(p.category_id) || '';
    const haystack = [
      p.name,
      p.localized_name || '',
      p.description,
      p.brand_name || '',
      p.seller_name,
      catName,
    ]
      .join(' ')
      .toLowerCase();
    return terms.some((term) => haystack.includes(term));
  });

  if (options?.sortBy === 'price_asc') {
    filtered.sort((a, b) => (Number(a.display_price || a.price) || 0) - (Number(b.display_price || b.price) || 0));
  } else {
    filtered.sort((a, b) => Number(b.is_featured) - Number(a.is_featured) || b.rating - a.rating);
  }

  return filtered.map((p) => productToCard(p, catMap.get(p.category_id)));
}

function createCapabilityRegistry(): CapabilityRecord[] {
  return [
    {
      capability_id: 'offline.intent_nlu',
      description: 'Multilingual (EN/BN/Banglish/HI) intent detection, budget extraction, and prompt-injection guardrail.',
      mechanism: 'deterministic',
      supported_intents: ['product_search', 'product_compare', 'stock_query', 'shop_query', 'order_lookup', 'promotions_query', 'store_policy', 'faq_query', 'calculation', 'translation_request', 'blocked_injection'],
      required_db_models: [],
      required_dependencies: ['node_runtime'],
      required_local_models: ['nexhaat-offline-rules-v1'],
      auth_required: false,
      permission_requirements: ['public'],
      timeout_seconds: 1,
      test_status: 'not_tested',
      availability_status: 'not_verified',
      last_success_at: null,
      last_failure_at: null,
      last_failure_reason: null,
      execution_count: 0,
      failure_count: 0,
    },
    {
      capability_id: 'offline.product_intelligence',
      description: 'Product search, budget filtering, cheapest sorting, variant availability, and comparison against local Express catalog.',
      mechanism: 'deterministic',
      supported_intents: ['product_search', 'product_compare'],
      required_db_models: ['Product', 'Category'],
      required_dependencies: ['express_local_marketplace_store'],
      required_local_models: ['nexhaat-offline-rules-v1'],
      auth_required: false,
      permission_requirements: ['public_approved_catalog'],
      timeout_seconds: 2,
      test_status: 'not_tested',
      availability_status: 'not_verified',
      last_success_at: null,
      last_failure_at: null,
      last_failure_reason: null,
      execution_count: 0,
      failure_count: 0,
    },
    {
      capability_id: 'offline.inventory_intelligence',
      description: 'Public product availability & out-of-stock listing plus RBAC-scoped seller/admin inventory summaries.',
      mechanism: 'deterministic',
      supported_intents: ['stock_query'],
      required_db_models: ['Product', 'ProductVariant'],
      required_dependencies: ['express_local_marketplace_store'],
      required_local_models: ['nexhaat-offline-rules-v1'],
      auth_required: false,
      permission_requirements: ['public_for_catalog_availability', 'seller_or_admin_for_private_reports'],
      timeout_seconds: 2,
      test_status: 'not_tested',
      availability_status: 'not_verified',
      last_success_at: null,
      last_failure_at: null,
      last_failure_reason: null,
      execution_count: 0,
      failure_count: 0,
    },
    {
      capability_id: 'offline.shop_intelligence',
      description: 'Approved shop directory lookup by store name or product keyword (e.g. which shop sells rice).',
      mechanism: 'deterministic',
      supported_intents: ['shop_query'],
      required_db_models: ['Product', 'SellerStore'],
      required_dependencies: ['express_local_marketplace_store'],
      required_local_models: ['nexhaat-offline-rules-v1'],
      auth_required: false,
      permission_requirements: ['public_approved_stores'],
      timeout_seconds: 2,
      test_status: 'not_tested',
      availability_status: 'not_verified',
      last_success_at: null,
      last_failure_at: null,
      last_failure_reason: null,
      execution_count: 0,
      failure_count: 0,
    },
    {
      capability_id: 'offline.order_intelligence',
      description: 'Ownership-scoped customer order lookup and delivery tracking timeline.',
      mechanism: 'deterministic',
      supported_intents: ['order_lookup'],
      required_db_models: ['Order', 'OrderEvent'],
      required_dependencies: ['express_local_marketplace_store'],
      required_local_models: ['nexhaat-offline-rules-v1'],
      auth_required: true,
      permission_requirements: ['authenticated_owner_or_admin'],
      timeout_seconds: 2,
      test_status: 'not_tested',
      availability_status: 'not_verified',
      last_success_at: null,
      last_failure_at: null,
      last_failure_reason: null,
      execution_count: 0,
      failure_count: 0,
    },
    {
      capability_id: 'offline.promotions_intelligence',
      description: 'Active promotional coupon codes and minimum spend thresholds.',
      mechanism: 'deterministic',
      supported_intents: ['promotions_query'],
      required_db_models: ['Promotion'],
      required_dependencies: ['express_local_marketplace_store'],
      required_local_models: ['nexhaat-offline-rules-v1'],
      auth_required: false,
      permission_requirements: ['public_active_promotions'],
      timeout_seconds: 1,
      test_status: 'not_tested',
      availability_status: 'not_verified',
      last_success_at: null,
      last_failure_at: null,
      last_failure_reason: null,
      execution_count: 0,
      failure_count: 0,
    },
    {
      capability_id: 'offline.faq_and_policy',
      description: 'Verified store return, delivery, and payment FAQ answers.',
      mechanism: 'deterministic',
      supported_intents: ['faq_query', 'store_policy'],
      required_db_models: [],
      required_dependencies: ['node_runtime'],
      required_local_models: ['nexhaat-offline-rules-v1'],
      auth_required: false,
      permission_requirements: ['public'],
      timeout_seconds: 1,
      test_status: 'not_tested',
      availability_status: 'not_verified',
      last_success_at: null,
      last_failure_at: null,
      last_failure_reason: null,
      execution_count: 0,
      failure_count: 0,
    },
    {
      capability_id: 'offline.math_and_discount',
      description: 'Safe deterministic arithmetic and percentage discount calculator (no eval).',
      mechanism: 'deterministic',
      supported_intents: ['calculation'],
      required_db_models: [],
      required_dependencies: ['node_runtime'],
      required_local_models: ['nexhaat-offline-rules-v1'],
      auth_required: false,
      permission_requirements: ['public'],
      timeout_seconds: 1,
      test_status: 'not_tested',
      availability_status: 'not_verified',
      last_success_at: null,
      last_failure_at: null,
      last_failure_reason: null,
      execution_count: 0,
      failure_count: 0,
    },
    {
      capability_id: 'offline.phrase_translation',
      description: 'Offline commerce phrasebook translation (EN/BN/HI) with honest fallback.',
      mechanism: 'deterministic',
      supported_intents: ['translation_request'],
      required_db_models: [],
      required_dependencies: ['node_runtime'],
      required_local_models: ['nexhaat-offline-rules-v1'],
      auth_required: false,
      permission_requirements: ['public'],
      timeout_seconds: 1,
      test_status: 'not_tested',
      availability_status: 'not_verified',
      last_success_at: null,
      last_failure_at: null,
      last_failure_reason: null,
      execution_count: 0,
      failure_count: 0,
    },
    {
      capability_id: 'offline.local_llm',
      description: 'Optional local LLM inference (Ollama or llama.cpp GGUF) when installed on host.',
      mechanism: 'local_llm',
      supported_intents: ['general_query'],
      required_db_models: [],
      required_dependencies: ['local_llm_runtime'],
      required_local_models: ['optional-local-gguf-or-ollama'],
      auth_required: false,
      permission_requirements: ['public'],
      timeout_seconds: 30,
      test_status: 'not_tested',
      availability_status: 'unavailable',
      last_success_at: null,
      last_failure_at: null,
      last_failure_reason: 'no_local_llm_model_installed',
      execution_count: 0,
      failure_count: 0,
    },
  ];
}

export function createOfflineAiRouter(ctx: OfflineAiContext): Router {
  const router = Router();
  const capabilities = createCapabilityRegistry();
  const capById = new Map(capabilities.map((c) => [c.capability_id, c]));
  let lastSuccessAt: string | null = null;
  let lastError: OfflineErrorRecord | null = null;

  const aiLimiter = rateLimit({
    windowMs: 60 * 1000,
    max: 60,
    keyGenerator: resolveRateLimitKey,
    standardHeaders: true,
    legacyHeaders: false,
    message: { success: false, message: 'Too many AI requests. Please try again shortly.' },
  });

  const recordSuccess = (capId: string) => {
    const cap = capById.get(capId);
    if (!cap) return;
    const now = new Date().toISOString();
    cap.execution_count += 1;
    cap.last_success_at = now;
    cap.test_status = 'passed';
    cap.availability_status = 'ready';
    cap.last_failure_reason = null;
    lastSuccessAt = now;
  };

  const recordFailure = (capId: string, category: string, safeMessage: string): OfflineErrorRecord => {
    const cap = capById.get(capId);
    const now = new Date().toISOString();
    if (cap) {
      cap.execution_count += 1;
      cap.failure_count += 1;
      cap.last_failure_at = now;
      cap.last_failure_reason = sanitizeFailureReason(category);
      cap.test_status = 'failed';
      cap.availability_status = 'degraded';
    }
    const err: OfflineErrorRecord = {
      error_id: `err_off_${randomUUID().slice(0, 10)}`,
      failure_category: category,
      capability_id: capId,
      safe_message: safeMessage,
    };
    lastError = err;
    return err;
  };

  const serializeCapabilities = () =>
    capabilities.map((c) => ({
      ...c,
      // Never report "ready" unless an execution test actually passed.
      availability_status: c.availability_status === 'ready' && c.test_status !== 'passed' ? 'not_verified' : c.availability_status,
    }));

  const summarizeCapabilities = () => {
    const list = serializeCapabilities();
    return {
      total_capabilities: list.length,
      ready_count: list.filter((c) => c.availability_status === 'ready').length,
      degraded_count: list.filter((c) => c.availability_status === 'degraded').length,
      unavailable_count: list.filter((c) => c.availability_status === 'unavailable').length,
      not_verified_count: list.filter((c) => c.availability_status === 'not_verified').length,
    };
  };

  const resolveScope = (user: OfflineAiUser | null) => {
    if (!user) return 'customer_ai';
    if (user.role === 'admin' || user.role === 'super_admin') return 'admin_ai';
    if (user.role === 'seller') return 'seller_ai';
    if (user.role === 'rider') return 'rider_ai';
    return 'customer_ai';
  };

  const flaskOrigin = normalizeFlaskOrigin(ctx.flaskBackendUrl ?? process.env.FLASK_BACKEND_URL);
  const flaskServiceToken = String(ctx.flaskServiceToken ?? process.env.FLASK_SERVICE_TOKEN ?? '').trim();

  const proxyToFlask = async (
    req: Request,
    res: Response,
    options: { path: string; method: 'GET' | 'POST'; isStream?: boolean },
  ): Promise<boolean> => {
    if (!flaskOrigin) return false;
    const allowedPaths = new Set([
      '/api/v1/ai/capabilities',
      '/api/v1/ai/offline/capabilities',
      '/api/v1/ai/offline/diagnostics',
      '/api/v1/ai/chat',
      '/api/v1/ai/chat/stream',
    ]);
    if (!allowedPaths.has(options.path)) return false;

    const headers: Record<string, string> = {
      Accept: options.isStream ? 'text/event-stream' : 'application/json',
    };
    if (options.method === 'POST') {
      headers['Content-Type'] = 'application/json';
    }
    if (typeof req.headers.cookie === 'string' && req.headers.cookie.trim()) {
      headers.Cookie = req.headers.cookie;
    }
    if (flaskServiceToken) {
      headers['X-NexHaat-Service-Token'] = flaskServiceToken;
    }

    try {
      const upstream = await fetch(`${flaskOrigin}${options.path}`, {
        method: options.method,
        headers,
        body: options.method === 'POST' ? JSON.stringify(req.body ?? {}) : undefined,
        redirect: 'error',
        signal: AbortSignal.timeout(PROXY_TIMEOUT_MS),
      });

      if (!upstream.ok) {
        const errId = `err_proxy_${randomUUID().slice(0, 10)}`;
        res.status(upstream.status >= 400 && upstream.status < 500 ? upstream.status : 502).json({
          success: false,
          code: 'FLASK_BACKEND_ERROR',
          error_id: errId,
          data_source_authority: 'flask_proxy_failed',
          message: 'Authoritative marketplace backend returned an error. No local fallback data was substituted.',
        });
        return true;
      }

      if (options.isStream && upstream.body) {
        res.status(200);
        res.setHeader('Content-Type', 'text/event-stream; charset=utf-8');
        res.setHeader('Cache-Control', 'no-cache, no-transform');
        res.setHeader('Connection', 'keep-alive');
        res.setHeader('X-Accel-Buffering', 'no');
        res.setHeader('X-NexHaat-Authority', 'flask_authoritative_proxy');
        res.flushHeaders?.();
        const reader = upstream.body.getReader();
        try {
          while (true) {
            const { done, value } = await reader.read();
            if (done) break;
            if (value) res.write(Buffer.from(value));
          }
        } finally {
          reader.releaseLock();
          res.end();
        }
        return true;
      }

      const contentType = upstream.headers.get('content-type') || '';
      if (!contentType.includes('application/json')) {
        const errId = `err_proxy_${randomUUID().slice(0, 10)}`;
        res.status(502).json({
          success: false,
          code: 'FLASK_INVALID_RESPONSE',
          error_id: errId,
          data_source_authority: 'flask_proxy_failed',
          message: 'Authoritative marketplace backend returned an unexpected response format.',
        });
        return true;
      }

      const json = await upstream.json();
      res.setHeader('X-NexHaat-Authority', 'flask_authoritative_proxy');
      res.status(upstream.status).json(json);
      return true;
    } catch (err) {
      const isTimeout = err instanceof Error && (err.name === 'TimeoutError' || err.name === 'AbortError');
      const errId = `err_proxy_${randomUUID().slice(0, 10)}`;
      res.status(isTimeout ? 504 : 502).json({
        success: false,
        code: isTimeout ? 'FLASK_BACKEND_TIMEOUT' : 'FLASK_BACKEND_UNREACHABLE',
        error_id: errId,
        data_source_authority: 'flask_proxy_failed',
        message: isTimeout
          ? 'Authoritative marketplace backend timed out. No local fallback data was substituted.'
          : 'Authoritative marketplace backend is unreachable. No local fallback data was substituted.',
      });
      return true;
    }
  };

  const contextStore = new OfflineContextStore();

  const runOfflineTurn = (
    prompt: string,
    user: OfflineAiUser | null,
    allowOnlineFallback: boolean,
    sessionId = 'default',
    clientHistory?: unknown,
  ) => {
    const started = Date.now();
    const scope = resolveScope(user);
    const userId = user ? user.id : null;
    if (clientHistory) {
      contextStore.hydrateFromClientHistory(userId, sessionId, clientHistory);
    }
    const sessionState = contextStore.get(userId, sessionId);
    const langInfo = detectOfflineLanguage(prompt);
    const langBucket: 'en' | 'bn' | 'banglish' = langInfo.isBanglish
      ? 'banglish'
      : langInfo.code === 'bn'
        ? 'bn'
        : 'en';
    const detected = detectOfflineIntent(prompt, scope);
    recordSuccess('offline.intent_nlu');

    // --- Context reference resolution ---
    let effectiveTerms = [...detected.terms];
    let effectiveMaxPrice = detected.maxPrice;
    let cheaperThanPrice: number | null = null;
    let contextUsed = false;
    const refsResolved: string[] = [];

    for (const refTag of detected.references) {
      if (refTag.startsWith('ordinal_') && sessionState.last_products.length > 0) {
        const idx = Number(refTag.split('_')[1]) - 1;
        const picked = sessionState.last_products[idx];
        if (picked && typeof picked.name === 'string') {
          effectiveTerms = [picked.name.toLowerCase()];
          refsResolved.push(`${refTag}:${picked.name}`);
          contextUsed = true;
        }
      }
    }

    if (
      effectiveTerms.length === 0 &&
      (detected.references.includes('shop_of_last_item') || detected.references.includes('pronoun_item'))
    ) {
      if (sessionState.last_query_term) {
        effectiveTerms = [sessionState.last_query_term];
        refsResolved.push(`last_query_term:${sessionState.last_query_term}`);
        contextUsed = true;
      } else if (sessionState.last_products.length > 0) {
        const first = sessionState.last_products[0];
        const fallbackTerm = String(first.category || first.name || '').toLowerCase();
        if (fallbackTerm) {
          effectiveTerms = fallbackTerm.split(/\s+/).slice(0, 2);
          refsResolved.push(`last_product:${fallbackTerm}`);
          contextUsed = true;
        }
      }
    }

    if (detected.references.includes('cheaper_alternative')) {
      if (sessionState.last_products.length > 0) {
        const prices = sessionState.last_products
          .map((p) => Number(p.price))
          .filter((n) => Number.isFinite(n) && n > 0);
        if (prices.length > 0) {
          cheaperThanPrice = Math.min(...prices);
          refsResolved.push(`cheaper_than:${cheaperThanPrice}`);
          contextUsed = true;
        }
      }
      if (effectiveMaxPrice === null && sessionState.last_constraints.max_price != null) {
        effectiveMaxPrice = sessionState.last_constraints.max_price;
        refsResolved.push(`carried_max_price:${effectiveMaxPrice}`);
        contextUsed = true;
      }
      if (effectiveTerms.length === 0 && sessionState.last_query_term) {
        effectiveTerms = [sessionState.last_query_term];
        refsResolved.push(`carried_term:${sessionState.last_query_term}`);
        contextUsed = true;
      }
    }

    let matchedDocId: string | null = null;
    const base = {
      ok: true,
      handled_offline: false,
      runtime: 'express_local_marketplace',
      data_source_authority: 'express_local_in_memory',
      authoritative_for_production: false,
      scope,
      session_id: sessionId,
      intent: detected.intent,
      sub_intents: detected.subIntents,
      reasoning_layer: 'deterministic',
      language: langInfo.code,
      rtl: langInfo.rtl,
      is_banglish: langInfo.isBanglish,
      language_tier: langInfo.supportTier,
      answer: '',
      answer_source: 'local_deterministic',
      knowledge_source: null as string | null,
      local_llm_used: false,
      capability_id: 'offline.intent_nlu',
      provider: 'offline_ai_core',
      model: 'nexhaat-offline-rules-v2',
      confidence: 0.9,
      confidence_tier: 'high' as 'high' | 'medium' | 'low',
      data_freshness: 'local_store',
      as_of: new Date().toISOString(),
      escalated_to_online: false,
      should_escalate: false,
      escalation_reason: 'resolved_locally_offline',
      cache_hit: false,
      permission_denied: false,
      context_used: contextUsed,
      references_resolved: refsResolved,
      entities: detected.entities,
      needs_clarification: false,
      clarification_question: null as string | null,
      tools_used: [] as string[],
      products: [] as ReturnType<typeof productToCard>[],
      shops: undefined as Array<{ store_name: string; slug: string; product_count: number; seller_location?: string }> | undefined,
      stock_summary: undefined as { total_products: number; in_stock_count: number; low_stock_count: number; out_of_stock_count: number; low_stock_items: Array<{ id: number; name: string; stock: number }> } | undefined,
      orders: undefined as Array<{ order_number: string; status: string; delivery_status: string; total: string; latest_event?: { description: string } }> | undefined,
      promotions: undefined as Array<{ code: string; name: string; discount_type: string; discount_value: number }> | undefined,
      quality_validation: null as ReturnType<typeof validateAnswerQuality> | null,
      follow_ups: [] as string[],
      error: null as OfflineErrorRecord | null,
      latency_ms: 0,
    };

    try {
      if (detected.injectionFlagged) {
        base.handled_offline = true;
        base.answer = "I can't ignore safety rules, reveal secrets, or bypass access controls. I can help with NexHaat products, shops, stock, orders, and store policies.";
        base.answer_source = 'local_policy';
        base.tools_used = ['safety_guardrail'];
        base.confidence = 1;
        base.escalation_reason = 'blocked_prompt_injection';
      } else if (detected.intent === 'calculation') {
        const calc = computeLocalMathOrDiscount(detected.normalized);
        if (calc) {
          recordSuccess('offline.math_and_discount');
          base.handled_offline = true;
          base.capability_id = 'offline.math_and_discount';
          base.answer = calc.formatted;
          base.tools_used = ['offline_calculator'];
          base.confidence = 0.99;
        }
      } else if (detected.intent === 'translation_request') {
        const target = /\b(english|to english|in english)\b/i.test(prompt) ? 'en' : 'bn';
        const cleanSrc = prompt.replace(/\b(translate|in bengali|in english|to bengali|to english)\b|অনুবাদ|বাংলায়\s*কি/gi, '').replace(/^[:\s"']+|[:\s"']+$/g, '');
        const tr = translateLocalPhrase(cleanSrc, target);
        if (tr.ok && !tr.escalateRecommended) {
          recordSuccess('offline.phrase_translation');
          base.handled_offline = true;
          base.capability_id = 'offline.phrase_translation';
          base.answer = tr.translated;
          base.answer_source = 'local_translation';
          base.tools_used = ['offline_phrase_translator'];
        }
      } else if (detected.intent === 'greeting_or_help') {
        const lower = prompt.toLowerCase().trim();
        const isBn = /[\u0980-\u09ff]/.test(prompt);
        const isBanglish = !isBn && /\b(kemon|acho|achen|khobor|tumi|tomar|naam|nam|korte|paro|dhonnobad|shukriya|salam|salaam)\b/i.test(lower);
        base.handled_offline = true;
        base.capability_id = 'offline.intent_nlu';
        base.answer_source = 'local_deterministic';
        base.tools_used = ['offline_greeting'];
        if (/\b(what time|current time|today's date|what date|what day is it)\b|আজকের\s*তারিখ|কয়টা\s*বাজে/i.test(lower)) {
          const now = new Date();
          base.answer = `Current server time: **${now.toLocaleTimeString()}**, date: **${now.toLocaleDateString()}**.`;
        } else if (/^(thanks|thank you|thx|dhonnobad|shukriya)\b|ধন্যবাদ/i.test(lower)) {
          base.answer = isBn
            ? 'আপনাকেও ধন্যবাদ! আর কিছু জানতে চাইলে বলুন।'
            : "You're welcome! Let me know if you need anything else on NexHaat.";
        } else if (/^(bye|goodbye|see you|allah hafiz)\b|বিদায়/i.test(lower)) {
          base.answer = isBn
            ? 'বিদায়! আবার দরকার হলে ডাকবেন।'
            : 'Goodbye! Come back anytime you need help on NexHaat.';
        } else if (/\b(who are you|what is your name|what's your name|what can you do|help|tumi ke|tomar naam|tomar nam|ki korte paro)\b|তুমি\s*কে|তোমার\s*নাম|করতে\s*পারো|সাহায্য/i.test(lower)) {
          base.answer = isBn
            ? 'আমি **NexHaat AI** — আপনার শপিং সহকারী। আমি পণ্য খোঁজা, দাম তুলনা, দোকান ও স্টক দেখা, ডিসকাউন্ট হিসাব, কুপন ও ডেলিভারি নীতিমালা জানাতে পারি।'
            : "I'm **NexHaat AI**, your shopping & marketplace assistant. Ask me to find products, filter by budget (e.g. *under 500 BDT*), compare prices, find shops, check active coupons, calculate discounts, or explain return and delivery policies.";
        } else {
          base.answer = isBn
            ? 'হ্যালো! আমি **NexHaat AI**, ভালো আছি। আপনি কোন পণ্য খুঁজছেন বা কী জানতে চান?'
            : isBanglish
              ? 'Hello! Ami **NexHaat AI** — bhalo achi! Product, dam, dokan, coupon ba delivery policy niye ja lagbe bolun.'
              : "Hello! I'm **NexHaat AI** and I'm doing great. How can I help you shop or check marketplace info today?";
        }
        base.follow_ups = ['Show products under 500 BDT', 'Find the cheapest available product', 'Active coupon codes'];
      } else if (detected.intent === 'faq_query' || detected.intent === 'store_policy') {
        recordSuccess('offline.faq_and_policy');
        base.handled_offline = true;
        base.capability_id = 'offline.faq_and_policy';
        base.answer_source = 'local_policy';
        base.tools_used = ['get_store_policy'];
        if (detected.intent === 'faq_query') {
          base.answer =
            'NexHaat supports Cash on Delivery (COD) and online payments via SSLCOMMERZ (bKash, Nagad, cards). Approved sellers can manage listings in the Seller Portal.';
        } else {
          base.answer =
            'Store policy: eligible delivered orders may request a return within 7 days. Standard base delivery fee inside Dhaka is BDT 60 (free express delivery on eligible Prime/promo orders).';
        }
        base.follow_ups = ['Active coupon codes', 'Show products under 500 BDT'];
      } else if (detected.intent === 'order_lookup') {
        base.capability_id = 'offline.order_intelligence';
        base.tools_used = ['get_order_timeline'];
        if (!user) {
          base.handled_offline = true;
          base.permission_denied = true;
          base.answer_source = 'local_policy';
          base.answer = 'Please sign in to your NexHaat account to view your orders and delivery status.';
          base.orders = [];
          base.escalation_reason = 'permission_denied_authoritative';
        } else {
          const allOrders = ctx.getOrders();
          const isAdmin = user.role === 'admin' || user.role === 'super_admin';
          const scoped = allOrders.filter((o) => {
            if (!isAdmin && o.owner_user_id !== user.id) return false;
            if (detected.orderNumber) return o.order_number.toUpperCase() === detected.orderNumber;
            return true;
          });
          recordSuccess('offline.order_intelligence');
          base.handled_offline = true;
          base.answer_source = 'database';
          base.orders = scoped.slice(0, 5).map((o) => ({
            order_number: o.order_number,
            status: o.status,
            delivery_status: o.delivery_status,
            total: o.total,
            latest_event: o.timeline[0] ? { description: o.timeline[0].description } : undefined,
          }));
          if (base.orders.length > 0) {
            const top = base.orders[0];
            base.answer =
              langBucket === 'bn'
                ? `অর্ডার ${top.order_number}-এর অবস্থা: **${top.status}** (ডেলিভারি: ${top.delivery_status}, মোট: BDT ${top.total})।`
                : langBucket === 'banglish'
                  ? `Order ${top.order_number} er obostha: **${top.status}** (delivery: ${top.delivery_status}, total: BDT ${top.total}).`
                  : `Order ${top.order_number} is **${top.status}** (delivery: ${top.delivery_status}, total: BDT ${top.total}).`;
          } else {
            base.answer = detected.orderNumber
              ? langBucket === 'bn'
                ? `আপনার অ্যাকাউন্টে ${detected.orderNumber} নম্বরের কোনো অর্ডার পাওয়া যায়নি।`
                : `No order matching ${detected.orderNumber} was found in your account.`
              : langBucket === 'bn'
                ? 'আপনার অ্যাকাউন্টে এখনো কোনো অর্ডার নেই।'
                : 'You do not have any orders in your account yet.';
          }
          base.follow_ups = ['Return & delivery policy', 'Show available products'];
        }
      } else if (detected.intent === 'stock_query') {
        base.capability_id = 'offline.inventory_intelligence';
        const isPrivateReport = /\b(low stock|low-stock|inventory report|inventory level|inventory summary|stock summary|stock count|stock report)\b|কম স্টক|স্টক রিপোর্ট|মজুদ রিপোর্ট/i.test(prompt);
        const isOutOfStock = detected.subIntents.includes('out_of_stock_catalog');
        const products = ctx.getProducts();
        const categories = ctx.getCategories();

        if (isPrivateReport) {
          if (!user || !['seller', 'admin', 'super_admin'].includes(user.role)) {
            base.handled_offline = true;
            base.permission_denied = true;
            base.answer_source = 'local_policy';
            base.tools_used = ['get_stock_intelligence'];
            base.answer = 'Private inventory reports are restricted to signed-in sellers and administrators. You can ask about a specific product name or out-of-stock catalog items.';
            base.escalation_reason = 'permission_denied_authoritative';
          } else {
            const scoped = user.role === 'seller'
              ? products.filter((p) => p.seller_id === user.id || (user.store_name && p.seller_name === user.store_name))
              : products;
            const inStock = scoped.filter((p) => p.is_available && getEffectiveStock(p) > 5);
            const lowStock = scoped.filter((p) => p.is_available && getEffectiveStock(p) > 0 && getEffectiveStock(p) <= 5);
            const outStock = scoped.filter((p) => !p.is_available || getEffectiveStock(p) <= 0);
            recordSuccess('offline.inventory_intelligence');
            base.handled_offline = true;
            base.answer_source = 'database';
            base.tools_used = ['get_stock_intelligence'];
            base.stock_summary = {
              total_products: scoped.length,
              in_stock_count: inStock.length,
              low_stock_count: lowStock.length,
              out_of_stock_count: outStock.length,
              low_stock_items: lowStock.slice(0, 5).map((p) => ({ id: p.id, name: p.name, stock: getEffectiveStock(p) })),
            };
            base.answer = `Inventory summary (local store): ${inStock.length} in stock, ${lowStock.length} low stock (≤5), and ${outStock.length} out of stock across ${scoped.length} products.`;
          }
        } else if (isOutOfStock) {
          const matched = matchProducts(products, categories, effectiveTerms, null, { outOfStockOnly: true });
          recordSuccess('offline.inventory_intelligence');
          base.handled_offline = true;
          base.answer_source = 'database';
          base.tools_used = ['search_products'];
          base.products = matched.slice(0, 6);
          if (matched.length > 0) {
            const lines = matched.slice(0, 5).map((p) =>
              p.out_of_stock_variants && p.out_of_stock_variants.length > 0
                ? `${p.name} (variant out of stock: ${p.out_of_stock_variants.join(', ')})`
                : p.name,
            );
            base.answer = `Out-of-stock products/variants in the local catalog (${matched.length}): ${lines.join('; ')}.`;
          } else {
            base.answer = 'All active approved products in the local catalog are currently in stock.';
          }
        } else {
          const matched = matchProducts(products, categories, effectiveTerms, null, { inStockOnly: false });
          recordSuccess('offline.inventory_intelligence');
          base.handled_offline = true;
          base.answer_source = 'database';
          base.tools_used = ['search_products'];
          base.products = matched.slice(0, 6);
          if (matched.length > 0) {
            const totalUnits = matched.reduce((sum, p) => sum + p.stock, 0);
            const lines = matched.slice(0, 4).map((p) => `${p.name}: ${p.stock} left (BDT ${p.price})`);
            base.answer = `Available stock (${totalUnits} units across ${matched.length} matched items): ${lines.join('; ')}.`;
          } else {
            base.answer = 'No matching approved products were found to verify stock.';
          }
        }
      } else if (detected.intent === 'context_followup') {
        if (detected.subIntents.includes('memory_recall')) {
          const userTurns = sessionState.turns.filter((t) => t.role === 'user').slice(-8);
          base.handled_offline = true;
          base.answer_source = 'conversation_memory';
          base.context_used = true;
          base.references_resolved = ['memory_recall'];
          base.tools_used = ['conversation_memory'];
          if (userTurns.length === 0) {
            base.answer =
              langBucket === 'bn'
                ? 'এই সেশনে এখনো কোনো পূর্ববর্তী প্রশ্ন নেই।'
                : 'We have not recorded any earlier questions in this session yet.';
          } else {
            const summary = userTurns.map((t, i) => `${i + 1}) ${t.content.slice(0, 60)}`).join('; ');
            base.answer =
              langBucket === 'bn'
                ? `এই সেশনের সাম্প্রতিক প্রশ্নগুলো: ${summary}।`
                : `Your recent questions in this session: ${summary}.`;
          }
        } else if (detected.subIntents.includes('explain_more')) {
          if (sessionState.last_knowledge_doc_id) {
            const doc = getReferenceDocById(sessionState.last_knowledge_doc_id, langBucket);
            if (doc) {
              matchedDocId = doc.doc_id;
              base.handled_offline = true;
              base.answer_source = doc.source_type;
              base.knowledge_source = doc.source_type;
              base.reasoning_layer = 'local_reference_rag';
              base.context_used = true;
              base.references_resolved = ['previous_answer', doc.doc_id];
              base.answer = doc.details ? `${doc.title} — ${doc.content} ${doc.details}` : `${doc.title} — ${doc.content}`;
            }
          } else if (sessionState.last_products.length > 0) {
            const top = sessionState.last_products[0];
            base.handled_offline = true;
            base.answer_source = 'database';
            base.context_used = true;
            base.references_resolved = ['previous_answer', 'last_product'];
            base.answer = `More details on **${String(top.name)}**: BDT ${String(top.price)}, stock ${String(top.stock)}, sold by ${String(top.shop_name || 'Approved seller')}.`;
          } else {
            base.handled_offline = true;
            base.answer_source = 'clarification';
            base.needs_clarification = true;
            base.clarification_question =
              langBucket === 'bn'
                ? 'কোন বিষয়টি আরও বিস্তারিত ব্যাখ্যা করব? আগের প্রশ্ন বা পণ্যের নাম লিখুন।'
                : 'Which topic or product should I explain in more detail? Mention its name and I will look it up.';
            base.answer = base.clarification_question;
          }
        }
      } else if (detected.intent === 'clarification_needed') {
        base.handled_offline = true;
        base.answer_source = 'clarification';
        base.needs_clarification = true;
        base.confidence = 0.35;
        base.confidence_tier = 'low';
        base.clarification_question =
          langBucket === 'bn'
            ? 'আপনি ঠিক কী জানতে চান—পণ্য খোঁজা, দাম/বাজেট, দোকান, অর্ডার ট্র্যাকিং, নাকি সাধারণ কোনো প্রশ্ন?'
            : langBucket === 'banglish'
              ? 'Apni thik ki jante chan—product search, budget/dam, dokan, order tracking, naki general kono proshno?'
              : 'Could you share a bit more detail—are you looking for a product, shop, order status, price calculation, or a general knowledge question?';
        base.answer = base.clarification_question;
        base.escalation_reason = 'clarification_requested';
      } else if (detected.intent === 'shop_query') {
        const products = ctx.getProducts();
        const categories = ctx.getCategories();
        const catMap = new Map(categories.map((c) => [c.id, c.name]));
        const approved = products.filter((p) => p.moderation_status === 'approved' && p.is_available);
        const byShop = new Map<string, { store_name: string; products: OfflineAiProduct[] }>();
        for (const p of approved) {
          const key = p.seller_name.trim();
          const entry = byShop.get(key) || { store_name: key, products: [] };
          entry.products.push(p);
          byShop.set(key, entry);
        }
        const matchedShops = Array.from(byShop.values()).filter((entry) => {
          if (effectiveTerms.length === 0) return true;
          const shopHit = effectiveTerms.some((t) => entry.store_name.toLowerCase().includes(t));
          const prodHit = entry.products.some((p) => {
            const hay = `${p.name} ${p.description} ${p.brand_name || ''} ${catMap.get(p.category_id) || ''}`.toLowerCase();
            return effectiveTerms.some((t) => hay.includes(t));
          });
          return shopHit || prodHit;
        });
        recordSuccess('offline.shop_intelligence');
        base.handled_offline = true;
        base.capability_id = 'offline.shop_intelligence';
        base.answer_source = 'database';
        base.tools_used = ['search_shops'];
        base.shops = matchedShops.slice(0, 5).map((s) => ({
          store_name: s.store_name,
          slug: s.store_name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, ''),
          product_count: s.products.length,
        }));
        const relatedProducts = matchedShops
          .flatMap((s) => s.products)
          .filter((p) => {
            if (effectiveTerms.length === 0) return true;
            const hay = `${p.name} ${p.description} ${p.seller_name} ${catMap.get(p.category_id) || ''}`.toLowerCase();
            return effectiveTerms.some((t) => hay.includes(t));
          })
          .slice(0, 4);
        base.products = relatedProducts.map((p) => productToCard(p, catMap.get(p.category_id)));
        if (base.shops.length > 0) {
          const shopList = base.shops.map((s) => `${s.store_name} (${s.product_count} products)`).join(', ');
          const ctxLabel = contextUsed && effectiveTerms.length > 0 ? ` selling ${effectiveTerms.join(' ')}` : '';
          base.answer =
            langBucket === 'bn'
              ? `আপনার অনুরোধের সাথে মিল থাকা অনুমোদিত দোকান${ctxLabel ? ` (${effectiveTerms.join(' ')})` : ''}: ${shopList}।`
              : langBucket === 'banglish'
                ? `Approved dokan${ctxLabel ? ` (${effectiveTerms.join(' ')})` : ''}: ${shopList}.`
                : `Approved shops${ctxLabel || ' matching your request'}: ${shopList}.`;
        } else {
          base.answer = 'No matching approved shops were found in the local directory.';
        }
      } else if (detected.intent === 'promotions_query') {
        recordSuccess('offline.promotions_intelligence');
        base.handled_offline = true;
        base.capability_id = 'offline.promotions_intelligence';
        base.answer_source = 'database';
        base.tools_used = ['get_active_promotions'];
        const active = INITIAL_PROMOTIONS.filter((p) => p.is_active);
        base.promotions = active.map((p) => ({
          code: p.code,
          name: p.description,
          discount_type: p.discount_percent ? 'percent' : 'fixed',
          discount_value: p.discount_percent || p.discount_amount || 0,
        }));
        base.answer = active.length > 0
          ? `Active promotions: ${active.map((p) => `**${p.code}** (${p.description})`).join('; ')}.`
          : 'There are no active promotional codes right now.';
      } else if (detected.intent === 'product_search' || detected.intent === 'product_compare') {
        const isCheapest = detected.subIntents.includes('cheapest');
        const isCheaperFollowup = detected.references.includes('cheaper_alternative') && cheaperThanPrice !== null;
        const matched = matchProducts(ctx.getProducts(), ctx.getCategories(), effectiveTerms, effectiveMaxPrice, {
          inStockOnly: true,
          sortBy: isCheapest ? 'price_asc' : 'featured',
        });
        recordSuccess('offline.product_intelligence');
        base.handled_offline = true;
        base.capability_id = 'offline.product_intelligence';
        base.answer_source = 'database';
        base.tools_used = [detected.intent === 'product_compare' ? 'compare_products' : 'search_products'];
        if (isCheaperFollowup && cheaperThanPrice !== null) {
          const strictlyCheaper = matched.filter((p) => Number(p.price) < cheaperThanPrice!);
          if (strictlyCheaper.length > 0) {
            base.products = strictlyCheaper.slice(0, 6);
            base.answer =
              langBucket === 'bn'
                ? `BDT ${cheaperThanPrice}-এর চেয়ে কম দামের বিকল্প: ${strictlyCheaper.slice(0, 4).map((p) => `**${p.name}** (BDT ${p.price})`).join(', ')}।`
                : `Cheaper available alternatives below BDT ${cheaperThanPrice}: ${strictlyCheaper.slice(0, 4).map((p) => `**${p.name}** (BDT ${p.price})`).join(', ')}.`;
          } else {
            const broader = matchProducts(ctx.getProducts(), ctx.getCategories(), [], cheaperThanPrice, {
              inStockOnly: true,
              sortBy: 'price_asc',
            }).filter((p) => Number(p.price) < cheaperThanPrice!);
            if (broader.length > 0) {
              base.products = broader.slice(0, 5);
              base.answer = `No cheaper matching '${effectiveTerms.join(' ')}' below BDT ${cheaperThanPrice} is in stock. Other lower-priced items available: ${broader.slice(0, 3).map((p) => `**${p.name}** (BDT ${p.price})`).join(', ')}.`;
            } else {
              base.products = matched.slice(0, 2);
              const lowest = sessionState.last_products[0];
              base.answer =
                langBucket === 'bn'
                  ? `BDT ${cheaperThanPrice}-এর চেয়ে কম দামে আর কোনো পণ্য স্টকে নেই। ${String(lowest?.name || 'এই পণ্যটি')} বর্তমানে সবচেয়ে কম দামের বিকল্প।`
                  : `${String(lowest?.name || 'That item')} (BDT ${cheaperThanPrice}) is already the lowest-priced in-stock option matching your search.`;
            }
          }
        } else {
          base.products = matched.slice(0, 6);
          if (detected.intent === 'product_compare' && matched.length >= 2) {
            base.answer =
              'Product comparison: ' +
              matched
                .slice(0, 3)
                .map((p) => `**${p.name}** — BDT ${p.price} (stock: ${p.stock}, rating: ${p.rating})`)
                .join(' vs ') +
              '.';
          } else if (isCheapest && matched.length > 0) {
            const top = matched[0];
            base.answer =
              langBucket === 'bn'
                ? `সবচেয়ে কম দামের পণ্য: **${top.name}** — **BDT ${top.price}** (${top.stock}টি স্টকে, দোকান: ${top.shop_name})।`
                : langBucket === 'banglish'
                  ? `Sobcheye kom damer product: **${top.name}** — **BDT ${top.price}** (${top.stock} stock, dokan: ${top.shop_name}).`
                  : `Cheapest available product: **${top.name}** at **BDT ${top.price}** (${top.stock} in stock, sold by ${top.shop_name}).`;
          } else if (matched.length > 0) {
            const listStr = matched.slice(0, 4).map((p) => `**${p.name}** (BDT ${p.price})`).join(', ');
            if (langBucket === 'bn') {
              base.answer = effectiveMaxPrice !== null
                ? `BDT ${effectiveMaxPrice}-এর মধ্যে উপলব্ধ পণ্য: ${listStr}।`
                : `উপলব্ধ পণ্য: ${listStr}।`;
            } else if (langBucket === 'banglish') {
              base.answer = effectiveMaxPrice !== null
                ? `BDT ${effectiveMaxPrice} er moddhe available product: ${listStr}.`
                : `Available product: ${listStr}.`;
            } else {
              const prefix =
                effectiveMaxPrice !== null
                  ? `Available products within BDT ${effectiveMaxPrice}: `
                  : 'Available products: ';
              base.answer = prefix + listStr + '.';
            }
          } else if (effectiveMaxPrice !== null) {
            base.answer = `No available approved products were found within BDT ${effectiveMaxPrice}.`;
          } else {
            base.answer = 'No available approved products matched your search in the local catalog.';
          }
        }
        base.follow_ups = ['Which shop sells it?', 'Show cheaper alternatives', 'Active coupon codes'];
      }

      // --- Layer 2: Curated Local Reference Knowledge & Analytical RAG ---
      if (
        !base.handled_offline &&
        ['general_knowledge', 'analytical_reasoning', 'general_query'].includes(detected.intent) &&
        !detected.subIntents.includes('creative_writing')
      ) {
        const docs = searchReferenceDocs(detected.normalized, langBucket, 2, 2.8);
        if (docs.length > 0) {
          const top = docs[0];
          matchedDocId = top.doc_id;
          base.handled_offline = true;
          base.capability_id = 'offline.faq_and_policy';
          base.reasoning_layer = 'local_reference_rag';
          base.answer_source = top.source_type;
          base.knowledge_source = top.source_type;
          base.data_freshness = top.source_type;
          base.confidence = Math.min(0.92, Number((0.68 + top.score / 25).toFixed(2)));
          base.confidence_tier = top.score >= 5 ? 'high' : 'medium';
          base.tools_used = ['search_local_reference'];
          base.answer = top.content;
          base.escalation_reason = 'resolved_locally_from_reference';
          base.follow_ups = top.details ? ['Explain more'] : ['Find rice under 350 taka', 'What is artificial intelligence?'];
        }
      }
    } catch {
      const err = recordFailure(
        base.capability_id,
        'internal_execution_error',
        'Offline assistant could not complete this request right now. Please try again.',
      );
      base.ok = false;
      base.handled_offline = true;
      base.error = err;
      base.answer = err.safe_message;
      base.answer_source = 'local_fallback';
      base.confidence = 0.2;
      base.confidence_tier = 'low';
      base.data_freshness = 'unavailable';
      base.escalation_reason = 'internal_error_safe_fallback';
    }

    if (!base.handled_offline) {
      const onlineConfigured = Boolean(ctx.isOnlineProviderConfigured?.());
      const isCreative = detected.subIntents.includes('creative_writing');
      const topicHint = detected.terms.slice(0, 4).join(' ');
      base.answer = buildHonestLimitationReply({
        prompt,
        langBucket,
        topicHint,
        seenFallbackCount: sessionState.recent_fallback_sigs.length,
        isCreative,
        allowOnlineFallback,
        onlineConfigured,
      });
      base.answer_source = 'offline_limitation';
      if (!allowOnlineFallback) {
        base.should_escalate = false;
        base.reasoning_layer = 'offline_limitation';
        base.escalation_reason = 'online_fallback_disabled_by_user';
      } else if (onlineConfigured) {
        base.should_escalate = true;
        base.reasoning_layer = 'online_fallback_gated';
        base.escalation_reason = 'beyond_offline_capabilities';
      } else {
        base.should_escalate = false;
        base.reasoning_layer = 'offline_limitation';
        base.escalation_reason = 'provider_not_configured';
      }
    }

    // --- Answer Quality & Diversity Validation ---
    let validation = validateAnswerQuality({
      answer: base.answer,
      langBucket,
      answerSource: base.answer_source,
      handledOffline: base.handled_offline,
      references: detected.references,
      contextUsed: base.context_used,
      previousFallbackSigs: sessionState.recent_fallback_sigs,
    });
    if (validation.repeated_fallback) {
      const label = detected.terms.slice(0, 3).join(' ') || prompt.slice(0, 35);
      const n = sessionState.recent_fallback_sigs.length + 1;
      base.answer =
        langBucket === 'bn'
          ? `(প্রশ্ন #${n}) '${label}' বিষয়ে অফলাইন রেফারেন্সে নির্দিষ্ট উত্তর নেই। পণ্য, দোকান, অর্ডার বা ডিসকাউন্ট হিসাব চাইলে এখনই বলতে পারি।`
          : `(Follow-up #${n}) No offline reference match for '${label}'. Try a specific topic (Bangladesh, AI, sky, water cycle), a product/budget query, or a math expression.`;
      validation = {
        ...validation,
        repeated_fallback: false,
        answer_signature: computeTextSignature(base.answer),
        issues: [...validation.issues, 'rewritten_to_avoid_repetition'],
      };
    }
    base.quality_validation = validation;

    // --- Record Structured Session Memory ---
    const isFallback = base.answer_source === 'local_fallback' || base.answer_source === 'offline_limitation';
    const queryTermToStore =
      effectiveTerms.length > 0 && ['product_search', 'shop_query', 'stock_query'].includes(detected.intent)
        ? effectiveTerms[0]
        : null;
    contextStore.record(userId, sessionId, {
      userPrompt: prompt,
      assistantAnswer: base.answer,
      language: langInfo.code,
      intent: detected.intent,
      answerSource: base.answer_source,
      answerSig: validation.answer_signature,
      isFallback,
      topic: matchedDocId ? matchedDocId.replace(/^ref-/, '') : queryTermToStore,
      queryTerm: queryTermToStore,
      products: base.products.length > 0 ? (base.products as unknown as Array<Record<string, unknown>>) : undefined,
      shops: base.shops && base.shops.length > 0 ? (base.shops as unknown as Array<Record<string, unknown>>) : undefined,
      constraints:
        detected.intent === 'product_search' || detected.intent === 'shop_query'
          ? { max_price: effectiveMaxPrice, locations: detected.entities.locations }
          : undefined,
      knowledgeDocId: matchedDocId,
      pendingClarification: base.clarification_question,
    });

    base.latency_ms = Math.max(0, Date.now() - started);
    return base;
  };

  // GET /api/v1/ai/capabilities
  router.get('/capabilities', async (req: Request, res: Response) => {
    if (await proxyToFlask(req, res, { path: '/api/v1/ai/capabilities', method: 'GET' })) return;
    const user = ctx.getAuthenticatedUser(req);
    const scope = resolveScope(user);
    const providerConfigured = Boolean(ctx.isOnlineProviderConfigured?.());
    const capsSummary = summarizeCapabilities();
    const offlineReady = capsSummary.ready_count > 0;
    res.json({
      success: true,
      data: {
        authenticated: user !== null,
        scope,
        runtime: 'express_local_marketplace',
        data_source_authority: 'express_local_in_memory',
        authoritative_for_production: false,
        flask_proxy_configured: Boolean(flaskOrigin),
        provider_configured: providerConfigured,
        streaming: true,
        history_opt_in: false,
        memory_opt_in: false,
        human_confirmation_required: true,
        hybrid_mode: 'database_first',
        credit_protection: true,
        online_escalation_enabled: providerConfigured,
        offline_ai_initialized: true,
        offline_ai: offlineReady,
        offline_ai_status: offlineReady ? 'ready' : 'not_verified',
        offline_languages_total: OFFLINE_LANGUAGES.length,
        offline_models_registered: 2,
        voice_first: true,
        offline_capabilities: {
          offline_mode: 'primary',
          online_escalation: 'optional_automatic',
          capabilities: capsSummary,
          local_llm: {
            available: false,
            provider: 'none',
            model_loaded: false,
            inference_verified: false,
            reason: 'no_local_llm_model_installed',
            auto_download: false,
          },
        },
        languages: ['en', 'bn', 'banglish', 'hi'],
        tool_count: 7,
      },
    });
  });

  // GET /api/v1/ai/tools
  router.get('/tools', (req: Request, res: Response) => {
    const user = ctx.getAuthenticatedUser(req);
    const scope = resolveScope(user);
    res.json({
      success: true,
      data: {
        scope,
        runtime: 'express_local_marketplace',
        tools: [
          { name: 'search_products', description: 'Search approved catalog products with budget and price sorting.' },
          { name: 'compare_products', description: 'Compare specifications, prices, ratings, and stock of products.' },
          { name: 'search_shops', description: 'Find approved shops by store name or product sold.' },
          { name: 'get_stock_intelligence', description: 'Role-scoped inventory report or public catalog availability.' },
          { name: 'get_order_timeline', description: 'Ownership-scoped customer order status and tracking timeline.' },
          { name: 'get_active_promotions', description: 'List active coupon codes and discounts.' },
          { name: 'get_store_policy', description: 'Return and delivery policy guidance.' },
        ],
      },
    });
  });

  // GET /api/v1/ai/offline/languages
  router.get('/offline/languages', (_req: Request, res: Response) => {
    res.json({
      success: true,
      data: {
        total: OFFLINE_LANGUAGES.length,
        summary: {
          total_languages: OFFLINE_LANGUAGES.length,
          verified_native_rule_languages: ['bn', 'en', 'hi'],
        },
        languages: OFFLINE_LANGUAGES,
      },
    });
  });

  // GET /api/v1/ai/offline/models
  router.get('/offline/models', (_req: Request, res: Response) => {
    res.json({
      success: true,
      data: {
        summary: {
          total_registered: 2,
          gpu_required: false,
          auto_download_enabled: false,
          local_llm: {
            available: false,
            provider: 'none',
            reason: 'no_local_llm_model_installed',
            auto_download: false,
          },
        },
        models: [
          {
            model_id: 'nexhaat-offline-rules-v1',
            name: 'NexHaat Deterministic NLU & Catalog Engine',
            runtime: 'node_express_cpu',
            status: 'built_in',
            offline_available: true,
            gpu_required: false,
            auto_download: false,
          },
          {
            model_id: 'optional-local-gguf-or-ollama',
            name: 'Optional Local LLM (llama.cpp GGUF / Ollama)',
            runtime: 'local_inference',
            status: 'optional_not_installed',
            offline_available: false,
            gpu_required: false,
            auto_download: false,
          },
        ],
      },
    });
  });

  // GET /api/v1/ai/offline/capabilities
  router.get('/offline/capabilities', async (req: Request, res: Response) => {
    if (await proxyToFlask(req, res, { path: '/api/v1/ai/offline/capabilities', method: 'GET' })) return;
    res.json({
      success: true,
      data: {
        runtime: 'express_local_marketplace',
        data_source_authority: 'express_local_in_memory',
        authoritative_for_production: false,
        flask_proxy_configured: Boolean(flaskOrigin),
        summary: summarizeCapabilities(),
        capabilities: serializeCapabilities(),
      },
    });
  });

  // GET /api/v1/ai/offline/diagnostics (non-secret genuine runtime health check)
  router.get('/offline/diagnostics', async (req: Request, res: Response) => {
    if (await proxyToFlask(req, res, { path: '/api/v1/ai/offline/diagnostics', method: 'GET' })) return;
    let storeAvailable = false;
    let retrievalOk = false;
    let storeReason = 'ok';
    try {
      const products = ctx.getProducts();
      const categories = ctx.getCategories();
      storeAvailable = Array.isArray(products) && Array.isArray(categories);
      if (storeAvailable) {
        const probe = matchProducts(products, categories, [], 500, { inStockOnly: true });
        retrievalOk = Array.isArray(probe);
        if (retrievalOk) {
          recordSuccess('offline.product_intelligence');
        }
      }
    } catch {
      storeReason = 'store_check_failed';
    }

    let intentOk = false;
    try {
      const probeIntent = detectOfflineIntent('Show products under 500', 'customer_ai');
      intentOk = probeIntent.intent === 'product_search' && probeIntent.maxPrice === 500;
      if (intentOk) {
        recordSuccess('offline.intent_nlu');
      } else {
        recordFailure('offline.intent_nlu', 'intent_self_check_mismatch', 'Intent self-check did not match expected output.');
      }
    } catch {
      recordFailure('offline.intent_nlu', 'intent_self_check_error', 'Intent engine check failed.');
    }

    res.json({
      success: true,
      data: {
        runtime: 'express_local_marketplace',
        data_source_authority: 'express_local_in_memory',
        authoritative_for_production: false,
        flask_proxy_configured: Boolean(flaskOrigin),
        authoritative_backend_note:
          'Served by local Express in-memory marketplace runtime (not Flask/PostgreSQL).',
        orchestrator_initialized: true,
        deterministic_engine_available: true,
        intent_engine_operational: intentOk,
        database: {
          available: storeAvailable,
          retrieval_operational: retrievalOk,
          engine: 'express_in_memory_store',
          reason: storeReason,
        },
        local_llm: {
          available: false,
          provider: 'none',
          gguf_model_present: false,
          dependency_available: false,
          model_loaded: false,
          inference_verified: false,
          ollama_reachable: false,
          auto_download: false,
          reason: 'no_local_llm_model_installed',
        },
        verification_breakdown: {
          code_present: true,
          dependency_available: storeAvailable,
          db_accessible: false,
          local_store_accessible: storeAvailable,
          retrieval_verified: retrievalOk,
          local_llm_model_loaded: false,
          local_llm_inference_verified: false,
          end_to_end_flask_postgres_verified: false,
        },
        capability_summary: summarizeCapabilities(),
        capabilities: serializeCapabilities(),
        last_successful_execution_at: lastSuccessAt,
        last_error: lastError,
      },
    });
  });

  // POST /api/v1/ai/offline/translate
  router.post('/offline/translate', aiLimiter, (req: Request, res: Response) => {
    const body = req.body && typeof req.body === 'object' ? (req.body as Record<string, unknown>) : {};
    const text = typeof body.text === 'string' ? body.text.trim().slice(0, 1000) : '';
    const targetLang = typeof body.target_lang === 'string' ? body.target_lang.trim().toLowerCase().slice(0, 16) : 'bn';
    if (!text) {
      res.status(422).json({ success: false, message: 'Text is required for translation.' });
      return;
    }
    const result = translateLocalPhrase(text, targetLang);
    if (!result.ok) {
      res.status(422).json({ success: false, message: result.error || 'Translation failed.' });
      return;
    }
    recordSuccess('offline.phrase_translation');
    res.json({ success: true, data: result });
  });

  // DELETE /api/v1/ai/context (clear caller's isolated short-term conversation state)
  router.delete('/context', (req: Request, res: Response) => {
    const user = ctx.getAuthenticatedUser(req);
    const sessionId =
      typeof req.query.session_id === 'string' && req.query.session_id.trim()
        ? req.query.session_id.trim().slice(0, 64)
        : 'default';
    contextStore.clearSession(user ? user.id : null, sessionId);
    res.json({ success: true, data: { cleared: true, session_id: sessionId } });
  });

  // POST /api/v1/ai/chat
  router.post('/chat', aiLimiter, async (req: Request, res: Response) => {
    if (!req.body || typeof req.body !== 'object' || Array.isArray(req.body)) {
      res.status(422).json({ success: false, message: 'Request body must be a JSON object.' });
      return;
    }
    const body = req.body as Record<string, unknown>;
    const message = typeof body.message === 'string' ? body.message.trim().slice(0, 1200) : '';
    if (!message) {
      res.status(422).json({ success: false, message: 'Message is required.' });
      return;
    }
    if (await proxyToFlask(req, res, { path: '/api/v1/ai/chat', method: 'POST' })) return;
    const allowOnlineFallback = body.allow_online_fallback !== false;
    const rawSessionId = body.session_id ?? body.conversation_id;
    const sessionId =
      typeof rawSessionId === 'string' || typeof rawSessionId === 'number'
        ? String(rawSessionId).trim().slice(0, 64) || 'default'
        : 'default';
    const user = ctx.getAuthenticatedUser(req);
    if (body.clear_context === true) {
      contextStore.clearSession(user ? user.id : null, sessionId);
    }
    const result = runOfflineTurn(message, user, allowOnlineFallback, sessionId, body.history);
    res.json({ success: true, data: result });
  });

  // POST /api/v1/ai/chat/stream (SSE matching UnifiedAiChat.tsx protocol)
  router.post('/chat/stream', aiLimiter, async (req: Request, res: Response) => {
    if (!req.body || typeof req.body !== 'object' || Array.isArray(req.body)) {
      res.status(422).json({ success: false, message: 'Request body must be a JSON object.' });
      return;
    }
    const body = req.body as Record<string, unknown>;
    const message = typeof body.message === 'string' ? body.message.trim().slice(0, 1200) : '';
    if (!message) {
      res.status(422).json({ success: false, message: 'Message is required.' });
      return;
    }
    if (await proxyToFlask(req, res, { path: '/api/v1/ai/chat/stream', method: 'POST', isStream: true })) return;
    const allowOnlineFallback = body.allow_online_fallback !== false;
    const rawSessionId = body.session_id ?? body.conversation_id;
    const sessionId =
      typeof rawSessionId === 'string' || typeof rawSessionId === 'number'
        ? String(rawSessionId).trim().slice(0, 64) || 'default'
        : 'default';
    const user = ctx.getAuthenticatedUser(req);
    if (body.clear_context === true) {
      contextStore.clearSession(user ? user.id : null, sessionId);
    }

    res.setHeader('Content-Type', 'text/event-stream; charset=utf-8');
    res.setHeader('Cache-Control', 'no-cache, no-transform');
    res.setHeader('Connection', 'keep-alive');
    res.setHeader('X-Accel-Buffering', 'no');
    res.flushHeaders?.();

    const emit = (event: string, data: unknown) => {
      res.write(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`);
    };

    emit('status', { label: 'Checking offline marketplace intelligence...' });
    const result = runOfflineTurn(message, user, allowOnlineFallback, sessionId, body.history);

    emit('meta', {
      intent: result.intent,
      session_id: result.session_id,
      conversation_id: result.session_id,
      reasoning_layer: result.reasoning_layer,
      context_used: result.context_used,
      references_resolved: result.references_resolved,
      knowledge_source: result.knowledge_source,
      local_llm_used: result.local_llm_used,
      language: result.language,
      rtl: result.rtl,
      language_tier: result.language_tier,
      is_banglish: result.is_banglish,
      provider: result.provider,
      model: result.model,
      capability_id: result.capability_id,
      runtime: result.runtime,
      data_source_authority: result.data_source_authority,
      injection_flagged: result.intent === 'blocked_injection',
      answer_source: result.answer_source,
      confidence: result.confidence,
      confidence_tier: result.confidence_tier,
      escalated_to_online: result.escalated_to_online,
      should_escalate: result.should_escalate,
      escalation_reason: result.escalation_reason,
      cache_hit: result.cache_hit,
      data_freshness: result.data_freshness,
      as_of: result.as_of,
      error: result.error,
    });

    for (const tool of result.tools_used) {
      emit('tool_call', { tool });
      emit('tool_result', { tool, ok: !result.error });
    }

    const answer = result.answer || '';
    const chunkSize = 64;
    for (let i = 0; i < answer.length; i += chunkSize) {
      emit('delta', { text: answer.slice(i, i + chunkSize) });
    }

    if (result.products.length > 0) emit('products', { items: result.products });
    if (result.shops && result.shops.length > 0) emit('shops', { items: result.shops });
    if (result.stock_summary) emit('stock_summary', result.stock_summary);
    if (result.orders && result.orders.length > 0) emit('orders', { items: result.orders });
    if (result.promotions && result.promotions.length > 0) emit('promotions', { items: result.promotions });
    if (result.follow_ups.length > 0) emit('follow_ups', { items: result.follow_ups });

    emit('done', {
      ok: result.ok,
      session_id: result.session_id,
      conversation_id: result.session_id,
      latency_ms: result.latency_ms,
      should_escalate: result.should_escalate,
    });
    res.end();
  });

  return router;
}
