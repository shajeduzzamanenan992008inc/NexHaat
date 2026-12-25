import assert from 'node:assert/strict';
import http from 'node:http';
import { describe, it } from 'node:test';
import express from 'express';
import { createOfflineAiRouter, type OfflineAiOrder, type OfflineAiProduct } from '../serverOfflineAI.ts';
import { autoRoutePrompt } from '../src/lib/unifiedAiEngine.ts';

function startTestApp(opts?: {
  user?: { id: number; email: string; role: 'customer' | 'seller' | 'admin' } | null;
  orders?: OfflineAiOrder[];
  onlineConfigured?: boolean;
  flaskBackendUrl?: string;
  flaskServiceToken?: string;
}) {
  const app = express();
  app.use(express.json());
  const products: OfflineAiProduct[] = [
    {
      id: 101,
      name: 'Aromatic Chinigura Polao Rice (2kg)',
      description: 'Premium Dinajpur rice',
      slug: 'chinigura-rice',
      brand_name: 'Dinajpur Heritage',
      seller_name: 'Dhaka Fresh & Agro Haat',
      price: '320.00',
      discount_price: '280.00',
      display_price: '280.00',
      stock: 65,
      sku: 'NH-RICE-1',
      image: null,
      display_image: null,
      is_available: true,
      is_featured: true,
      moderation_status: 'approved',
      category_id: 3,
      seller_id: 1,
      rating: 4.8,
      review_count: 36,
    },
    {
      id: 102,
      name: 'Fresh Deshi Red Onions (5kg)',
      description: 'Faridpur onions',
      slug: 'red-onions',
      brand_name: 'Deshi Farm',
      seller_name: 'Dhaka Fresh & Agro Haat',
      price: '450.00',
      discount_price: '390.00',
      display_price: '390.00',
      stock: 20,
      sku: 'NH-ONION-1',
      image: null,
      display_image: null,
      is_available: true,
      is_featured: false,
      moderation_status: 'approved',
      category_id: 1,
      seller_id: 1,
      rating: 4.7,
      review_count: 15,
    },
    {
      id: 103,
      name: 'NexPulse Wireless Earbuds',
      description: 'True wireless audio',
      slug: 'nexpulse-earbuds',
      brand_name: 'NexPulse',
      seller_name: 'NexTech Bangladesh',
      price: '2200.00',
      discount_price: '1890.00',
      display_price: '1890.00',
      stock: 14,
      sku: 'NH-AUD-1',
      image: null,
      display_image: null,
      is_available: true,
      is_featured: true,
      moderation_status: 'approved',
      category_id: 7,
      seller_id: 6,
      rating: 4.9,
      review_count: 80,
      variants: [
        { id: 1, option_name: 'Black', option_value: 'Black', price: '1890.00', stock: 14, sku: 'V1', image: null },
        { id: 2, option_name: 'White Pro', option_value: 'White Pro', price: '2290.00', stock: 0, sku: 'V2', image: null },
      ],
    },
  ];
  const categories = [
    { id: 1, name: 'Fruits & Vegetables', slug: 'fruits-vegetables' },
    { id: 3, name: 'Rice, Grains & Pasta', slug: 'rice-grains-pasta' },
    { id: 7, name: 'Electronics', slug: 'electronics' },
  ];
  app.use(
    '/api/v1/ai',
    createOfflineAiRouter({
      getProducts: () => products,
      getCategories: () => categories,
      getOrders: () => opts?.orders ?? [],
      getAuthenticatedUser: () => opts?.user ?? null,
      isOnlineProviderConfigured: () => Boolean(opts?.onlineConfigured),
      flaskBackendUrl: opts?.flaskBackendUrl,
      flaskServiceToken: opts?.flaskServiceToken,
    }),
  );
  return new Promise<{ baseUrl: string; close: () => Promise<void> }>((resolve) => {
    const server = app.listen(0, '127.0.0.1', () => {
      const addr = server.address();
      const port = typeof addr === 'object' && addr ? addr.port : 0;
      resolve({
        baseUrl: `http://127.0.0.1:${port}`,
        close: () => new Promise<void>((res) => server.close(() => res())),
      });
    });
  });
}

describe('Express Offline AI API (/api/v1/ai)', () => {
  it('exposes honest diagnostics and capability registry', async () => {
    const srv = await startTestApp();
    try {
      const res = await fetch(`${srv.baseUrl}/api/v1/ai/offline/diagnostics`);
      assert.equal(res.status, 200);
      const body = await res.json();
      assert.equal(body.success, true);
      assert.equal(body.data.runtime, 'express_local_marketplace');
      assert.equal(body.data.orchestrator_initialized, true);
      assert.equal(body.data.intent_engine_operational, true);
      assert.equal(body.data.database.available, true);
      assert.equal(body.data.local_llm.available, false);
    } finally {
      await srv.close();
    }
  });

  it('answers all core marketplace queries offline without escalating', async () => {
    const srv = await startTestApp({
      onlineConfigured: true,
      user: { id: 10, email: 'alice@example.com', role: 'customer' },
      orders: [
        {
          id: 1,
          order_number: 'NH-1001',
          owner_user_id: 10,
          status: 'shipped',
          delivery_status: 'in_transit',
          total: '280.00',
          created_at: new Date().toISOString(),
          items: [{ name: 'Chinigura Rice', quantity: 1, price: '280.00' }],
          timeline: [{ description: 'Dispatched from Karwan Bazar hub', created_at: new Date().toISOString() }],
        },
        {
          id: 2,
          order_number: 'NH-2002',
          owner_user_id: 20,
          status: 'delivered',
          delivery_status: 'delivered',
          total: '1890.00',
          created_at: new Date().toISOString(),
          items: [],
          timeline: [],
        },
      ],
    });
    try {
      const ask = async (message: string, allowOnlineFallback = true) => {
        const res = await fetch(`${srv.baseUrl}/api/v1/ai/chat`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ message, allow_online_fallback: allowOnlineFallback }),
        });
        assert.equal(res.status, 200);
        return (await res.json()).data;
      };

      const budget = await ask('Show products under ৳500.');
      assert.equal(budget.handled_offline, true);
      assert.equal(budget.should_escalate, false);
      assert.ok(budget.products.every((p: { price: string }) => Number(p.price) <= 500));

      const shop = await ask('Which shop sells rice?');
      assert.equal(shop.intent, 'shop_query');
      assert.equal(shop.shops[0].store_name, 'Dhaka Fresh & Agro Haat');

      const cheapest = await ask('Find the cheapest available product.');
      assert.ok(cheapest.answer.includes('Aromatic Chinigura Polao Rice'));

      const outOfStock = await ask('Which products are out of stock?');
      assert.ok(outOfStock.answer.includes('White Pro'));

      const orders = await ask('Where is my order?');
      assert.equal(orders.intent, 'order_lookup');
      assert.equal(orders.orders.length, 1);
      assert.equal(orders.orders[0].order_number, 'NH-1001');

      // Cross-user isolation
      const otherOrder = await ask('Track order NH-2002');
      assert.equal(otherOrder.orders.length, 0);

      // Customer denied private inventory report
      const priv = await ask('Show low stock inventory report');
      assert.equal(priv.permission_denied, true);

      // Online opt-out
      const genOff = await ask('Write a poetic story about Sundarbans monsoon', false);
      assert.equal(genOff.should_escalate, false);
      assert.equal(genOff.escalation_reason, 'online_fallback_disabled_by_user');
    } finally {
      await srv.close();
    }
  });

  it('streams SSE events for UnifiedAiChat compatibility', async () => {
    const srv = await startTestApp();
    try {
      const res = await fetch(`${srv.baseUrl}/api/v1/ai/chat/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: 'Which shop sells rice?' }),
      });
      assert.equal(res.status, 200);
      assert.ok((res.headers.get('content-type') || '').includes('text/event-stream'));
      const text = await res.text();
      assert.ok(text.includes('event: meta'));
      assert.ok(text.includes('event: shops'));
      assert.ok(text.includes('Dhaka Fresh & Agro Haat'));
      assert.ok(text.includes('event: done'));
    } finally {
      await srv.close();
    }
  });

  it('labels local Express authority honestly and handles Bangla/Banglish queries offline', async () => {
    const srv = await startTestApp({
      onlineConfigured: true,
      user: { id: 10, email: 'alice@example.com', role: 'customer' },
      orders: [
        {
          id: 1,
          order_number: 'NH-1001',
          owner_user_id: 10,
          status: 'shipped',
          delivery_status: 'in_transit',
          total: '280.00',
          created_at: new Date().toISOString(),
          items: [],
          timeline: [],
        },
      ],
    });
    try {
      const diag = await (await fetch(`${srv.baseUrl}/api/v1/ai/offline/diagnostics`)).json();
      assert.equal(diag.data.data_source_authority, 'express_local_in_memory');
      assert.equal(diag.data.authoritative_for_production, false);
      assert.equal(diag.data.verification_breakdown.end_to_end_flask_postgres_verified, false);
      assert.equal(diag.data.verification_breakdown.local_llm_inference_verified, false);

      const ask = async (message: string) => {
        const res = await fetch(`${srv.baseUrl}/api/v1/ai/chat`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ message }),
        });
        assert.equal(res.status, 200);
        return (await res.json()).data;
      };

      const bnBudget = await ask('৩৫০ টাকার মধ্যে চাল দেখাও।');
      assert.equal(bnBudget.handled_offline, true);
      assert.equal(bnBudget.data_source_authority, 'express_local_in_memory');
      assert.equal(bnBudget.should_escalate, false);
      assert.ok(bnBudget.products.some((p: { name: string }) => p.name.includes('Rice')));
      assert.ok(bnBudget.products.every((p: { price: string }) => Number(p.price) <= 350));

      const bnShop = await ask('কোন দোকানে চাল পাওয়া যায়?');
      assert.equal(bnShop.intent, 'shop_query');
      assert.equal(bnShop.shops[0].store_name, 'Dhaka Fresh & Agro Haat');

      const bnOrder = await ask('আমার অর্ডারের অবস্থা কী?');
      assert.equal(bnOrder.intent, 'order_lookup');
      assert.equal(bnOrder.orders[0].order_number, 'NH-1001');

      const banglishBudget = await ask('350 takar moddhe chal dekhao');
      assert.equal(banglishBudget.intent, 'product_search');
      assert.ok(banglishBudget.products.some((p: { name: string }) => p.name.includes('Rice')));

      const banglishCheap = await ask('sobcheye kom damer ponno dekhao');
      assert.equal(banglishCheap.intent, 'product_search');
      assert.ok(banglishCheap.answer.includes('Aromatic Chinigura Polao Rice'));

      const banglishOrder = await ask('order er obostha ki');
      assert.equal(banglishOrder.intent, 'order_lookup');
      assert.equal(banglishOrder.orders[0].order_number, 'NH-1001');

      // Maps/Search grounding must NOT hijack Bangla/Banglish marketplace queries
      for (const q of ['আমার অর্ডার কোথায়?', 'কোন দোকানে চাল পাওয়া যায়?', 'amar order kothay', '350 takar moddhe chal dekhao']) {
        const route = autoRoutePrompt(q);
        assert.equal(route.useMapsGrounding, false, `Maps hijacked: ${q}`);
        assert.equal(route.useSearchGrounding, false, `Search hijacked: ${q}`);
      }
    } finally {
      await srv.close();
    }
  });

  it('proxies to configured Flask backend and returns 502 without silent Express fallback on failure', async () => {
    let seenToken = '';
    const mockFlask = http.createServer((req, res) => {
      seenToken = String(req.headers['x-nexhaat-service-token'] || '');
      if (req.url === '/api/v1/ai/offline/diagnostics') {
        res.writeHead(200, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ success: true, data: { runtime: 'flask_backend', data_source_authority: 'flask_authoritative' } }));
        return;
      }
      res.writeHead(500, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ success: false, message: 'boom' }));
    });
    await new Promise<void>((resolve) => mockFlask.listen(0, '127.0.0.1', resolve));
    const addr = mockFlask.address();
    const flaskPort = typeof addr === 'object' && addr ? addr.port : 0;

    const srv = await startTestApp({
      flaskBackendUrl: `http://127.0.0.1:${flaskPort}`,
      flaskServiceToken: 'test-service-token',
    });
    try {
      const okRes = await fetch(`${srv.baseUrl}/api/v1/ai/offline/diagnostics`);
      assert.equal(okRes.status, 200);
      assert.equal(okRes.headers.get('x-nexhaat-authority'), 'flask_authoritative_proxy');
      assert.equal(seenToken, 'test-service-token');
      const okBody = await okRes.json();
      assert.equal(okBody.data.data_source_authority, 'flask_authoritative');

      // When Flask returns 500, Express must return 502 and NEVER substitute mock local products!
      const failRes = await fetch(`${srv.baseUrl}/api/v1/ai/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: 'Show available rice' }),
      });
      assert.equal(failRes.status, 502);
      const failBody = await failRes.json();
      assert.equal(failBody.success, false);
      assert.equal(failBody.data_source_authority, 'flask_proxy_failed');
      assert.equal(failBody.data, undefined);
      assert.ok(String(failBody.error_id).startsWith('err_proxy_'));
    } finally {
      await srv.close();
      await new Promise<void>((resolve) => mockFlask.close(() => resolve()));
    }
  });

  it('handles multi-turn scenario A-F, BN/Banglish knowledge, memory recall, and repetitive fallback prevention', async () => {
    const srv = await startTestApp({
      user: { id: 10, email: 'alice@example.com', role: 'customer' },
    });
    try {
      const ask = async (message: string, sessionId = 'scenario_af', extra?: Record<string, unknown>) => {
        const res = await fetch(`${srv.baseUrl}/api/v1/ai/chat`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ message, session_id: sessionId, ...(extra ?? {}) }),
        });
        assert.equal(res.status, 200);
        return (await res.json()).data;
      };

      const a = await ask('What is Bangladesh?');
      assert.equal(a.handled_offline, true);
      assert.equal(a.reasoning_layer, 'local_reference_rag');
      assert.ok(a.answer.includes('Dhaka'));

      const b = await ask('What is artificial intelligence?');
      assert.equal(b.reasoning_layer, 'local_reference_rag');
      assert.notEqual(a.answer, b.answer);

      const c = await ask('Why is the sky blue?');
      assert.equal(c.reasoning_layer, 'local_reference_rag');
      assert.ok(c.answer.toLowerCase().includes('scatter'));
      assert.equal(new Set([a.answer, b.answer, c.answer]).size, 3);

      const d = await ask('Find rice under 350 taka.');
      assert.equal(d.intent, 'product_search');
      assert.ok(d.products.length > 0);
      assert.ok(d.products.every((p: { price: string }) => Number(p.price) <= 350));

      const e = await ask('Which shop sells it?');
      assert.equal(e.intent, 'shop_query');
      assert.equal(e.context_used, true);
      assert.equal(e.shops[0].store_name, 'Dhaka Fresh & Agro Haat');

      const f = await ask('Show cheaper alternatives.');
      assert.equal(f.context_used, true);
      assert.ok(f.products.length > 0);

      // Memory recall & explain more
      const recall = await ask('What did I ask earlier?');
      assert.equal(recall.context_used, true);
      assert.ok(recall.answer.toLowerCase().includes('bangladesh'));

      // Bangla knowledge reply uses Bengali script
      const bnGk = await ask('বাংলাদেশ কী?', 'bn_ctx');
      assert.equal(bnGk.handled_offline, true);
      assert.ok(/[\u0980-\u09ff]/.test(bnGk.answer));

      // Repetitive unknown prompts produce distinct honest limitation responses
      const u1 = await ask('Explain quantum chromodynamics gluon lattice', 'rep_test');
      const u2 = await ask('Explain medieval feudal manor taxation law', 'rep_test');
      const u3 = await ask('Explain cretaceous sauropod femur histology', 'rep_test');
      assert.equal(new Set([u1.answer, u2.answer, u3.answer]).size, 3);

      // Clear context endpoint removes stored session state
      const del = await fetch(`${srv.baseUrl}/api/v1/ai/context?session_id=scenario_af`, { method: 'DELETE' });
      assert.equal(del.status, 200);
      const afterClear = await ask('Which shop sells it?', 'scenario_af');
      assert.equal(afterClear.context_used, false);
    } finally {
      await srv.close();
    }
  });
});

