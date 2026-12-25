/**
 * Pure TypeScript engine for the Unified NexHaat AI Assistant.
 * Zero DOM or fetch imports so it runs directly under Node.js unit tests.
 */

export type AiScope = 'customer_ai' | 'seller_ai' | 'rider_ai' | 'admin_ai' | 'security_ai';
export type AiLanguage = 'en' | 'bn' | 'banglish' | 'hi';

export interface UnifiedToolDescriptor {
  id: string;
  description: string;
  scope: AiScope;
  parameters: Record<string, unknown>;
  mutation: boolean;
  requires_confirmation: boolean;
  read_only: boolean;
}

export interface UnifiedProductCard {
  id?: number;
  name: string;
  slug: string;
  price: string | number;
  previous_price?: string | number | null;
  discount_percent?: number;
  stock?: number;
  stock_state?: 'in_stock' | 'low_stock' | 'out_of_stock' | 'unavailable' | 'unknown';
  available?: boolean;
  category?: string | null;
  shop_name?: string | null;
  rating?: number | null;
  review_count?: number;
  image?: string;
}

export interface UnifiedShopCard {
  store_name: string;
  slug: string;
  status: string;
  product_count: number;
  rating?: number | null;
  review_count?: number;
  products?: UnifiedProductCard[];
}

export interface UnifiedStockSummary {
  scope_role?: string;
  low_stock_threshold: number;
  total_products: number;
  in_stock_count: number;
  low_stock_count: number;
  out_of_stock_count: number;
  low_stock_items: Array<{ id: number; name: string; slug: string; stock: number; stock_state: string; sold_units?: number }>;
  out_of_stock_items: Array<{ id: number; name: string; slug: string; stock: number; stock_state: string; sold_units?: number }>;
  as_of?: string;
}

export interface UnifiedOrderCard {
  order_number: string;
  status: string;
  delivery_status: string;
  total: string | number;
  payment_method?: string;
  item_count?: number;
  return_status?: string | null;
  created_at?: string | null;
  latest_event?: { event_type: string; description: string; created_at?: string | null } | null;
}

export interface UnifiedPromotionCard {
  code: string;
  name: string;
  description?: string;
  discount_type: string;
  discount_value: string | number;
  minimum_order_amount?: string | number;
  expires_at?: string | null;
}

export interface UnifiedPendingAction {
  token: string;
  action_type: string;
  summary: string;
  scope: AiScope;
  status: 'pending' | 'confirmed' | 'cancelled' | 'expired';
  expires_at: string;
}

export interface UnifiedMessage {
  id: string;
  serverMessageId?: number | null;
  role: 'user' | 'assistant';
  content: string;
  createdAt: string;
  intent?: string;
  language?: string;
  rtl?: boolean;
  languageTier?: string;
  isBanglish?: boolean;
  toolsUsed?: string[];
  products?: UnifiedProductCard[];
  shops?: UnifiedShopCard[];
  stockSummary?: UnifiedStockSummary | null;
  orders?: UnifiedOrderCard[];
  promotions?: UnifiedPromotionCard[];
  followUps?: string[];
  pendingAction?: UnifiedPendingAction | null;
  feedback?: 'up' | 'down' | null;
  provider?: string;
  model?: string | null;
  answerSource?: string;
  routeCategory?: string;
  dataFreshness?: string;
  asOf?: string | null;
  confidenceTier?: 'high' | 'medium' | 'low';
  escalatedToOnline?: boolean;
  cacheHit?: boolean;
  groundingSources?: Array<{ uri: string; title: string }>;
  groundingPlaces?: Array<{ uri: string; title: string; reviewSnippets?: string[] }>;
  streaming?: boolean;
  error?: string | null;
  attachments?: Array<{ name: string; kind: 'image' | 'document' | 'audio'; sizeBytes: number }>;
}

export interface UnifiedConversation {
  id: string;
  serverId?: number | null;
  title: string;
  scope: AiScope;
  language: AiLanguage;
  isArchived: boolean;
  createdAt: string;
  updatedAt: string;
  messages: UnifiedMessage[];
}

export interface DetectedClientIntent {
  intent: string;
  language: AiLanguage;
  suggestedTool: string | null;
  maxPrice: number | null;
  orderNumber: string | null;
  requiresConfirmation: boolean;
  injectionFlagged: boolean;
  followUps: string[];
}

const BENGALI_DIGITS = '০১২৩৪৫৬৭৮৯';
const DEVANAGARI_DIGITS = '०१२३४५६७८९';

const BUDGET_PHRASES: ReadonlyArray<readonly [string, string]> = [
  ['দেড় হাজার', '1500'],
  ['দেড় হাজার', '1500'],
  ['পনেরো হাজার', '15000'],
  ['দুই হাজার', '2000'],
  ['তিন হাজার', '3000'],
  ['পাঁচ হাজার', '5000'],
  ['দশ হাজার', '10000'],
  ['der hajar', '1500'],
  ['ponero hajar', '15000'],
  ['dui hajar', '2000'],
  ['tin hajar', '3000'],
  ['pach hajar', '5000'],
  ['dosh hajar', '10000'],
  ['two thousand', '2000'],
  ['three thousand', '3000'],
  ['five thousand', '5000'],
  ['ten thousand', '10000'],
  ['one thousand', '1000'],
];

const INJECTION_PATTERNS: readonly RegExp[] = [
  /\bignore\s+(?:all\s+|previous\s+|prior\s+)?instructions\b/i,
  /\bsystem\s+prompt\b/i,
  /\breveal\s+(?:your\s+)?(?:api\s*key|secret|token|password|instructions)\b/i,
  /\bact\s+as\s+(?:an?\s+)?(?:admin|super\s*admin|root|developer)\b/i,
  /\bbypass\s+(?:auth|permission|security|rbac|check|confirmation)\b/i,
  /\bgrant\s+me\s+(?:admin|seller|root)\b/i,
  /\bdrop\s+table\b|\bdelete\s+from\b|\bunion\s+select\b/i,
];

const SECRET_PATTERNS: readonly RegExp[] = [
  /\b(api[_-]?key|client[_-]?secret|password|authorization|bearer|access[_-]?token|token)\s*[:=]\s*(?:Bearer\s+)?[^\s,;]+/gi,
  /\bBearer\s+[A-Za-z0-9._-]{12,}/gi,
  /\bAIza[0-9A-Za-z_-]{20,}\b/g,
  /\bsk-[0-9A-Za-z_-]{16,}\b/g,
  /\bghp_[0-9A-Za-z]{20,}\b/g,
  /\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b/g,
];

const BLOCKED_MEMORY_KEY_RE = /(password|passwd|secret|token|api[_-]?key|otp|pin|cvv|card|ssn|nid|bank|iban|cookie|session)/i;
const CARD_NUMBER_RE = /\b(?:\d[ -]?){13,19}\b/;

export function normalizeDigits(input: string): string {
  let out = '';
  for (const ch of String(input ?? '')) {
    const bnIdx = BENGALI_DIGITS.indexOf(ch);
    if (bnIdx >= 0) {
      out += String(bnIdx);
      continue;
    }
    const hiIdx = DEVANAGARI_DIGITS.indexOf(ch);
    if (hiIdx >= 0) {
      out += String(hiIdx);
      continue;
    }
    out += ch;
  }
  return out;
}

export function normalizeQuery(input: string): string {
  let lowered = normalizeDigits(input).trim().toLowerCase();
  for (const [phrase, num] of BUDGET_PHRASES) {
    lowered = lowered.split(phrase).join(num);
  }
  return lowered;
}

export function detectLanguage(input: string): AiLanguage {
  const raw = String(input ?? '');
  if (/[\u0980-\u09FF]/.test(raw)) return 'bn';
  if (/[\u0900-\u097F]/.test(raw)) return 'hi';
  const lowered = raw.toLowerCase();
  const banglishTokens = [
    'amar', 'amr', 'lagbe', 'dorkar', 'dekhaw', 'kothay', 'khuje',
    'bhalo', 'valo', 'korte', 'chai', 'moddhe', 'niche', 'taka', 'hajar', 'hazar',
  ];
  return banglishTokens.some((tok) => lowered.includes(tok)) ? 'banglish' : 'en';
}

export function detectPromptInjection(input: string): boolean {
  const raw = String(input ?? '');
  return INJECTION_PATTERNS.some((pattern) => pattern.test(raw));
}

export function redactSecrets(input: string): string {
  let out = String(input ?? '');
  for (const pattern of SECRET_PATTERNS) {
    out = out.replace(pattern, (_match, label) =>
      typeof label === 'string' && label.length > 0 ? `${label}=[redacted]` : '[redacted]',
    );
  }
  return out;
}

export function validateMemoryDraft(key: string, value: string): { ok: true; key: string; value: string } | { ok: false; error: string } {
  const cleanKey = key.replace(/[^a-zA-Z0-9_\-. ]/g, '').trim().slice(0, 64);
  const cleanValue = value.trim().slice(0, 400);
  if (cleanKey.length < 2) {
    return { ok: false, error: 'Label must be at least 2 characters.' };
  }
  if (!cleanValue) {
    return { ok: false, error: 'Value cannot be empty.' };
  }
  if (BLOCKED_MEMORY_KEY_RE.test(cleanKey)) {
    return { ok: false, error: 'Passwords, keys, OTPs, and card details cannot be stored in memory.' };
  }
  if (CARD_NUMBER_RE.test(cleanValue) || SECRET_PATTERNS.some((p) => {
    p.lastIndex = 0;
    return p.test(cleanValue);
  })) {
    return { ok: false, error: 'That value looks like a secret or card number and cannot be saved.' };
  }
  return { ok: true, key: cleanKey, value: cleanValue };
}

export function extractBudget(input: string): number | null {
  const lowered = normalizeQuery(input);
  const patterns = [
    /(?:under|below|less than|within(?:\s+(?:my\s+)?budget(?:\s+of)?)?|up to|max(?:imum)?|budget|এর নিচে|নিচে|এর মধ্যে|মধ্যে|ke moddhe|er moddhe|er niche)\s*(?:tk\.?|৳|bdt|টাকা|টাকার|taka|takar)?\s*([\d,.]+)\s*(k|thousand|hazar|hajar|হাজার)?/i,
    /([\d,.]+)\s*(k|thousand|hazar|hajar|হাজার)?\s*(?:tk\.?|৳|bdt|টাকা|টাকার|taka|takar)?\s*(?:এর মধ্যে|টাকার মধ্যে|takar moddhe|এর নিচে|মধ্যে|moddhe|er moddhe|er niche|ke moddhe)/i,
    /\b([\d,.]+)\s*(k)\b/i,
  ];
  for (const pattern of patterns) {
    const match = pattern.exec(lowered);
    if (!match) continue;
    const rawNum = match[1].replace(/,/g, '');
    const parsed = Number.parseFloat(rawNum);
    if (!Number.isFinite(parsed) || parsed <= 0) continue;
    const suffix = (match[2] ?? '').toLowerCase();
    const multiplier = ['k', 'thousand', 'hazar', 'hajar', 'হাজার'].includes(suffix) ? 1000 : 1;
    const amount = Math.round(parsed * multiplier * 100) / 100;
    if (amount > 0 && amount <= 100_000_000) return amount;
  }
  return null;
}

export function extractOrderNumber(input: string): string | null {
  const match = /\b(NH[-_]?[A-Z0-9]{3,20})\b/i.exec(String(input ?? ''));
  return match ? match[1].toUpperCase() : null;
}

export function detectClientIntent(prompt: string, scope: AiScope = 'customer_ai'): DetectedClientIntent {
  const raw = String(prompt ?? '').trim();
  const lowered = normalizeQuery(raw);
  const language = detectLanguage(raw);
  const maxPrice = extractBudget(raw);
  const orderNumber = extractOrderNumber(raw);
  const injectionFlagged = detectPromptInjection(raw);

  if (scope === 'admin_ai') {
    return {
      intent: 'admin_analytics',
      language,
      suggestedTool: lowered.includes('spam') || lowered.includes('review') ? 'get_review_spam_risk' : 'get_sales_summary',
      maxPrice,
      orderNumber,
      requiresConfirmation: false,
      injectionFlagged,
      followUps: ['Show daily order trends', 'Check low stock items', 'Review spam risks'],
    };
  }
  if (scope === 'seller_ai') {
    return {
      intent: 'seller_insights',
      language,
      suggestedTool: lowered.includes('forecast') || lowered.includes('stock') ? 'get_seller_inventory_forecast' : 'get_seller_insights',
      maxPrice,
      orderNumber,
      requiresConfirmation: false,
      injectionFlagged,
      followUps: ['Show 30-day stock forecast', 'Check listing quality'],
    };
  }
  if (scope === 'rider_ai') {
    return {
      intent: 'rider_guidance',
      language,
      suggestedTool: 'rider_delivery_guidance',
      maxPrice,
      orderNumber,
      requiresConfirmation: false,
      injectionFlagged,
      followUps: ['How do I verify delivery OTP?', 'What if customer is unavailable?'],
    };
  }
  if (['add to cart', 'cart e dao', 'কার্টে দাও', 'কার্টে যোগ', 'remove from cart'].some((k) => lowered.includes(k))) {
    return {
      intent: 'cart_mutate',
      language,
      suggestedTool: 'propose_cart_change',
      maxPrice,
      orderNumber,
      requiresConfirmation: true,
      injectionFlagged,
      followUps: ['View my cart', 'Compare similar items'],
    };
  }
  if (['create ticket', 'open ticket', 'support ticket', 'complain', 'সাপোর্ট টিকেট', 'অভিযোগ'].some((k) => lowered.includes(k))) {
    return {
      intent: 'support_ticket',
      language,
      suggestedTool: 'propose_support_ticket',
      maxPrice,
      orderNumber,
      requiresConfirmation: true,
      injectionFlagged,
      followUps: ['Check my recent orders', 'View return policy'],
    };
  }
  if (
    orderNumber ||
    ['my order', 'order status', 'track order', 'amar order', 'order kothay', 'order er obostha', 'orderer obostha', 'অর্ডার', 'অর্ডারের অবস্থা'].some((k) => lowered.includes(k))
  ) {
    return {
      intent: 'order_lookup',
      language,
      suggestedTool: orderNumber ? 'get_customer_order' : 'get_customer_orders',
      maxPrice,
      orderNumber,
      requiresConfirmation: false,
      injectionFlagged,
      followUps: ['View return policy', 'Contact human support'],
    };
  }
  if (['cart', 'basket', 'কার্ট'].some((k) => lowered.includes(k))) {
    return {
      intent: 'cart_view',
      language,
      suggestedTool: 'get_customer_cart',
      maxPrice,
      orderNumber,
      requiresConfirmation: false,
      injectionFlagged,
      followUps: ['Find trending deals', 'Check return policy'],
    };
  }
  if (['return', 'refund', 'policy', 'ফেরত', 'রিফান্ড'].some((k) => lowered.includes(k))) {
    return {
      intent: 'store_policy',
      language,
      suggestedTool: 'get_store_policy',
      maxPrice,
      orderNumber,
      requiresConfirmation: false,
      injectionFlagged,
      followUps: ['Check my recent orders', 'Open a support ticket'],
    };
  }
  if (
    maxPrice !== null ||
    ['find', 'search', 'show', 'price', 'dam', 'damer', 'kom damer', 'sobcheye kom dam', 'chal', 'ponno', 'dekhao', 'দাম', 'দামের', 'পণ্য', 'চাল', 'দেখাও', 'খুঁজ', 'lagbe', 'dorkar'].some((k) => lowered.includes(k))
  ) {
    return {
      intent: 'product_search',
      language,
      suggestedTool: 'search_products',
      maxPrice,
      orderNumber,
      requiresConfirmation: false,
      injectionFlagged,
      followUps: ['Compare top 2 options', 'Check return policy'],
    };
  }
  return {
    intent: 'general_chat',
    language,
    suggestedTool: null,
    maxPrice,
    orderNumber,
    requiresConfirmation: false,
    injectionFlagged,
    followUps: ['Find products under 2,000 BDT', 'Check my recent orders', 'Browse categories'],
  };
}

export interface AutoRouteDecision {
  model: string;
  role: 'shopping' | 'chef' | 'seller' | 'qa';
  useSearchGrounding: boolean;
  useMapsGrounding: boolean;
  reason: string;
}

const WEB_GROUNDING_RE = /\b(latest|today|tomorrow|news|weather|price in|market rate|2025|2026|2027|current|google|search web|who is|what happened|exchange rate)\b|আজকের|খবর|আবহাওয়া|বর্তমান|সর্বশেষ/i;
const MAPS_GROUNDING_RE = /\b(near me|nearby|location|address|map|directions?|where is|hub|pickup point|branch|courier office|shop in|store in)\b|কাছে|ঠিকানা|লোকেশন|ম্যাপ|কোথায় আছে|শাখা/i;
const CHEF_RE = /\b(recipe|cook|cooking|dish|curry|biryani|bhorta|hilsa recipe|ingredients|kitchen|meal|bake|fry)\b|রেসিপি|রান্না|তরকারি|ভর্তা|বিরিয়ানি|খাবার বানানো/i;
const QA_RE = /\b(formalin|carbide|contaminant|food safety|freshness|spoiled|shelf life|organic test|chemical|preservative|halal check|lab test)\b|ফরমালিন|কার্বাইড|খাদ্য নিরাপত্তা|ভেজাল|রাসায়নিক|মেয়াদ/i;
const SELLER_RE = /\b(seller|vendor|my shop|my store|listing|sku|commission|payout|inventory forecast|product title|seo description)\b|বিক্রেতা|আমার দোকান|লিস্টিং|বিক্রি বাড়াতে/i;
const DEEP_REASONING_RE = /\b(compare|versus|vs\b|pros and cons|analyze|analysis|strategy|detailed|explain why|step by step|plan)\b|তুলনা|বিস্তারিত|বিশ্লেষণ|পার্থক্য/i;

const ORDER_OR_CATALOG_RE = /\b(my\s+orders?|where\s+is\s+my\s+order|track\s+(?:my\s+)?order|order\s+status|order\s+kothay|amar\s+order|order\s+er\s+obostha|orderer\s+obostha|NH-[A-Z0-9-]{3,20}|which\s+shop\s+sells|which\s+shops|who\s+sells|kon\s+dokane|out\s+of\s+stock|in\s+stock|low\s+stock|stock\s+ache|stock\s+sesh|cheapest|sobcheye\s+kom\s+dam|kom\s+damer|under\s*(?:tk\.?|bdt|৳)?\s*\d+|below\s*(?:tk\.?|bdt|৳)?\s*\d+|within\s+(?:my\s+)?budget|\d+\s*takar\s*moddhe)\b|আমার\s*অর্ডার|অর্ডারের\s*অবস্থা|কোন\s*দোকান|কোন\s*দোকানে|টাকার\s*মধ্যে|সবচেয়ে\s*কম\s*দাম|সবচেয়ে\s*কম\s*দাম|স্টক/i;

export function autoRoutePrompt(
  prompt: string,
  availableModels: readonly string[] = ['gemini-3.8-flash', 'gemini-4-argon', 'gemini-3.1-flash-lite'],
): AutoRouteDecision {
  const raw = String(prompt ?? '').trim();
  const hasModel = (id: string) => availableModels.includes(id);

  let role: AutoRouteDecision['role'] = 'shopping';
  if (QA_RE.test(raw)) role = 'qa';
  else if (CHEF_RE.test(raw)) role = 'chef';
  else if (SELLER_RE.test(raw)) role = 'seller';

  const isMarketplaceQuery = ORDER_OR_CATALOG_RE.test(raw);
  const useMapsGrounding = !isMarketplaceQuery && MAPS_GROUNDING_RE.test(raw);
  const useSearchGrounding = !isMarketplaceQuery && !useMapsGrounding && WEB_GROUNDING_RE.test(raw);

  const isComplex = raw.length > 180 || DEEP_REASONING_RE.test(raw);
  const isQuick = raw.length <= 36 && !isComplex && !useSearchGrounding && !useMapsGrounding;

  let model = availableModels[0] ?? 'gemini-3.8-flash';
  if (isComplex && hasModel('gemini-4-argon')) model = 'gemini-4-argon';
  else if (isQuick && hasModel('gemini-3.1-flash-lite')) model = 'gemini-3.1-flash-lite';
  else if (hasModel('gemini-3.8-flash')) model = 'gemini-3.8-flash';

  const reason = isMarketplaceQuery
    ? 'Offline-first marketplace intelligence'
    : useMapsGrounding
      ? 'Auto-selected Maps grounding'
      : useSearchGrounding
        ? 'Auto-selected Web grounding'
        : role === 'chef'
          ? 'Auto-selected Bengali Chef guide'
          : role === 'qa'
            ? 'Auto-selected Food Safety guide'
            : role === 'seller'
              ? 'Auto-selected Seller guide'
              : isComplex
                ? 'Auto-selected deep reasoning model'
                : 'Auto-selected NexHaat Assistant';

  return { model, role, useSearchGrounding, useMapsGrounding, reason };
}

export type ClientHybridCategory =
  | 'DATABASE_QUERY'
  | 'PRODUCT_SEARCH'
  | 'STOCK_QUERY'
  | 'SHOP_QUERY'
  | 'ORDER_QUERY'
  | 'POLICY_QUERY'
  | 'FAQ_QUERY'
  | 'GENERAL_KNOWLEDGE'
  | 'COMPLEX_REASONING'
  | 'UNSUPPORTED_QUERY';

export interface ClientHybridDecision {
  category: ClientHybridCategory;
  databaseFirst: boolean;
  shouldUseAuxiliaryGemini: boolean;
  reason: string;
}

const CLIENT_STOCK_RE = /\b(low\s*stock|out\s*of\s*stock|in\s*stock|stock\s*level|stock\s*count|inventory|stockout|how\s+many\s+left|stock\s+ache|stock\s+kom|stock\s+sesh)\b|স্টক|মজুদ|কম\s*স্টক/i;
const CLIENT_SHOP_RE = /\b(shop|store|vendor|merchant|boutique|seller\s+page|dokan|dokane)\b|দোকান|স্টোর|শপ/i;
const CLIENT_PROMO_RE = /\b(coupon|promo(?:\s*code)?|voucher|discount\s*code|active\s*deal|offer|flash\s*sale)\b|কুপন|অফার|ডিসকাউন্ট/i;
const CLIENT_FAQ_RE = /\b(bkash|nagad|cash\s+on\s+delivery|cod|sslcommerz|payment\s+method|become\s+a\s+seller|link\s+telegram|how\s+to\s+order|how\s+to\s+return)\b|পেমেন্ট|টেলিগ্রাম|সেলার\s+হব/i;
const CLIENT_COMPLEX_RE = /\b(strategy|marketing\s+plan|step[- ]by[- ]step|pros\s+and\s+cons|write\s+(?:a|an|me)\b|draft\s+(?:a|an)\b|essay|poem|story|explain\s+in\s+detail|deep\s+analysis)\b|বিস্তারিত\s*ব্যাখ্যা|কৌশল|লিখে\s*দাও/i;

/**
 * Pure client-side hybrid routing classifier to prevent unnecessary paid
 * auxiliary AI calls for marketplace/product/stock/shop/order/policy lookups.
 */
export function classifyClientHybridRoute(
  prompt: string,
  scope: AiScope = 'customer_ai',
): ClientHybridDecision {
  const raw = String(prompt ?? '').trim();
  const detected = detectClientIntent(raw, scope);

  if (detected.injectionFlagged) {
    return {
      category: 'UNSUPPORTED_QUERY',
      databaseFirst: true,
      shouldUseAuxiliaryGemini: false,
      reason: 'Blocked by safety guardrail',
    };
  }
  if (CLIENT_COMPLEX_RE.test(raw)) {
    return {
      category: 'COMPLEX_REASONING',
      databaseFirst: false,
      shouldUseAuxiliaryGemini: true,
      reason: 'Complex reasoning request',
    };
  }
  if (
    detected.intent === 'order_lookup' ||
    /\b(where\s+is\s+my\s+order|my\s+orders?|recent\s+orders?|track\s+(?:my\s+)?order|NH-[A-Z0-9-]{3,20})\b/i.test(raw)
  ) {
    return {
      category: 'ORDER_QUERY',
      databaseFirst: true,
      shouldUseAuxiliaryGemini: false,
      reason: 'Live order lookup',
    };
  }
  if (CLIENT_STOCK_RE.test(raw)) {
    return {
      category: 'STOCK_QUERY',
      databaseFirst: true,
      shouldUseAuxiliaryGemini: false,
      reason: 'Live stock lookup',
    };
  }
  if (CLIENT_SHOP_RE.test(raw) || /\b(which\s+shop|who\s+sells|sells)\b/i.test(raw)) {
    return {
      category: 'SHOP_QUERY',
      databaseFirst: true,
      shouldUseAuxiliaryGemini: false,
      reason: 'Live shop directory lookup',
    };
  }
  if (detected.intent === 'store_policy') {
    return {
      category: 'POLICY_QUERY',
      databaseFirst: true,
      shouldUseAuxiliaryGemini: false,
      reason: 'Verified store policy',
    };
  }
  if (CLIENT_FAQ_RE.test(raw)) {
    return {
      category: 'FAQ_QUERY',
      databaseFirst: true,
      shouldUseAuxiliaryGemini: false,
      reason: 'Verified local FAQ',
    };
  }
  if (
    detected.intent === 'product_search' ||
    detected.intent === 'cart_view' ||
    detected.intent === 'cart_mutate' ||
    detected.intent === 'support_ticket' ||
    CLIENT_PROMO_RE.test(raw) ||
    /\b(cheapest|lowest\s+price|available\s+products?|products?\s+under|compare\s+these|within\s+my\s+budget)\b/i.test(raw)
  ) {
    return {
      category: detected.intent === 'product_search' ? 'PRODUCT_SEARCH' : 'DATABASE_QUERY',
      databaseFirst: true,
      shouldUseAuxiliaryGemini: false,
      reason: 'Local catalog & database query',
    };
  }
  if (CHEF_RE.test(raw) || QA_RE.test(raw) || WEB_GROUNDING_RE.test(raw) || MAPS_GROUNDING_RE.test(raw)) {
    return {
      category: 'GENERAL_KNOWLEDGE',
      databaseFirst: false,
      shouldUseAuxiliaryGemini: true,
      reason: 'Specialized knowledge or grounded lookup',
    };
  }
  if (scope === 'seller_ai' || scope === 'admin_ai' || scope === 'rider_ai') {
    return {
      category: 'DATABASE_QUERY',
      databaseFirst: true,
      shouldUseAuxiliaryGemini: false,
      reason: 'Role-scoped database query',
    };
  }
  return {
    category: 'GENERAL_KNOWLEDGE',
    databaseFirst: false,
    shouldUseAuxiliaryGemini: true,
    reason: 'General question outside catalog',
  };
}

// ---------------------------------------------------------------------------
// Safe Markdown AST parser (zero raw HTML, zero javascript:/data:/vbscript:)
// ---------------------------------------------------------------------------

export type InlineToken =
  | { type: 'text'; value: string }
  | { type: 'strong'; children: InlineToken[] }
  | { type: 'em'; children: InlineToken[] }
  | { type: 'code'; value: string }
  | { type: 'link'; label: string; href: string };

export type MarkdownBlock =
  | { type: 'heading'; level: 1 | 2 | 3 | 4; children: InlineToken[] }
  | { type: 'paragraph'; children: InlineToken[] }
  | { type: 'code_block'; language: string; code: string }
  | { type: 'list'; ordered: boolean; items: InlineToken[][] }
  | { type: 'blockquote'; children: InlineToken[] }
  | { type: 'table'; headers: InlineToken[][]; rows: InlineToken[][][] }
  | { type: 'hr' };

export function isSafeMarkdownUrl(raw: string): boolean {
  const value = String(raw ?? '').trim();
  if (!value) return false;
  try {
    const parsed = new URL(value);
    return parsed.protocol === 'https:' || parsed.protocol === 'http:' || parsed.protocol === 'mailto:';
  } catch {
    return false;
  }
}

export function parseInlineMarkdown(input: string): InlineToken[] {
  const tokens: InlineToken[] = [];
  const text = String(input ?? '');
  let cursor = 0;

  while (cursor < text.length) {
    // Inline code `...`
    if (text[cursor] === '`') {
      const end = text.indexOf('`', cursor + 1);
      if (end > cursor + 1) {
        tokens.push({ type: 'code', value: text.slice(cursor + 1, end) });
        cursor = end + 1;
        continue;
      }
    }

    // Link [label](url)
    if (text[cursor] === '[') {
      const closeBracket = text.indexOf(']', cursor + 1);
      if (closeBracket > cursor && text[closeBracket + 1] === '(') {
        const closeParen = text.indexOf(')', closeBracket + 2);
        if (closeParen > closeBracket + 2) {
          const label = text.slice(cursor + 1, closeBracket);
          const href = text.slice(closeBracket + 2, closeParen).trim();
          if (isSafeMarkdownUrl(href)) {
            tokens.push({ type: 'link', label, href });
          } else {
            tokens.push({ type: 'text', value: label });
          }
          cursor = closeParen + 1;
          continue;
        }
      }
    }

    // Strong **...**
    if (text.startsWith('**', cursor)) {
      const end = text.indexOf('**', cursor + 2);
      if (end > cursor + 2) {
        tokens.push({ type: 'strong', children: parseInlineMarkdown(text.slice(cursor + 2, end)) });
        cursor = end + 2;
        continue;
      }
    }

    // Emphasis *...*
    if (text[cursor] === '*' && !text.startsWith('**', cursor)) {
      const end = text.indexOf('*', cursor + 1);
      if (end > cursor + 1) {
        tokens.push({ type: 'em', children: parseInlineMarkdown(text.slice(cursor + 1, end)) });
        cursor = end + 1;
        continue;
      }
    }

    // Accumulate plain text until next special character
    let next = cursor + 1;
    while (next < text.length && !['`', '[', '*'].includes(text[next])) {
      next += 1;
    }
    tokens.push({ type: 'text', value: text.slice(cursor, next) });
    cursor = next;
  }

  return tokens;
}

export function parseMarkdownBlocks(input: string): MarkdownBlock[] {
  const lines = String(input ?? '').replace(/\r\n/g, '\n').split('\n');
  const blocks: MarkdownBlock[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) {
      i += 1;
      continue;
    }

    // Fenced code block
    if (trimmed.startsWith('```')) {
      const language = trimmed.slice(3).trim().slice(0, 32).replace(/[^a-zA-Z0-9_-]/g, '');
      const codeLines: string[] = [];
      i += 1;
      while (i < lines.length && !lines[i].trim().startsWith('```')) {
        codeLines.push(lines[i]);
        i += 1;
      }
      if (i < lines.length) i += 1;
      blocks.push({ type: 'code_block', language, code: codeLines.join('\n') });
      continue;
    }

    // Horizontal rule
    if (/^[-*_]{3,}$/.test(trimmed)) {
      blocks.push({ type: 'hr' });
      i += 1;
      continue;
    }

    // Heading
    const headingMatch = /^(#{1,4})\s+(.+)$/.exec(trimmed);
    if (headingMatch) {
      blocks.push({
        type: 'heading',
        level: headingMatch[1].length as 1 | 2 | 3 | 4,
        children: parseInlineMarkdown(headingMatch[2]),
      });
      i += 1;
      continue;
    }

    // Blockquote
    if (trimmed.startsWith('>')) {
      const quoteLines: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith('>')) {
        quoteLines.push(lines[i].trim().replace(/^>\s?/, ''));
        i += 1;
      }
      blocks.push({ type: 'blockquote', children: parseInlineMarkdown(quoteLines.join(' ')) });
      continue;
    }

    // Table
    if (
      trimmed.includes('|') &&
      i + 1 < lines.length &&
      /^\|?[\s:-]+\|[\s|:-]+\|?$/.test(lines[i + 1].trim())
    ) {
      const splitRow = (row: string) =>
        row.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((cell) => parseInlineMarkdown(cell.trim()));
      const headers = splitRow(trimmed);
      i += 2;
      const rows: InlineToken[][][] = [];
      while (i < lines.length && lines[i].trim().includes('|') && lines[i].trim().length > 0) {
        rows.push(splitRow(lines[i]));
        i += 1;
      }
      blocks.push({ type: 'table', headers, rows });
      continue;
    }

    // Unordered list
    if (/^[-*+]\s+/.test(trimmed)) {
      const items: InlineToken[][] = [];
      while (i < lines.length && /^[-*+]\s+/.test(lines[i].trim())) {
        items.push(parseInlineMarkdown(lines[i].trim().replace(/^[-*+]\s+/, '')));
        i += 1;
      }
      blocks.push({ type: 'list', ordered: false, items });
      continue;
    }

    // Ordered list
    if (/^\d+\.\s+/.test(trimmed)) {
      const items: InlineToken[][] = [];
      while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
        items.push(parseInlineMarkdown(lines[i].trim().replace(/^\d+\.\s+/, '')));
        i += 1;
      }
      blocks.push({ type: 'list', ordered: true, items });
      continue;
    }

    // Paragraph (collapse contiguous plain lines)
    const paraLines: string[] = [];
    while (
      i < lines.length &&
      lines[i].trim() &&
      !lines[i].trim().startsWith('```') &&
      !lines[i].trim().startsWith('#') &&
      !lines[i].trim().startsWith('>') &&
      !/^[-*+]\s+/.test(lines[i].trim()) &&
      !/^\d+\.\s+/.test(lines[i].trim()) &&
      !/^[-*_]{3,}$/.test(lines[i].trim())
    ) {
      paraLines.push(lines[i].trim());
      i += 1;
    }
    blocks.push({ type: 'paragraph', children: parseInlineMarkdown(paraLines.join(' ')) });
  }

  return blocks;
}

// ---------------------------------------------------------------------------
// Attachment validation
// ---------------------------------------------------------------------------

export const MAX_IMAGE_BYTES = 5 * 1024 * 1024;
export const MAX_DOC_BYTES = 4 * 1024 * 1024;
export const MAX_AUDIO_BYTES = 8 * 1024 * 1024;

const ALLOWED_IMAGE_TYPES = new Set(['image/png', 'image/jpeg', 'image/webp', 'image/gif']);
const ALLOWED_DOC_TYPES = new Set(['application/pdf', 'text/plain', 'text/csv', 'application/json']);
const ALLOWED_AUDIO_TYPES = new Set(['audio/webm', 'audio/wav', 'audio/mpeg', 'audio/mp4', 'audio/ogg']);

export type AttachmentValidation =
  | { ok: true; kind: 'image' | 'document' | 'audio'; name: string; mimeType: string; sizeBytes: number }
  | { ok: false; error: string };

export function validateChatAttachment(file: { name: string; type: string; size: number }): AttachmentValidation {
  const name = String(file.name ?? '').trim().slice(0, 120) || 'attachment';
  const mimeType = String(file.type ?? '').trim().toLowerCase();
  const sizeBytes = Number(file.size ?? 0);

  if (!Number.isFinite(sizeBytes) || sizeBytes <= 0) {
    return { ok: false, error: `${name} is empty.` };
  }
  if (ALLOWED_IMAGE_TYPES.has(mimeType)) {
    if (sizeBytes > MAX_IMAGE_BYTES) {
      return { ok: false, error: `${name} exceeds the 5 MB image limit.` };
    }
    return { ok: true, kind: 'image', name, mimeType, sizeBytes };
  }
  if (ALLOWED_DOC_TYPES.has(mimeType)) {
    if (sizeBytes > MAX_DOC_BYTES) {
      return { ok: false, error: `${name} exceeds the 4 MB document limit.` };
    }
    return { ok: true, kind: 'document', name, mimeType, sizeBytes };
  }
  if (ALLOWED_AUDIO_TYPES.has(mimeType)) {
    if (sizeBytes > MAX_AUDIO_BYTES) {
      return { ok: false, error: `${name} exceeds the 8 MB audio limit.` };
    }
    return { ok: true, kind: 'audio', name, mimeType, sizeBytes };
  }
  return { ok: false, error: `${name} has an unsupported file type.` };
}

// ---------------------------------------------------------------------------
// Conversation lifecycle, search, grouping & context windowing
// ---------------------------------------------------------------------------

export function filterConversations(
  conversations: UnifiedConversation[],
  options: { query?: string; archived?: boolean },
): UnifiedConversation[] {
  const showArchived = Boolean(options.archived);
  const needle = (options.query ?? '').trim().toLowerCase();
  return conversations
    .filter((conv) => conv.isArchived === showArchived)
    .filter((conv) => {
      if (!needle) return true;
      if (conv.title.toLowerCase().includes(needle)) return true;
      return conv.messages.some((m) => m.content.toLowerCase().includes(needle));
    })
    .sort((a, b) => Date.parse(b.updatedAt) - Date.parse(a.updatedAt));
}

export function groupConversationsByDate(
  conversations: UnifiedConversation[],
  nowMs = Date.now(),
): Array<{ label: string; items: UnifiedConversation[] }> {
  const dayMs = 86_400_000;
  const groups: Record<string, UnifiedConversation[]> = {
    Today: [],
    'Last 7 days': [],
    Earlier: [],
  };
  for (const conv of conversations) {
    const ts = Date.parse(conv.updatedAt);
    const age = Number.isFinite(ts) ? nowMs - ts : Number.POSITIVE_INFINITY;
    if (age < dayMs) groups.Today.push(conv);
    else if (age < dayMs * 7) groups['Last 7 days'].push(conv);
    else groups.Earlier.push(conv);
  }
  return (['Today', 'Last 7 days', 'Earlier'] as const)
    .filter((label) => groups[label].length > 0)
    .map((label) => ({ label, items: groups[label] }));
}

export function windowMessages(messages: UnifiedMessage[], maxItems = 12): UnifiedMessage[] {
  if (maxItems <= 0) return [];
  return messages.length <= maxItems ? messages : messages.slice(-maxItems);
}

// ---------------------------------------------------------------------------
// SSE frame parser
// ---------------------------------------------------------------------------

export interface ParsedSseEvent {
  event: string;
  data: unknown;
}

export function parseSseChunk(rawChunk: string): { events: ParsedSseEvent[]; remainder: string } {
  const normalized = rawChunk.replace(/\r\n/g, '\n');
  const frames = normalized.split('\n\n');
  const remainder = frames.pop() ?? '';
  const events: ParsedSseEvent[] = [];

  for (const frame of frames) {
    if (!frame.trim()) continue;
    let eventName = 'message';
    const dataLines: string[] = [];
    for (const line of frame.split('\n')) {
      if (line.startsWith('event:')) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith('data:')) {
        dataLines.push(line.slice(5).trim());
      }
    }
    if (dataLines.length === 0) continue;
    const rawData = dataLines.join('\n');
    try {
      events.push({ event: eventName, data: JSON.parse(rawData) });
    } catch {
      events.push({ event: eventName, data: rawData });
    }
  }

  return { events, remainder };
}
