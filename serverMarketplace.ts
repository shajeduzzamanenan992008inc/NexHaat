import { randomBytes, scryptSync, timingSafeEqual } from 'node:crypto';
import { Router, type NextFunction, type Request, type Response } from 'express';
import { rateLimit } from 'express-rate-limit';
import { resolveRateLimitKey } from './serverSecurity.ts';
import {
  INITIAL_CATEGORIES,
  INITIAL_PRODUCTS,
  INITIAL_PROMOTIONS,
  INITIAL_REVIEWS,
} from './src/data/mockData.ts';
import { createOfflineAiRouter } from './serverOfflineAI.ts';

type LocalRole = 'customer' | 'seller';

interface LocalAccount {
  id: number;
  email: string;
  full_name: string;
  phone: string;
  role: LocalRole;
  store_name?: string;
  business_address?: string;
  passwordSalt: string;
  passwordHash: string;
  is_active: boolean;
  preferred_locale: string;
  created_at: string;
}

interface LocalSession {
  token: string;
  userId: number;
  csrfToken: string;
  expiresAt: number;
}

interface ServerCartItem {
  key: string;
  product_id: number;
  variant_id: number | null;
  variant_name?: string | null;
  quantity: number;
  available_stock: number;
  price: string;
  subtotal: string;
}

interface ServerOrderItem {
  product_id: number;
  name: string;
  variant_id: number | null;
  variant_label: string | null;
  price: string;
  quantity: number;
  subtotal: string;
}

interface ServerTimelineEvent {
  id: number;
  event_type: string;
  previous_status?: string | null;
  new_status?: string | null;
  description: string;
  carrier?: string | null;
  tracking_reference?: string | null;
  actor_role: string;
  created_at: string;
}

type ServerOrderStatus =
  | 'pending'
  | 'confirmed'
  | 'processing'
  | 'shipped'
  | 'out_for_delivery'
  | 'delivered'
  | 'cancelled';

interface ServerOrder {
  id: number;
  order_number: string;
  owner_user_id: number | null;
  status: ServerOrderStatus;
  delivery_status: string;
  payment_method: 'cod' | 'sslcommerz';
  payment_status: 'pending' | 'paid' | 'cancelled' | null;
  customer_name: string;
  phone: string;
  email: string;
  address: string;
  items_subtotal: string;
  delivery_fee: string;
  discount_amount: string;
  promotion_code: string | null;
  total: string;
  return_status?: 'requested' | 'approved' | 'rejected' | null;
  return_reason?: string | null;
  created_at: string;
  items: ServerOrderItem[];
  timeline: ServerTimelineEvent[];
}

interface ServerNotification {
  id: number;
  owner_user_id: number | null;
  type: 'order' | 'promotion' | 'system' | 'delivery' | 'prime';
  message: string;
  link: string | null;
  is_read: boolean;
  created_at: string;
}

interface ServerReview {
  id: number;
  product_id: number;
  author_user_id: number | null;
  rating: number;
  comment: string;
  author_name: string;
  created_at: string;
  status: 'approved' | 'pending';
  verified_purchase: boolean;
  helpful_user_ids: Set<number>;
  base_helpful_count: number;
}

interface ServerSupportTicket {
  id: number;
  ticket_number: string;
  owner_user_id: number | null;
  subject: string;
  message: string;
  category: string;
  status: 'open' | 'in_review' | 'resolved';
  created_at: string;
}

const SESSION_COOKIE_NAME = 'nh_local_session';
const SESSION_TTL_MS = 24 * 60 * 60 * 1000;
const LOGIN_WINDOW_MS = 15 * 60 * 1000;
const MAX_LOGIN_FAILURES = 10;
const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function parseCookies(header: string | undefined): Map<string, string> {
  const cookies = new Map<string, string>();
  if (!header) return cookies;
  for (const part of header.split(';')) {
    const idx = part.indexOf('=');
    if (idx === -1) continue;
    const key = part.slice(0, idx).trim();
    const val = part.slice(idx + 1).trim();
    if (!key || key === '__proto__' || key === 'constructor' || key === 'prototype') continue;
    try {
      cookies.set(key, decodeURIComponent(val));
    } catch {
      cookies.set(key, val);
    }
  }
  return cookies;
}

function hashPassword(password: string, salt?: string): { salt: string; hash: string } {
  const effectiveSalt = salt ?? randomBytes(16).toString('hex');
  const derived = scryptSync(password, effectiveSalt, 64).toString('hex');
  return { salt: effectiveSalt, hash: derived };
}

function verifyPassword(password: string, salt: string, expectedHash: string): boolean {
  const candidate = scryptSync(password, salt, 64);
  const expected = Buffer.from(expectedHash, 'hex');
  if (candidate.length !== expected.length) return false;
  return timingSafeEqual(candidate, expected);
}

function safeTokenEquals(a: string, b: string): boolean {
  const bufA = Buffer.from(a);
  const bufB = Buffer.from(b);
  if (bufA.length !== bufB.length) return false;
  return timingSafeEqual(bufA, bufB);
}

function toCents(amount: number): number {
  return Math.round(amount * 100);
}

function centsToMoney(cents: number): string {
  return (Math.max(0, cents) / 100).toFixed(2);
}

function sanitizeText(value: unknown, maxLength: number): string {
  if (typeof value !== 'string') return '';
  return value.trim().slice(0, maxLength);
}

function isPositiveInt(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value > 0;
}

function serializePublicUser(account: LocalAccount) {
  return {
    id: account.id,
    email: account.email,
    role: account.role,
    is_active: account.is_active,
    preferred_locale: account.preferred_locale,
    is_totp_enabled: false,
  };
}

function isHttpsRequest(req: Request): boolean {
  const forwarded = req.headers['x-forwarded-proto'];
  if (typeof forwarded === 'string') {
    return forwarded.split(',')[0].trim() === 'https';
  }
  return req.secure;
}

function setSessionCookie(req: Request, res: Response, token: string): void {
  const parts = [
    `${SESSION_COOKIE_NAME}=${encodeURIComponent(token)}`,
    'Path=/',
    'HttpOnly',
    `Max-Age=${Math.floor(SESSION_TTL_MS / 1000)}`,
    'SameSite=Lax',
  ];
  if (isHttpsRequest(req)) {
    parts.push('Secure');
  }
  res.setHeader('Set-Cookie', parts.join('; '));
}

function clearSessionCookie(req: Request, res: Response): void {
  const parts = [
    `${SESSION_COOKIE_NAME}=`,
    'Path=/',
    'HttpOnly',
    'Max-Age=0',
    'SameSite=Lax',
  ];
  if (isHttpsRequest(req)) {
    parts.push('Secure');
  }
  res.setHeader('Set-Cookie', parts.join('; '));
}

export function createMarketplaceRouter(): Router {
  const router = Router();

  // Instance-scoped CSRF token for unauthenticated local form flows
  const routerCsrfToken = randomBytes(24).toString('hex');

  // In-memory accounts and sessions (local Express runtime only; not production Flask auth)
  const accounts = new Map<string, LocalAccount>();
  const accountsById = new Map<number, LocalAccount>();
  const sessions = new Map<string, LocalSession>();
  const loginFailures = new Map<string, { count: number; resetAt: number }>();
  let nextAccountId = 1;

  // Pre-map categories into the exact ApiCategory shape expected by marketplaceApi.ts
  const apiCategories = INITIAL_CATEGORIES.map((c) => ({
    id: c.id,
    name: c.name,
    slug: c.slug,
    description: c.description || '',
    image: c.image || null,
    display_image: c.image || null,
    is_active: true,
  }));

  // Pre-map products into the exact ApiProduct shape required by isApiProduct()
  const apiProducts = INITIAL_PRODUCTS.map((p) => {
    const priceNum = typeof p.price === 'number' && Number.isFinite(p.price) ? p.price : 100;
    const discountNum =
      typeof p.discount_price === 'number' && Number.isFinite(p.discount_price)
        ? p.discount_price
        : null;
    const displayNum = discountNum !== null && discountNum < priceNum ? discountNum : priceNum;

    return {
      id: p.id,
      name: p.name,
      localized_name: p.name_bn || p.name,
      description: p.description || '',
      localized_description: p.description_bn || p.description || '',
      slug: p.slug,
      brand_name: p.brand_name || null,
      seller_name: p.seller_name || 'NexHaat Verified Merchant',
      price: priceNum.toFixed(2),
      discount_price: discountNum !== null ? discountNum.toFixed(2) : null,
      display_price: displayNum.toFixed(2),
      stock:
        typeof p.stock_quantity === 'number' && Number.isSafeInteger(p.stock_quantity)
          ? p.stock_quantity
          : 30,
      sku: p.sku || `NH-${p.id}`,
      image: p.image || null,
      display_image: p.image || null,
      is_available: p.is_available ?? true,
      is_featured: p.is_featured ?? false,
      moderation_status: p.moderation_status || ('approved' as const),
      category_id: p.category_id,
      seller_id: p.seller_id || 1,
      rating: typeof p.rating === 'number' ? Math.min(5, Math.max(0, p.rating)) : 4.8,
      review_count: typeof p.review_count === 'number' ? p.review_count : 0,
      variants: Array.isArray(p.variants)
        ? p.variants.map((v, idx) => ({
            id: idx + 1,
            variant_uid: v.id,
            option_name: v.name || 'Standard',
            option_value: v.name_bn || v.name || 'সাধারণ',
            price: (displayNum + (v.priceModifier || 0)).toFixed(2),
            stock: typeof v.stock === 'number' ? v.stock : 15,
            sku: v.sku || `${p.sku || p.id}-v${idx + 1}`,
            image: v.image || p.image || null,
            color_hex: v.color_hex || null,
            attributes: v.attributes || undefined,
            attributes_bn: v.attributes_bn || undefined,
          }))
        : undefined,
    };
  });

  // In-memory marketplace state
  let serverCartItems: ServerCartItem[] = [];
  const wishlistsByScope = new Map<string, Set<number>>();
  const serverOrders: ServerOrder[] = [];
  const serverNotifications: ServerNotification[] = [];
  const serverTickets: ServerSupportTicket[] = [];
  let nextOrderId = 1;
  let nextNotificationId = 1;
  let nextTicketId = 1;
  let nextReviewId = 1;

  // Seed initial reviews from INITIAL_REVIEWS with proper numeric IDs
  const serverReviews: ServerReview[] = INITIAL_REVIEWS.map((r) => ({
    id: nextReviewId++,
    product_id: r.product_id,
    author_user_id: null,
    rating: Math.min(5, Math.max(1, Math.round(r.rating))),
    comment: r.comment,
    author_name: r.user_name,
    created_at: new Date(r.created_at).toISOString(),
    status: 'approved',
    verified_purchase: Boolean(r.verified_purchase),
    helpful_user_ids: new Set<number>(),
    base_helpful_count: typeof r.helpful_count === 'number' ? r.helpful_count : 0,
  }));

  const getActiveSession = (req: Request): LocalSession | null => {
    const cookies = parseCookies(req.headers.cookie);
    const token = cookies.get(SESSION_COOKIE_NAME);
    if (!token) return null;
    const session = sessions.get(token);
    if (!session) return null;
    if (session.expiresAt <= Date.now()) {
      sessions.delete(token);
      return null;
    }
    if (!accountsById.has(session.userId)) {
      sessions.delete(token);
      return null;
    }
    return session;
  };

  const getAuthenticatedAccount = (req: Request): LocalAccount | null => {
    const session = getActiveSession(req);
    if (!session) return null;
    return accountsById.get(session.userId) ?? null;
  };

  const getWishlistScopeKey = (req: Request): string => {
    const account = getAuthenticatedAccount(req);
    return account ? `user:${account.id}` : 'guest';
  };

  const getWishlistSet = (req: Request): Set<number> => {
    const key = getWishlistScopeKey(req);
    let set = wishlistsByScope.get(key);
    if (!set) {
      set = new Set<number>();
      wishlistsByScope.set(key, set);
    }
    return set;
  };

  const verifyCsrfForSession = (req: Request, res: Response, next: NextFunction): void => {
    const session = getActiveSession(req);
    if (!session) {
      next();
      return;
    }
    const provided = req.header('X-CSRFToken') || '';
    if (!provided || !safeTokenEquals(provided, session.csrfToken)) {
      res.status(403).json({
        success: false,
        error: {
          code: 'CSRF_ERROR',
          message: 'Missing or invalid CSRF token.',
        },
      });
      return;
    }
    next();
  };

  const pushNotification = (
    ownerUserId: number | null,
    type: ServerNotification['type'],
    message: string,
    link: string | null = null,
  ): ServerNotification => {
    const notification: ServerNotification = {
      id: nextNotificationId++,
      owner_user_id: ownerUserId,
      type,
      message,
      link,
      is_read: false,
      created_at: new Date().toISOString(),
    };
    serverNotifications.unshift(notification);
    return notification;
  };

  const serializeOrder = (order: ServerOrder) => ({
    id: order.id,
    order_number: order.order_number,
    status: order.status,
    delivery_status: order.delivery_status,
    payment_method: order.payment_method,
    payment_status: order.payment_status,
    customer_name: order.customer_name,
    phone: order.phone,
    email: order.email,
    address: order.address,
    items_subtotal: order.items_subtotal,
    delivery_fee: order.delivery_fee,
    discount_amount: order.discount_amount,
    promotion_code: order.promotion_code,
    total: order.total,
    return_status: order.return_status ?? null,
    return_reason: order.return_reason ?? null,
    created_at: order.created_at,
    items: order.items.map((item) => ({
      product_id: item.product_id,
      name: item.name,
      variant_label: item.variant_label,
      price: item.price,
      quantity: item.quantity,
      subtotal: item.subtotal,
    })),
  });

  const serializeReview = (review: ServerReview, viewerUserId: number | null) => ({
    id: review.id,
    product_id: review.product_id,
    rating: review.rating,
    comment: review.comment,
    author_name: review.author_name,
    created_at: review.created_at,
    status: review.status,
    verified_purchase: review.verified_purchase,
    helpful_count: review.base_helpful_count + review.helpful_user_ids.size,
    viewer_helpful: viewerUserId !== null ? review.helpful_user_ids.has(viewerUserId) : false,
  });

  const recomputeProductReviewStats = (productId: number) => {
    const product = apiProducts.find((p) => p.id === productId);
    if (!product) return;
    const list = serverReviews.filter((r) => r.product_id === productId && r.status === 'approved');
    if (list.length === 0) return;
    const sum = list.reduce((acc, r) => acc + r.rating, 0);
    product.rating = Number((sum / list.length).toFixed(2));
    product.review_count = list.length;
  };

  const canAccessOrder = (order: ServerOrder, account: LocalAccount | null): boolean => {
    if (order.owner_user_id === null) return true;
    return account !== null && order.owner_user_id === account.id;
  };

  const recordLoginFailure = (email: string) => {
    const now = Date.now();
    const existing = loginFailures.get(email);
    if (!existing || existing.resetAt <= now) {
      loginFailures.set(email, { count: 1, resetAt: now + LOGIN_WINDOW_MS });
      return;
    }
    existing.count += 1;
  };

  const isLoginThrottled = (email: string): boolean => {
    const existing = loginFailures.get(email);
    if (!existing) return false;
    if (existing.resetAt <= Date.now()) {
      loginFailures.delete(email);
      return false;
    }
    return existing.count >= MAX_LOGIN_FAILURES;
  };

  // --- Auth Endpoints (Local Express runtime session) ---

  // CSRF token endpoint
  router.get('/auth/csrf', (req: Request, res: Response) => {
    const session = getActiveSession(req);
    res.json({
      success: true,
      data: {
        csrf_token: session ? session.csrfToken : routerCsrfToken,
      },
    });
  });

  // Register local account (customer or seller only; never admin)
  router.post('/auth/register', (req: Request, res: Response) => {
    const body = req.body && typeof req.body === 'object' ? req.body : {};
    const rawEmail = sanitizeText(body.email, 255).toLowerCase();
    const fullName = sanitizeText(body.full_name, 120);
    const phone = sanitizeText(body.phone, 30);
    const password = typeof body.password === 'string' ? body.password : '';
    const requestedRole = body.role === 'seller' ? 'seller' : 'customer';
    const storeName = sanitizeText(body.store_name, 120);
    const businessAddress = sanitizeText(body.business_address, 300);

    if (!rawEmail || !EMAIL_REGEX.test(rawEmail)) {
      return res.status(422).json({
        success: false,
        error: { code: 'VALIDATION_ERROR', message: 'A valid email address is required.' },
      });
    }
    if (fullName.length < 2) {
      return res.status(422).json({
        success: false,
        error: { code: 'VALIDATION_ERROR', message: 'Full name must be at least 2 characters.' },
      });
    }
    if (phone.length < 7) {
      return res.status(422).json({
        success: false,
        error: { code: 'VALIDATION_ERROR', message: 'A valid phone number is required.' },
      });
    }
    if (password.length < 8 || password.length > 128) {
      return res.status(422).json({
        success: false,
        error: {
          code: 'VALIDATION_ERROR',
          message: 'Password must be between 8 and 128 characters.',
        },
      });
    }
    if (accounts.has(rawEmail)) {
      return res.status(409).json({
        success: false,
        error: { code: 'ACCOUNT_EXISTS', message: 'An account with this email already exists.' },
      });
    }

    const { salt, hash } = hashPassword(password);
    const account: LocalAccount = {
      id: nextAccountId++,
      email: rawEmail,
      full_name: fullName,
      phone,
      role: requestedRole,
      ...(requestedRole === 'seller' && storeName ? { store_name: storeName } : {}),
      ...(businessAddress ? { business_address: businessAddress } : {}),
      passwordSalt: salt,
      passwordHash: hash,
      is_active: true,
      preferred_locale: 'en',
      created_at: new Date().toISOString(),
    };

    accounts.set(rawEmail, account);
    accountsById.set(account.id, account);
    pushNotification(
      account.id,
      'system',
      `Welcome to NexHaat, ${account.full_name}! Your local marketplace account is ready.`,
      'home',
    );

    return res.status(201).json({
      success: true,
      data: {
        email: account.email,
        role: account.role,
        expires_at: new Date(Date.now() + 15 * 60 * 1000).toISOString(),
        verification_mode: 'local_session',
      },
    });
  });

  // Login endpoint
  const loginRateLimit = rateLimit({
    windowMs: 60_000,
    limit: 10,
    keyGenerator: resolveRateLimitKey,
    message: { error: 'Request limit reached. Please try again later.' },
  });
  router.post('/auth/login', loginRateLimit, (req: Request, res: Response) => {
    const body = req.body && typeof req.body === 'object' ? req.body : {};
    const rawEmail = sanitizeText(body.email, 255).toLowerCase();
    const password = typeof body.password === 'string' ? body.password : '';

    if (!rawEmail || !EMAIL_REGEX.test(rawEmail) || !password || password.length > 128) {
      return res.status(422).json({
        success: false,
        error: { code: 'VALIDATION_ERROR', message: 'Email and password are required.' },
      });
    }

    if (isLoginThrottled(rawEmail)) {
      return res.status(429).json({
        success: false,
        error: {
          code: 'RATE_LIMITED',
          message: 'Too many failed sign-in attempts. Please wait and try again.',
        },
      });
    }

    const account = accounts.get(rawEmail);
    if (!account || !account.is_active || !verifyPassword(password, account.passwordSalt, account.passwordHash)) {
      recordLoginFailure(rawEmail);
      return res.status(401).json({
        success: false,
        error: {
          code: 'INVALID_CREDENTIALS',
          message: 'Invalid email or password.',
        },
      });
    }

    loginFailures.delete(rawEmail);

    const token = randomBytes(32).toString('hex');
    const csrfToken = randomBytes(24).toString('hex');
    sessions.set(token, {
      token,
      userId: account.id,
      csrfToken,
      expiresAt: Date.now() + SESSION_TTL_MS,
    });
    setSessionCookie(req, res, token);

    return res.json({
      success: true,
      data: serializePublicUser(account),
    });
  });

  // Logout endpoint
  router.post('/auth/logout', verifyCsrfForSession, (req: Request, res: Response) => {
    const cookies = parseCookies(req.headers.cookie);
    const token = cookies.get(SESSION_COOKIE_NAME);
    if (token) {
      sessions.delete(token);
    }
    clearSessionCookie(req, res);
    return res.json({
      success: true,
      data: { logged_out: true },
    });
  });

  // Current user session endpoint
  router.get('/auth/me', (req: Request, res: Response) => {
    const account = getAuthenticatedAccount(req);
    if (!account) {
      return res.status(401).json({
        success: false,
        error: {
          code: 'UNAUTHENTICATED',
          message: 'No active marketplace session.',
        },
      });
    }
    return res.json({
      success: true,
      data: serializePublicUser(account),
    });
  });

  // 2FA status endpoint
  router.get('/auth/2fa/status', (_req: Request, res: Response) => {
    res.json({
      success: true,
      data: {
        enabled: false,
        confirmed_at: null,
        backup_codes_remaining: 0,
      },
    });
  });

  // --- Catalog Endpoints ---

  router.get('/categories', (_req: Request, res: Response) => {
    res.json({
      success: true,
      data: apiCategories,
    });
  });

  router.get('/categories/:slug', (req: Request, res: Response) => {
    const slug = req.params.slug;
    const category = apiCategories.find((c) => c.slug === slug);
    if (!category) {
      return res.status(404).json({
        success: false,
        error: { code: 'NOT_FOUND', message: 'Category not found' },
      });
    }

    let filtered = apiProducts.filter((p) => p.category_id === category.id);
    const q = typeof req.query.q === 'string' ? req.query.q.trim().toLowerCase() : '';
    if (q) {
      filtered = filtered.filter(
        (p) =>
          p.name.toLowerCase().includes(q) ||
          (p.localized_name && p.localized_name.toLowerCase().includes(q)) ||
          p.description.toLowerCase().includes(q) ||
          (p.brand_name && p.brand_name.toLowerCase().includes(q)),
      );
    }

    const brandsParam =
      typeof req.query.brands === 'string'
        ? req.query.brands
            .split(',')
            .map((b) => b.trim().toLowerCase())
            .filter(Boolean)
        : [];
    if (brandsParam.length > 0) {
      filtered = filtered.filter(
        (p) => p.brand_name && brandsParam.includes(p.brand_name.toLowerCase()),
      );
    }
    if (req.query.express === '1' || req.query.express === 'true') {
      filtered = filtered.filter((p) => p.is_featured || (p.rating ?? 0) >= 4.8);
    }
    const page = Math.max(1, parseInt(String(req.query.page || '1'), 10) || 1);
    const limit = Math.max(1, Math.min(100, parseInt(String(req.query.limit || '24'), 10) || 24));
    const start = (page - 1) * limit;
    const paginated = filtered.slice(start, start + limit);

    return res.json({
      success: true,
      data: paginated,
      pagination: {
        page,
        limit,
        total: filtered.length,
      },
    });
  });

  router.get('/brands', (_req: Request, res: Response) => {
    const counts: Record<string, number> = {};
    apiProducts.forEach((p) => {
      if (p.brand_name) {
        counts[p.brand_name] = (counts[p.brand_name] || 0) + 1;
      }
    });
    const brands = Object.entries(counts)
      .map(([name, count]) => ({ name, count }))
      .sort((a, b) => b.count - a.count);
    res.json({
      success: true,
      data: brands,
    });
  });

  router.get('/products', (req: Request, res: Response) => {
    let items = [...apiProducts];

    const q = typeof req.query.q === 'string' ? req.query.q.trim().toLowerCase() : '';
    if (q) {
      items = items.filter(
        (p) =>
          p.name.toLowerCase().includes(q) ||
          (p.localized_name && p.localized_name.toLowerCase().includes(q)) ||
          p.description.toLowerCase().includes(q) ||
          (p.localized_description && p.localized_description.toLowerCase().includes(q)) ||
          (p.brand_name && p.brand_name.toLowerCase().includes(q)) ||
          (p.seller_name && p.seller_name.toLowerCase().includes(q)),
      );
    }

    const categoryId = req.query.category_id ? parseInt(String(req.query.category_id), 10) : undefined;
    if (categoryId && Number.isFinite(categoryId)) {
      items = items.filter((p) => p.category_id === categoryId);
    }

    const brandsParam =
      typeof req.query.brands === 'string'
        ? req.query.brands
            .split(',')
            .map((b) => b.trim().toLowerCase())
            .filter(Boolean)
        : [];
    if (brandsParam.length > 0) {
      items = items.filter((p) => p.brand_name && brandsParam.includes(p.brand_name.toLowerCase()));
    }

    if (req.query.express === '1' || req.query.express === 'true') {
      items = items.filter((p) => p.is_featured || (p.rating ?? 0) >= 4.8);
    }

    if (req.query.in_stock === '1' || req.query.in_stock === 'true') {
      items = items.filter((p) => p.stock > 0 && p.is_available);
    }

    if (req.query.discount === '1' || req.query.discount === 'true') {
      items = items.filter(
        (p) => p.discount_price !== null && Number(p.discount_price) < Number(p.price),
      );
    }

    const minPrice = parseFloat(String(req.query.min_price || ''));
    if (!Number.isNaN(minPrice)) {
      items = items.filter((p) => Number(p.display_price) >= minPrice);
    }

    const maxPrice = parseFloat(String(req.query.max_price || ''));
    if (!Number.isNaN(maxPrice)) {
      items = items.filter((p) => Number(p.display_price) <= maxPrice);
    }

    const minRating = parseFloat(String(req.query.min_rating || ''));
    if (!Number.isNaN(minRating)) {
      items = items.filter((p) => (p.rating ?? 0) >= minRating);
    }

    const sort = String(req.query.sort || 'featured');
    if (sort === 'price_asc') {
      items.sort((a, b) => Number(a.display_price) - Number(b.display_price));
    } else if (sort === 'price_desc') {
      items.sort((a, b) => Number(b.display_price) - Number(a.display_price));
    } else if (sort === 'newest') {
      items.sort((a, b) => b.id - a.id);
    }

    const page = Math.max(1, parseInt(String(req.query.page || '1'), 10) || 1);
    const limit = Math.max(1, Math.min(100, parseInt(String(req.query.limit || '24'), 10) || 24));
    const start = (page - 1) * limit;
    const paginated = items.slice(start, start + limit);

    return res.json({
      success: true,
      data: paginated,
      pagination: {
        page,
        limit,
        total: items.length,
      },
    });
  });

  // --- Reviews Endpoints (matches marketplaceApi.ts + legacy alias) ---

  router.get('/products/:id/reviews', (req: Request, res: Response) => {
    const productId = parseInt(req.params.id, 10);
    if (!Number.isSafeInteger(productId) || productId <= 0) {
      return res.status(400).json({
        success: false,
        error: { code: 'VALIDATION_ERROR', message: 'Invalid product ID.' },
      });
    }
    const product = apiProducts.find((p) => p.id === productId);
    if (!product) {
      return res.status(404).json({
        success: false,
        error: { code: 'NOT_FOUND', message: 'Product not found.' },
      });
    }

    const viewer = getAuthenticatedAccount(req);
    const matching = serverReviews
      .filter((r) => r.product_id === productId && r.status === 'approved')
      .map((r) => serializeReview(r, viewer?.id ?? null));

    const average =
      matching.length > 0
        ? Number((matching.reduce((acc, r) => acc + r.rating, 0) / matching.length).toFixed(2))
        : 0;

    return res.json({
      success: true,
      data: {
        product_id: productId,
        summary: {
          count: matching.length,
          average,
        },
        reviews: matching,
      },
    });
  });

  router.post('/products/:id/reviews', verifyCsrfForSession, (req: Request, res: Response) => {
    const account = getAuthenticatedAccount(req);
    if (!account) {
      return res.status(401).json({
        success: false,
        error: { code: 'UNAUTHENTICATED', message: 'Sign in to submit a product review.' },
      });
    }

    const productId = parseInt(req.params.id, 10);
    if (!Number.isSafeInteger(productId) || productId <= 0) {
      return res.status(400).json({
        success: false,
        error: { code: 'VALIDATION_ERROR', message: 'Invalid product ID.' },
      });
    }
    const product = apiProducts.find((p) => p.id === productId);
    if (!product) {
      return res.status(404).json({
        success: false,
        error: { code: 'NOT_FOUND', message: 'Product not found.' },
      });
    }

    const body = req.body && typeof req.body === 'object' ? req.body : {};
    const rating = body.rating;
    const comment = sanitizeText(body.comment, 1000);

    if (typeof rating !== 'number' || !Number.isSafeInteger(rating) || rating < 1 || rating > 5) {
      return res.status(422).json({
        success: false,
        error: { code: 'VALIDATION_ERROR', message: 'Rating must be an integer between 1 and 5.' },
      });
    }
    if (comment.length < 3) {
      return res.status(422).json({
        success: false,
        error: { code: 'VALIDATION_ERROR', message: 'Review comment must be at least 3 characters.' },
      });
    }

    const hasDeliveredPurchase = serverOrders.some(
      (order) =>
        order.owner_user_id === account.id &&
        order.status === 'delivered' &&
        order.items.some((item) => item.product_id === productId),
    );

    const newReview: ServerReview = {
      id: nextReviewId++,
      product_id: productId,
      author_user_id: account.id,
      rating,
      comment,
      author_name: account.full_name,
      created_at: new Date().toISOString(),
      status: 'approved',
      verified_purchase: hasDeliveredPurchase,
      helpful_user_ids: new Set<number>(),
      base_helpful_count: 0,
    };

    serverReviews.unshift(newReview);
    recomputeProductReviewStats(productId);

    return res.status(201).json({
      success: true,
      data: serializeReview(newReview, account.id),
    });
  });

  router.post(
    '/products/:id/reviews/:reviewId/helpful',
    verifyCsrfForSession,
    (req: Request, res: Response) => {
      const account = getAuthenticatedAccount(req);
      if (!account) {
        return res.status(401).json({
          success: false,
          error: { code: 'UNAUTHENTICATED', message: 'Sign in to mark a review helpful.' },
        });
      }

      const productId = parseInt(req.params.id, 10);
      const reviewId = parseInt(req.params.reviewId, 10);
      const review = serverReviews.find(
        (r) => r.id === reviewId && r.product_id === productId,
      );
      if (!review) {
        return res.status(404).json({
          success: false,
          error: { code: 'NOT_FOUND', message: 'Review not found.' },
        });
      }

      let helpful: boolean;
      if (review.helpful_user_ids.has(account.id)) {
        review.helpful_user_ids.delete(account.id);
        helpful = false;
      } else {
        review.helpful_user_ids.add(account.id);
        helpful = true;
      }

      return res.json({
        success: true,
        data: {
          helpful,
          count: review.base_helpful_count + review.helpful_user_ids.size,
        },
      });
    },
  );

  // Legacy reviews path alias kept for compatibility
  router.get('/reviews/product/:id', (req: Request, res: Response) => {
    const productId = parseInt(req.params.id, 10);
    const viewer = getAuthenticatedAccount(req);
    const matching = serverReviews
      .filter((r) => r.product_id === productId && r.status === 'approved')
      .map((r) => serializeReview(r, viewer?.id ?? null));
    res.json({
      success: true,
      data: {
        reviews: matching,
        total: matching.length,
      },
    });
  });

  // Product detail by ID or Slug
  router.get('/products/:idOrSlug', (req: Request, res: Response) => {
    const idOrSlug = req.params.idOrSlug;
    const id = parseInt(idOrSlug, 10);
    const product = apiProducts.find((p) => (!Number.isNaN(id) && p.id === id) || p.slug === idOrSlug);
    if (!product) {
      return res.status(404).json({
        success: false,
        error: { code: 'NOT_FOUND', message: 'Product not found' },
      });
    }
    return res.json({
      success: true,
      data: product,
    });
  });

  // Product variants endpoint
  router.get('/products/:idOrSlug/variants', (req: Request, res: Response) => {
    const idOrSlug = req.params.idOrSlug;
    const id = parseInt(idOrSlug, 10);
    const product = apiProducts.find((p) => (!Number.isNaN(id) && p.id === id) || p.slug === idOrSlug);
    if (!product) {
      return res.status(404).json({
        success: false,
        error: { code: 'NOT_FOUND', message: 'Product not found.' },
      });
    }
    return res.json({
      success: true,
      data: {
        product_id: product.id,
        variants: product.variants || [],
      },
    });
  });

  // --- Cart Endpoints (Authoritative Variant & Stock Validation) ---

  router.get('/cart', (_req: Request, res: Response) => {
    const subtotalCents = serverCartItems.reduce((acc, item) => acc + toCents(Number(item.subtotal)), 0);
    res.json({
      success: true,
      data: {
        items: serverCartItems,
        subtotal: centsToMoney(subtotalCents),
      },
    });
  });

  router.post('/cart/items', verifyCsrfForSession, (req: Request, res: Response) => {
    const body = req.body && typeof req.body === 'object' ? req.body : {};
    const productId = body.product_id;
    if (!isPositiveInt(productId)) {
      return res.status(422).json({
        success: false,
        error: { code: 'VALIDATION_ERROR', message: 'product_id must be a valid integer.' },
      });
    }

    const product = apiProducts.find((p) => p.id === productId);
    if (!product || !product.is_available) {
      return res.status(404).json({
        success: false,
        error: { code: 'NOT_FOUND', message: 'Product is unavailable.' },
      });
    }

    const activeVariants = product.variants || [];
    const variantIdRaw = body.variant_id;

    if (activeVariants.length > 0 && (variantIdRaw === null || variantIdRaw === undefined || variantIdRaw === '')) {
      return res.status(422).json({
        success: false,
        error: { code: 'VALIDATION_ERROR', message: 'Choose an active product variant.' },
      });
    }

    let matchedVariant: (typeof activeVariants)[0] | undefined;
    if (variantIdRaw !== null && variantIdRaw !== undefined && variantIdRaw !== '') {
      matchedVariant = activeVariants.find(
        (v) =>
          v.id === Number(variantIdRaw) ||
          v.variant_uid === String(variantIdRaw) ||
          v.sku === String(variantIdRaw),
      );
      if (!matchedVariant) {
        return res.status(404).json({
          success: false,
          error: { code: 'NOT_FOUND', message: 'Product variant not found.' },
        });
      }
    }

    const availableStock = matchedVariant ? matchedVariant.stock : product.stock;
    if (availableStock <= 0) {
      return res.status(409).json({
        success: false,
        error: { code: 'OUT_OF_STOCK', message: 'Product is out of stock.' },
      });
    }

    const quantity = body.quantity ?? 1;
    if (typeof quantity !== 'number' || !Number.isSafeInteger(quantity) || quantity < 1 || quantity > 20) {
      return res.status(422).json({
        success: false,
        error: { code: 'VALIDATION_ERROR', message: 'quantity must be between 1 and 20.' },
      });
    }

    if (quantity > availableStock) {
      return res.status(409).json({
        success: false,
        error: { code: 'OUT_OF_STOCK', message: 'Requested quantity exceeds available stock.' },
      });
    }

    const itemKey = matchedVariant ? `${product.id}:${matchedVariant.id}` : String(product.id);
    const unitPrice = matchedVariant ? matchedVariant.price : product.display_price;
    const unitCents = toCents(Number(unitPrice));
    const existingIndex = serverCartItems.findIndex((i) => i.key === itemKey);

    if (existingIndex > -1) {
      const newQty = serverCartItems[existingIndex].quantity + quantity;
      if (newQty > availableStock) {
        return res.status(409).json({
          success: false,
          error: { code: 'OUT_OF_STOCK', message: 'Requested quantity exceeds available stock.' },
        });
      }
      serverCartItems[existingIndex].quantity = newQty;
      serverCartItems[existingIndex].subtotal = centsToMoney(unitCents * newQty);
    } else {
      serverCartItems.push({
        key: itemKey,
        product_id: product.id,
        variant_id: matchedVariant ? matchedVariant.id : null,
        variant_name: matchedVariant ? matchedVariant.option_name : null,
        quantity,
        available_stock: availableStock,
        price: unitPrice,
        subtotal: centsToMoney(unitCents * quantity),
      });
    }

    return res.status(201).json({
      success: true,
      data: {
        message: 'Cart item added.',
        items: serverCartItems,
      },
    });
  });

  router.patch('/cart/items/:key', verifyCsrfForSession, (req: Request, res: Response) => {
    const key = decodeURIComponent(req.params.key);
    const item = serverCartItems.find((i) => i.key === key);
    if (!item) {
      return res.status(404).json({
        success: false,
        error: { code: 'NOT_FOUND', message: 'Cart item not found.' },
      });
    }
    const quantity = req.body?.quantity;
    if (typeof quantity !== 'number' || !Number.isSafeInteger(quantity) || quantity < 0 || quantity > 20) {
      return res.status(422).json({
        success: false,
        error: { code: 'VALIDATION_ERROR', message: 'quantity must be between 0 and 20.' },
      });
    }
    if (quantity === 0) {
      serverCartItems = serverCartItems.filter((i) => i.key !== key);
      return res.json({ success: true, data: { items: serverCartItems } });
    }
    if (quantity > item.available_stock) {
      return res.status(409).json({
        success: false,
        error: { code: 'OUT_OF_STOCK', message: 'Requested quantity exceeds available stock.' },
      });
    }
    item.quantity = quantity;
    item.subtotal = centsToMoney(toCents(Number(item.price)) * quantity);
    return res.json({ success: true, data: { items: serverCartItems } });
  });

  router.delete('/cart/items/:key', verifyCsrfForSession, (req: Request, res: Response) => {
    const key = decodeURIComponent(req.params.key);
    serverCartItems = serverCartItems.filter((i) => i.key !== key);
    return res.json({
      success: true,
      data: { message: 'Item removed from cart.', items: serverCartItems },
    });
  });

  router.delete('/cart', verifyCsrfForSession, (_req: Request, res: Response) => {
    serverCartItems = [];
    return res.json({ success: true, data: { message: 'Cart cleared.' } });
  });

  // --- Checkout & Orders Endpoints ---

  router.post('/checkout', verifyCsrfForSession, (req: Request, res: Response) => {
    if (serverCartItems.length === 0) {
      return res.status(422).json({
        success: false,
        error: { code: 'EMPTY_CART', message: 'Add items to your cart before checking out.' },
      });
    }

    const account = getAuthenticatedAccount(req);
    const body = req.body && typeof req.body === 'object' ? req.body : {};
    const customerName = sanitizeText(body.customer_name, 120) || account?.full_name || 'Customer';
    const phone = sanitizeText(body.phone, 30) || account?.phone || '';
    const address = sanitizeText(body.address, 400);
    const paymentMethod: 'cod' | 'sslcommerz' = body.payment_method === 'cod' ? 'cod' : 'sslcommerz';
    const requestedPromo = sanitizeText(body.promotion_code, 40).toUpperCase();

    if (!phone || !address) {
      return res.status(422).json({
        success: false,
        error: { code: 'VALIDATION_ERROR', message: 'Phone and delivery address are required.' },
      });
    }

    // Validate live stock of every cart item atomically before creating order
    for (const item of serverCartItems) {
      const product = apiProducts.find((p) => p.id === item.product_id);
      if (!product || !product.is_available) {
        return res.status(409).json({
          success: false,
          error: {
            code: 'OUT_OF_STOCK',
            message: 'Product is no longer available.',
          },
        });
      }
      let currentStock = product.stock;
      let variantName = '';
      if (item.variant_id) {
        const v = product.variants?.find((varItem) => varItem.id === item.variant_id);
        if (!v) {
          return res.status(409).json({
            success: false,
            error: {
              code: 'OUT_OF_STOCK',
              message: 'Product variant is no longer available.',
            },
          });
        }
        currentStock = v.stock;
        variantName = v.option_name;
      }
      if (currentStock < item.quantity) {
        return res.status(409).json({
          success: false,
          error: {
            code: 'OUT_OF_STOCK',
            message: `Item "${product.name}"${variantName ? ` (${variantName})` : ''} is no longer available in the requested quantity. Current stock: ${currentStock}.`,
          },
        });
      }
    }

    // Compute authoritative totals using integer cents
    const itemsSubtotalCents = serverCartItems.reduce(
      (acc, i) => acc + toCents(Number(i.subtotal)),
      0,
    );
    const deliveryFeeCents = 6000; // BDT 60.00
    let discountCents = 0;
    let appliedPromoCode: string | null = null;

    if (requestedPromo) {
      const promo = INITIAL_PROMOTIONS.find((p) => p.code === requestedPromo && p.is_active);
      if (promo && itemsSubtotalCents >= toCents(promo.min_spend)) {
        if (promo.discount_percent) {
          discountCents = Math.round((itemsSubtotalCents * promo.discount_percent) / 100);
        } else if (promo.discount_amount) {
          discountCents = toCents(promo.discount_amount);
        }
        discountCents = Math.min(discountCents, itemsSubtotalCents);
        appliedPromoCode = promo.code;
      }
    }

    const totalCents = Math.max(0, itemsSubtotalCents + deliveryFeeCents - discountCents);

    // Decrement stock after all validation succeeds
    const orderItems: ServerOrderItem[] = [];
    for (const item of serverCartItems) {
      const product = apiProducts.find((p) => p.id === item.product_id);
      if (product) {
        if (item.variant_id && product.variants) {
          const v = product.variants.find((varItem) => varItem.id === item.variant_id);
          if (v) v.stock = Math.max(0, v.stock - item.quantity);
        } else {
          product.stock = Math.max(0, product.stock - item.quantity);
        }
      }
      orderItems.push({
        product_id: item.product_id,
        name: product ? product.name : 'Marketplace Item',
        variant_id: item.variant_id,
        variant_label: item.variant_name || null,
        price: item.price,
        quantity: item.quantity,
        subtotal: item.subtotal,
      });
    }

    const orderId = nextOrderId++;
    const orderNumber = `NH-ORD-${String(orderId).padStart(4, '0')}-${Date.now().toString().slice(-4)}`;
    const nowIso = new Date().toISOString();

    const createdOrder: ServerOrder = {
      id: orderId,
      order_number: orderNumber,
      owner_user_id: account?.id ?? null,
      status: 'pending',
      delivery_status: 'unassigned',
      payment_method: paymentMethod,
      payment_status: paymentMethod === 'cod' ? null : 'pending',
      customer_name: customerName,
      phone,
      email: account?.email ?? 'guest@nexhaat.local',
      address,
      items_subtotal: centsToMoney(itemsSubtotalCents),
      delivery_fee: centsToMoney(deliveryFeeCents),
      discount_amount: centsToMoney(discountCents),
      promotion_code: appliedPromoCode,
      total: centsToMoney(totalCents),
      return_status: null,
      return_reason: null,
      created_at: nowIso,
      items: orderItems,
      timeline: [
        {
          id: 1,
          event_type: 'created',
          previous_status: null,
          new_status: 'pending',
          description:
            paymentMethod === 'cod'
              ? 'Order placed with Cash on Delivery'
              : 'Order created and awaiting online payment confirmation',
          actor_role: 'system',
          created_at: nowIso,
        },
      ],
    };

    serverOrders.unshift(createdOrder);
    serverCartItems = [];

    pushNotification(
      account?.id ?? null,
      'order',
      `Order ${orderNumber} placed (${createdOrder.total} BDT).`,
      'my-orders',
    );

    if (paymentMethod === 'cod') {
      return res.json({
        success: true,
        data: {
          orders: [serializeOrder(createdOrder)],
        },
      });
    }

    return res.json({
      success: true,
      data: {
        orders: [serializeOrder(createdOrder)],
        checkout_group: `NH-GRP-${Date.now().toString().slice(-6)}`,
        payment_status: 'pending',
        checkout_url: `https://sandbox.sslcommerz.com/gwprocess/v4/simulator?order=${encodeURIComponent(orderNumber)}`,
        payment_status_url: `/api/v1/payments/${encodeURIComponent(orderNumber)}`,
      },
    });
  });

  // --- Wishlist Endpoints ---

  router.get('/wishlist', (req: Request, res: Response) => {
    const set = getWishlistSet(req);
    const products = apiProducts.filter((p) => set.has(p.id));
    res.json({
      success: true,
      data: { count: products.length, products },
    });
  });

  router.post('/wishlist/items', verifyCsrfForSession, (req: Request, res: Response) => {
    const productId = req.body?.product_id;
    if (!isPositiveInt(productId)) {
      return res.status(422).json({
        success: false,
        error: { code: 'VALIDATION_ERROR', message: 'product_id must be a valid integer.' },
      });
    }
    const exists = apiProducts.some((p) => p.id === productId);
    if (!exists) {
      return res.status(404).json({
        success: false,
        error: { code: 'NOT_FOUND', message: 'Product not found.' },
      });
    }
    const set = getWishlistSet(req);
    set.add(productId);
    return res.status(201).json({
      success: true,
      data: { message: 'Item added to wishlist', product_id: productId, count: set.size },
    });
  });

  router.delete(
    '/wishlist/items/:productId',
    verifyCsrfForSession,
    (req: Request, res: Response) => {
      const productId = parseInt(req.params.productId, 10);
      if (!Number.isSafeInteger(productId) || productId <= 0) {
        return res.status(422).json({
          success: false,
          error: { code: 'VALIDATION_ERROR', message: 'productId must be a valid integer.' },
        });
      }
      const set = getWishlistSet(req);
      set.delete(productId);
      return res.json({
        success: true,
        data: { message: 'Item removed from wishlist', product_id: productId, count: set.size },
      });
    },
  );

  // --- Orders, Cancel, Return, Payment Status & Timeline ---

  router.get('/orders', (req: Request, res: Response) => {
    const account = getAuthenticatedAccount(req);
    const visibleOrders = serverOrders
      .filter((order) =>
        account ? order.owner_user_id === account.id : order.owner_user_id === null,
      )
      .map(serializeOrder);
    res.json({
      success: true,
      data: visibleOrders,
    });
  });

  router.post(
    '/orders/:orderNumber/cancel',
    verifyCsrfForSession,
    (req: Request, res: Response) => {
      const account = getAuthenticatedAccount(req);
      const order = serverOrders.find((o) => o.order_number === req.params.orderNumber);
      if (!order || !canAccessOrder(order, account)) {
        return res.status(404).json({
          success: false,
          error: { code: 'NOT_FOUND', message: 'Order not found.' },
        });
      }
      if (!['pending', 'confirmed'].includes(order.status)) {
        return res.status(409).json({
          success: false,
          error: {
            code: 'INVALID_STATE',
            message: 'Only pending or confirmed orders can be cancelled.',
          },
        });
      }

      const previousStatus = order.status;
      order.status = 'cancelled';
      order.delivery_status = 'cancelled';
      if (order.payment_status === 'pending') {
        order.payment_status = 'cancelled';
      }

      // Restore inventory stock
      for (const item of order.items) {
        const product = apiProducts.find((p) => p.id === item.product_id);
        if (!product) continue;
        if (item.variant_id && product.variants) {
          const variant = product.variants.find((v) => v.id === item.variant_id);
          if (variant) variant.stock += item.quantity;
        } else {
          product.stock += item.quantity;
        }
      }

      order.timeline.push({
        id: order.timeline.length + 1,
        event_type: 'status',
        previous_status: previousStatus,
        new_status: 'cancelled',
        description: 'Order cancelled by customer; reserved stock restored',
        actor_role: account ? account.role : 'customer',
        created_at: new Date().toISOString(),
      });

      pushNotification(
        order.owner_user_id,
        'order',
        `Order ${order.order_number} was cancelled.`,
        'my-orders',
      );

      return res.json({
        success: true,
        data: serializeOrder(order),
      });
    },
  );

  router.post(
    '/orders/:orderNumber/return',
    verifyCsrfForSession,
    (req: Request, res: Response) => {
      const account = getAuthenticatedAccount(req);
      const order = serverOrders.find((o) => o.order_number === req.params.orderNumber);
      if (!order || !canAccessOrder(order, account)) {
        return res.status(404).json({
          success: false,
          error: { code: 'NOT_FOUND', message: 'Order not found.' },
        });
      }
      if (order.status !== 'delivered') {
        return res.status(409).json({
          success: false,
          error: {
            code: 'INVALID_STATE',
            message: 'Return requests are only accepted for delivered orders.',
          },
        });
      }

      const reason = sanitizeText(req.body?.reason, 500);
      if (reason.length < 3) {
        return res.status(422).json({
          success: false,
          error: {
            code: 'VALIDATION_ERROR',
            message: 'Please provide a brief return reason (at least 3 characters).',
          },
        });
      }

      order.return_status = 'requested';
      order.return_reason = reason;
      order.timeline.push({
        id: order.timeline.length + 1,
        event_type: 'return',
        previous_status: order.status,
        new_status: 'return_requested',
        description: `Return requested: ${reason}`,
        actor_role: account ? account.role : 'customer',
        created_at: new Date().toISOString(),
      });

      pushNotification(
        order.owner_user_id,
        'order',
        `Return requested for order ${order.order_number}.`,
        'my-orders',
      );

      return res.json({
        success: true,
        data: serializeOrder(order),
      });
    },
  );

  router.get('/payments/:orderNumber', (req: Request, res: Response) => {
    const account = getAuthenticatedAccount(req);
    const order = serverOrders.find((o) => o.order_number === req.params.orderNumber);
    if (!order || !canAccessOrder(order, account)) {
      return res.status(404).json({
        success: false,
        error: { code: 'NOT_FOUND', message: 'Payment record not found.' },
      });
    }
    return res.json({
      success: true,
      data: {
        order_number: order.order_number,
        payment_method: order.payment_method,
        payment_status: order.payment_status ?? 'pending',
        amount: order.total,
        currency: 'BDT',
      },
    });
  });

  router.get('/orders/:orderNumber/timeline', (req: Request, res: Response) => {
    const account = getAuthenticatedAccount(req);
    const orderNumber = req.params.orderNumber;
    const order = serverOrders.find((o) => o.order_number === orderNumber);
    if (order) {
      if (!canAccessOrder(order, account)) {
        return res.status(404).json({
          success: false,
          error: { code: 'NOT_FOUND', message: 'Order not found.' },
        });
      }
      return res.json({
        success: true,
        data: {
          order_number: order.order_number,
          status: order.status,
          delivery_status: order.delivery_status,
          events: order.timeline,
        },
      });
    }

    // Preserve sample timeline for preview sample order IDs when browsing without a server order
    const now = Date.now();
    return res.json({
      success: true,
      data: {
        order_number: orderNumber,
        status: 'shipped',
        delivery_status: 'out_for_delivery',
        events: [
          {
            id: 1,
            event_type: 'created',
            new_status: 'confirmed',
            description: 'Order placed and verified by NexHaat',
            actor_role: 'system',
            created_at: new Date(now - 80 * 60 * 1000).toISOString(),
          },
          {
            id: 2,
            event_type: 'status',
            previous_status: 'confirmed',
            new_status: 'processing',
            description: 'Seller packaged the products with cold-chain care',
            actor_role: 'seller',
            created_at: new Date(now - 55 * 60 * 1000).toISOString(),
          },
          {
            id: 3,
            event_type: 'delivery',
            previous_status: 'processing',
            new_status: 'shipped',
            description: 'Package picked up from seller hub for transit',
            carrier: 'NexHaat Express Fleet',
            tracking_reference: `NX-EXP-${orderNumber.slice(-4)}`,
            actor_role: 'rider',
            created_at: new Date(now - 30 * 60 * 1000).toISOString(),
          },
        ],
      },
    });
  });

  // --- Notifications Endpoints ---

  router.get('/notifications', (req: Request, res: Response) => {
    const account = getAuthenticatedAccount(req);
    const items = serverNotifications.filter((n) =>
      account ? n.owner_user_id === account.id : n.owner_user_id === null,
    );
    res.json({
      success: true,
      data: {
        notifications: items.map((n) => ({
          id: n.id,
          type: n.type,
          message: n.message,
          link: n.link,
          is_read: n.is_read,
          created_at: n.created_at,
        })),
      },
    });
  });

  router.post(
    '/notifications/:id/read',
    verifyCsrfForSession,
    (req: Request, res: Response) => {
      const account = getAuthenticatedAccount(req);
      const id = parseInt(req.params.id, 10);
      const notification = serverNotifications.find((n) => n.id === id);
      if (
        !notification ||
        (account ? notification.owner_user_id !== account.id : notification.owner_user_id !== null)
      ) {
        return res.status(404).json({
          success: false,
          error: { code: 'NOT_FOUND', message: 'Notification not found.' },
        });
      }
      notification.is_read = true;
      return res.json({
        success: true,
        data: { id: notification.id, is_read: true },
      });
    },
  );

  router.post(
    '/notifications/read-all',
    verifyCsrfForSession,
    (req: Request, res: Response) => {
      const account = getAuthenticatedAccount(req);
      let count = 0;
      for (const n of serverNotifications) {
        const owned = account ? n.owner_user_id === account.id : n.owner_user_id === null;
        if (owned && !n.is_read) {
          n.is_read = true;
          count += 1;
        }
      }
      res.json({
        success: true,
        data: { count },
      });
    },
  );

  // --- Support Tickets Endpoints ---
  const SUPPORT_CATEGORIES = new Set(['order', 'delivery', 'returns', 'account', 'product', 'other']);
  const SUPPORT_DUPLICATE_WINDOW_MS = 60 * 1000;

  router.get('/support/tickets', (req: Request, res: Response) => {
    const rawPage = req.query.page;
    const rawLimit = req.query.limit;
    const page = rawPage !== undefined ? Number(rawPage) : 1;
    const limit = rawLimit !== undefined ? Number(rawLimit) : 20;
    if (!Number.isSafeInteger(page) || page < 1 || !Number.isSafeInteger(limit) || limit < 1 || limit > 100) {
      return res.status(422).json({
        success: false,
        error: {
          code: 'VALIDATION_ERROR',
          message: 'Page must be at least 1 and limit must be between 1 and 100.',
        },
      });
    }

    const account = getAuthenticatedAccount(req);
    const items = serverTickets.filter((t) =>
      account ? t.owner_user_id === account.id : t.owner_user_id === null,
    );
    const offset = (page - 1) * limit;
    const paged = items.slice(offset, offset + limit);

    return res.json({
      success: true,
      data: {
        tickets: paged.map((t) => ({
          id: t.id,
          ticket_number: t.ticket_number,
          subject: t.subject,
          message: t.message,
          category: t.category,
          status: t.status,
          created_at: t.created_at,
        })),
      },
      pagination: { page, limit, total: items.length },
    });
  });

  router.post('/support/tickets', verifyCsrfForSession, (req: Request, res: Response) => {
    const account = getAuthenticatedAccount(req);
    const body = req.body && typeof req.body === 'object' ? req.body : {};
    const subject = sanitizeText(body.subject, 160);
    const message = sanitizeText(body.message, 2000);
    const rawCategory = body.category === undefined ? 'other' : body.category;
    if (typeof rawCategory !== 'string') {
      return res.status(422).json({
        success: false,
        error: { code: 'VALIDATION_ERROR', message: 'Category must be a string.' },
      });
    }
    const category = rawCategory.trim().toLowerCase() || 'other';

    if (subject.length < 3) {
      return res.status(422).json({
        success: false,
        error: { code: 'VALIDATION_ERROR', message: 'Subject must be at least 3 characters.' },
      });
    }
    if (message.length < 10) {
      return res.status(422).json({
        success: false,
        error: { code: 'VALIDATION_ERROR', message: 'Message must be at least 10 characters.' },
      });
    }
    if (!SUPPORT_CATEGORIES.has(category)) {
      return res.status(422).json({
        success: false,
        error: { code: 'VALIDATION_ERROR', message: 'Choose a valid support topic.' },
      });
    }

    const ownerId = account?.id ?? null;
    const cutoff = Date.now() - SUPPORT_DUPLICATE_WINDOW_MS;
    const duplicate = serverTickets.find(
      (t) =>
        t.owner_user_id === ownerId &&
        t.status === 'open' &&
        t.subject === subject &&
        t.category === category &&
        t.message === message &&
        Date.parse(t.created_at) >= cutoff,
    );
    if (duplicate) {
      return res.status(200).json({
        success: true,
        message: 'Support ticket already received.',
        data: {
          id: duplicate.id,
          ticket_number: duplicate.ticket_number,
          subject: duplicate.subject,
          message: duplicate.message,
          category: duplicate.category,
          status: duplicate.status,
          created_at: duplicate.created_at,
        },
      });
    }

    const id = nextTicketId++;
    const ticket: ServerSupportTicket = {
      id,
      ticket_number: `NH-SUP-${String(id).padStart(4, '0')}`,
      owner_user_id: ownerId,
      subject,
      message,
      category,
      status: 'open',
      created_at: new Date().toISOString(),
    };
    serverTickets.unshift(ticket);

    pushNotification(
      ownerId,
      'system',
      `Support ticket ${ticket.ticket_number} created: ${ticket.subject}`,
      'support',
    );

    return res.status(201).json({
      success: true,
      data: {
        id: ticket.id,
        ticket_number: ticket.ticket_number,
        subject: ticket.subject,
        message: ticket.message,
        category: ticket.category,
        status: ticket.status,
        created_at: ticket.created_at,
      },
    });
  });

  router.use(
    '/ai',
    createOfflineAiRouter({
      getProducts: () => apiProducts,
      getCategories: () => apiCategories,
      getOrders: () => serverOrders,
      getAuthenticatedUser: (req) => {
        const account = getAuthenticatedAccount(req);
        if (!account) return null;
        return {
          id: account.id,
          email: account.email,
          role: account.role,
          store_name: account.store_name,
        };
      },
      isOnlineProviderConfigured: () => Boolean(process.env.GEMINI_API_KEY?.trim()),
    }),
  );

  return router;
}
