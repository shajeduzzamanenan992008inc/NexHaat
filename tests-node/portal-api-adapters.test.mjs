import assert from 'node:assert/strict';
import { after, before, test } from 'node:test';
import { createServer } from 'vite';

let vite;
let api;
let originalFetch;
let originalWindow;

before(async () => {
  originalFetch = globalThis.fetch;
  originalWindow = globalThis.window;
  globalThis.window = { location: { origin: 'http://nexhaat.test' } };
  vite = await createServer({
    configFile: false,
    envPrefix: 'NEXHAAT_TEST_',
    logLevel: 'silent',
    server: { middlewareMode: true },
    appType: 'custom',
  });
  api = await vite.ssrLoadModule('/src/lib/marketplaceApi.ts');
});

after(async () => {
  globalThis.fetch = originalFetch;
  if (originalWindow === undefined) delete globalThis.window;
  else globalThis.window = originalWindow;
  await vite?.close();
});

function jsonResponse(payload, status = 200) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

function mockFetch(handler) {
  const calls = [];
  globalThis.fetch = async (input, init = {}) => {
    const call = { url: String(input), init };
    calls.push(call);
    if (call.url.endsWith('/api/v1/auth/csrf')) {
      return jsonResponse({ success: true, data: { csrf_token: 'portal-test-csrf' } });
    }
    return handler(call, calls.length);
  };
  return calls;
}

function sampleOrder() {
  return {
    id: 42,
    order_number: 'NH-ORD-42',
    status: 'confirmed',
    payment_method: 'cod',
    payment_status: null,
    customer_name: 'Test Customer',
    phone: '01700000000',
    email: 'customer@example.invalid',
    address: 'Dhaka',
    total: '1250.00',
    delivery_fee: '60.00',
    discount_amount: '0.00',
    items_subtotal: '1190.00',
    created_at: '2026-12-23T00:00:00+00:00',
    items: [
      {
        product_id: 7,
        name: 'Sample Item',
        price: '1190.00',
        quantity: 1,
        subtotal: '1190.00',
      },
    ],
  };
}

test('fetchSellerDashboard validates shape and preserves sales string', async () => {
  const calls = mockFetch(() =>
    jsonResponse({
      success: true,
      data: {
        products: 5,
        active_products: 3,
        pending_orders: 2,
        completed_orders: 10,
        sales: '14250.50',
      },
    }),
  );
  const stats = await api.fetchSellerDashboard();
  assert.equal(stats.sales, '14250.50');
  assert.equal(stats.active_products, 3);
  assert.equal(calls[0].url, 'http://nexhaat.test/api/v1/seller/dashboard');
  assert.equal(calls[0].init.credentials, 'include');

  mockFetch(() =>
    jsonResponse({
      success: true,
      data: { products: 'bad', active_products: 0, pending_orders: 0, completed_orders: 0, sales: '0.00' },
    }),
  );
  await assert.rejects(() => api.fetchSellerDashboard(), /invalid seller dashboard/i);
});

test('updateSellerOrderStatus sends PATCH with CSRF header and propagates 403', async () => {
  const calls = mockFetch(() => jsonResponse({ success: true, data: sampleOrder() }));
  const updated = await api.updateSellerOrderStatus(42, { status: 'confirmed' });
  assert.equal(updated.order_number, 'NH-ORD-42');
  const patchCall = calls.find((c) => c.url.endsWith('/api/v1/seller/orders/42'));
  assert.ok(patchCall);
  assert.equal(patchCall.init.method, 'PATCH');
  assert.equal(patchCall.init.headers.get('X-CSRFToken'), 'portal-test-csrf');

  mockFetch(() =>
    jsonResponse({ success: false, error: { code: 'FORBIDDEN', message: 'Forbidden' } }, 403),
  );
  await assert.rejects(
    () => api.updateSellerOrderStatus(42, { status: 'declined' }),
    (err) => err.status === 403,
  );
});

test('fetchAdminDashboard validates metrics and rejects 401 session expiry', async () => {
  mockFetch(() =>
    jsonResponse({
      success: true,
      data: {
        users: 20,
        customers: 15,
        sellers: 4,
        pending_sellers: 1,
        products: 30,
        pending_products: 3,
        orders: 12,
        pending_orders: 2,
        pending_reviews: 1,
      },
    }),
  );
  const stats = await api.fetchAdminDashboard();
  assert.equal(stats.pending_sellers, 1);

  mockFetch(() =>
    jsonResponse({ success: false, error: { code: 'UNAUTHENTICATED', message: 'Sign in required' } }, 401),
  );
  await assert.rejects(
    () => api.fetchAdminDashboard(),
    (err) => err.status === 401,
  );
});

test('moderateAdminProduct and reviewAdminSeller send PATCH to authoritative routes', async () => {
  const calls = mockFetch((call) => {
    if (call.url.endsWith('/api/v1/admin/products/11')) {
      return jsonResponse({ success: true, data: { id: 11, moderation_status: 'approved' } });
    }
    if (call.url.endsWith('/api/v1/admin/sellers/8')) {
      return jsonResponse({ success: true, data: { id: 8, approval_status: 'rejected' } });
    }
    return jsonResponse({ success: false }, 404);
  });

  const prod = await api.moderateAdminProduct(11, 'approved', 'Looks good');
  assert.equal(prod.moderation_status, 'approved');
  const seller = await api.reviewAdminSeller(8, 'rejected', 'Incomplete KYC');
  assert.equal(seller.approval_status, 'rejected');

  assert.equal(calls.find((c) => c.url.endsWith('/api/v1/admin/products/11')).init.method, 'PATCH');
  assert.equal(calls.find((c) => c.url.endsWith('/api/v1/admin/sellers/8')).init.method, 'PATCH');
});

test('admin payment risk approval and refund refresh use POST and reject invalid payloads', async () => {
  const calls = mockFetch((call) => {
    if (call.url.endsWith('/api/v1/admin/payments')) {
      return jsonResponse({ success: true, data: [{ id: 5, checkout_group: 'CG-1', amount: '500.00', currency: 'BDT', status: 'review_required', bank_tran_id: null, validation_id: null, created_at: '2026-12-23T00:00:00+00:00', paid_at: null, attempts: [], refunds: [] }] });
    }
    if (call.url.endsWith('/api/v1/admin/payments/5/approve-risk')) {
      return jsonResponse({ success: true, data: { id: 5, status: 'paid' } });
    }
    if (call.url.endsWith('/api/v1/admin/refunds/9/refresh')) {
      return jsonResponse({ success: true, data: { id: 9, status: 'refunded' } });
    }
    return jsonResponse({ success: false }, 404);
  });

  const payments = await api.fetchAdminPayments();
  assert.equal(payments.length, 1);
  assert.equal((await api.approveAdminPaymentRisk(5)).status, 'paid');
  assert.equal((await api.refreshAdminRefund(9)).status, 'refunded');
  assert.equal(calls.find((c) => c.url.endsWith('/approve-risk')).init.method, 'POST');
  assert.equal(calls.find((c) => c.url.endsWith('/refunds/9/refresh')).init.method, 'POST');

  mockFetch(() => jsonResponse({ success: true, data: { invalid: true } }));
  await assert.rejects(() => api.approveAdminPaymentRisk(5), /did not confirm payment risk/i);
});
