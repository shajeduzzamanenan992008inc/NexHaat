import assert from 'node:assert/strict';
import { after, before, test } from 'node:test';
import express from 'express';
import type { AddressInfo } from 'node:net';
import { createMarketplaceRouter } from '../serverMarketplace.ts';

const app = express();
app.use(express.json());
app.use('/api/v1', createMarketplaceRouter());

let server: ReturnType<typeof app.listen>;
let baseUrl: string;

before(async () => {
  await new Promise<void>((resolve) => {
    server = app.listen(0, '127.0.0.1', () => {
      const address = server.address() as AddressInfo;
      baseUrl = `http://127.0.0.1:${address.port}/api/v1`;
      resolve();
    });
  });
});

after(async () => {
  await new Promise<void>((resolve, reject) => {
    server.close((error) => (error ? reject(error) : resolve()));
  });
});

function extractCookie(res: Response): string {
  const raw = res.headers.get('set-cookie');
  assert.ok(raw, 'Expected Set-Cookie header');
  return raw.split(';')[0];
}

async function fetchCsrf(cookie: string): Promise<string> {
  const res = await fetch(`${baseUrl}/auth/csrf`, { headers: { Cookie: cookie } });
  assert.equal(res.status, 200);
  const body = await res.json();
  return body.data.csrf_token as string;
}

async function registerAndLogin(email: string, fullName: string, requestedRole?: string) {
  const regRes = await fetch(`${baseUrl}/auth/register`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      email,
      full_name: fullName,
      phone: '+8801711000111',
      password: 'StrongPassword#2026',
      role: requestedRole ?? 'customer',
    }),
  });
  assert.equal(regRes.status, 201);
  const regBody = await regRes.json();
  assert.equal(regBody.success, true);

  const loginRes = await fetch(`${baseUrl}/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password: 'StrongPassword#2026' }),
  });
  assert.equal(loginRes.status, 200);
  const loginBody = await loginRes.json();
  assert.equal(loginBody.success, true);
  assert.equal(loginBody.data.passwordHash, undefined);
  assert.equal(loginBody.data.passwordSalt, undefined);
  const cookie = extractCookie(loginRes);
  const csrf = await fetchCsrf(cookie);
  return { user: loginBody.data, cookie, csrf };
}

test('Auth: blocks privilege escalation, rejects weak/duplicate accounts, verifies CSRF and logout', async () => {
  // Unauthenticated /auth/me returns 401
  const meAnon = await fetch(`${baseUrl}/auth/me`);
  assert.equal(meAnon.status, 401);

  // Rejects short password
  const weakRes = await fetch(`${baseUrl}/auth/register`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      email: 'weak@example.com',
      full_name: 'Weak User',
      phone: '+8801711000222',
      password: '123',
      role: 'customer',
    }),
  });
  assert.equal(weakRes.status, 422);

  // Attempting to register as admin downgrades safely to customer
  const alice = await registerAndLogin('alice@example.com', 'Alice Shopper', 'admin');
  assert.equal(alice.user.role, 'customer');

  // Duplicate email rejected
  const dupRes = await fetch(`${baseUrl}/auth/register`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      email: 'alice@example.com',
      full_name: 'Alice Clone',
      phone: '+8801711000111',
      password: 'StrongPassword#2026',
    }),
  });
  assert.equal(dupRes.status, 409);

  // Wrong password rejected
  const badLogin = await fetch(`${baseUrl}/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email: 'alice@example.com', password: 'WrongPassword!' }),
  });
  assert.equal(badLogin.status, 401);

  // /auth/me succeeds with session cookie even when a hostile cookie key is present
  const meAuth = await fetch(`${baseUrl}/auth/me`, { headers: { Cookie: alice.cookie } });
  assert.equal(meAuth.status, 200);
  const meBody = await meAuth.json();
  assert.equal(meBody.data.email, 'alice@example.com');

  const meWithProtoCookie = await fetch(`${baseUrl}/auth/me`, {
    headers: { Cookie: `__proto__=polluted; constructor=1; prototype=2; ${alice.cookie}` },
  });
  assert.equal(meWithProtoCookie.status, 200);

  // State-changing request with cookie but missing CSRF header is rejected
  const noCsrf = await fetch(`${baseUrl}/wishlist/items`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Cookie: alice.cookie },
    body: JSON.stringify({ product_id: 101 }),
  });
  assert.equal(noCsrf.status, 403);
  const noCsrfBody = await noCsrf.json();
  assert.equal(noCsrfBody.error.code, 'CSRF_ERROR');

  // Logout invalidates session
  const logoutRes = await fetch(`${baseUrl}/auth/logout`, {
    method: 'POST',
    headers: { Cookie: alice.cookie, 'X-CSRFToken': alice.csrf },
  });
  assert.equal(logoutRes.status, 200);

  const meAfterLogout = await fetch(`${baseUrl}/auth/me`, { headers: { Cookie: alice.cookie } });
  assert.equal(meAfterLogout.status, 401);
});

test('Reviews: GET returns seeded reviews, POST requires auth and persists, helpful vote toggles', async () => {
  const initialRes = await fetch(`${baseUrl}/products/101/reviews`);
  assert.equal(initialRes.status, 200);
  const initialBody = await initialRes.json();
  assert.equal(initialBody.success, true);
  assert.equal(initialBody.data.product_id, 101);
  assert.ok(initialBody.data.reviews.length >= 1);

  // Unauthenticated POST blocked
  const anonPost = await fetch(`${baseUrl}/products/101/reviews`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ rating: 5, comment: 'Trying without session' }),
  });
  assert.equal(anonPost.status, 401);

  const reviewer = await registerAndLogin('reviewer@example.com', 'Rina Akter');

  // Out-of-range rating blocked
  const badRating = await fetch(`${baseUrl}/products/101/reviews`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Cookie: reviewer.cookie,
      'X-CSRFToken': reviewer.csrf,
    },
    body: JSON.stringify({ rating: 6, comment: 'Invalid rating' }),
  });
  assert.equal(badRating.status, 422);

  // Valid review persisted
  const postRes = await fetch(`${baseUrl}/products/101/reviews`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Cookie: reviewer.cookie,
      'X-CSRFToken': reviewer.csrf,
    },
    body: JSON.stringify({ rating: 4, comment: 'Fresh mangoes delivered quickly!' }),
  });
  assert.equal(postRes.status, 201);
  const created = await postRes.json();
  assert.equal(created.data.author_name, 'Rina Akter');
  assert.equal(created.data.rating, 4);

  const reviewId = created.data.id;
  // Toggle helpful ON
  const helpfulOn = await fetch(`${baseUrl}/products/101/reviews/${reviewId}/helpful`, {
    method: 'POST',
    headers: { Cookie: reviewer.cookie, 'X-CSRFToken': reviewer.csrf },
  });
  assert.equal(helpfulOn.status, 200);
  const onBody = await helpfulOn.json();
  assert.equal(onBody.data.helpful, true);
  assert.equal(onBody.data.count, 1);

  // Toggle helpful OFF
  const helpfulOff = await fetch(`${baseUrl}/products/101/reviews/${reviewId}/helpful`, {
    method: 'POST',
    headers: { Cookie: reviewer.cookie, 'X-CSRFToken': reviewer.csrf },
  });
  assert.equal(helpfulOff.status, 200);
  const offBody = await helpfulOff.json();
  assert.equal(offBody.data.helpful, false);
  assert.equal(offBody.data.count, 0);
});

test('Wishlist: persists add, list, and delete per user scope', async () => {
  const user = await registerAndLogin('wish@example.com', 'Wish Buyer');

  const addRes = await fetch(`${baseUrl}/wishlist/items`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Cookie: user.cookie,
      'X-CSRFToken': user.csrf,
    },
    body: JSON.stringify({ product_id: 101 }),
  });
  assert.equal(addRes.status, 201);

  const getRes = await fetch(`${baseUrl}/wishlist`, { headers: { Cookie: user.cookie } });
  const getBody = await getRes.json();
  assert.equal(getBody.data.count, 1);
  assert.equal(getBody.data.products[0].id, 101);

  const delRes = await fetch(`${baseUrl}/wishlist/items/101`, {
    method: 'DELETE',
    headers: { Cookie: user.cookie, 'X-CSRFToken': user.csrf },
  });
  assert.equal(delRes.status, 200);

  const afterRes = await fetch(`${baseUrl}/wishlist`, { headers: { Cookie: user.cookie } });
  const afterBody = await afterRes.json();
  assert.equal(afterBody.data.count, 0);
});

test('Orders: promo discount, stock decrement/restore on cancel, owner isolation, notifications', async () => {
  const owner = await registerAndLogin('owner@example.com', 'Order Owner');
  const other = await registerAndLogin('other@example.com', 'Other User');

  // Record stock of product 102 (Padma Ilish, no variants or fetch first)
  const prodRes = await fetch(`${baseUrl}/products/102`);
  const prodData = (await prodRes.json()).data;
  const initialVariant = prodData.variants?.[0];
  const initialStock = initialVariant ? initialVariant.stock : prodData.stock;

  // Add item to cart
  const cartAdd = await fetch(`${baseUrl}/cart/items`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Cookie: owner.cookie,
      'X-CSRFToken': owner.csrf,
    },
    body: JSON.stringify({
      product_id: 102,
      variant_id: initialVariant ? initialVariant.id : null,
      quantity: 2,
    }),
  });
  assert.equal(cartAdd.status, 201);

  // Checkout with NEXHAAT10 promo code
  const checkoutRes = await fetch(`${baseUrl}/checkout`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Cookie: owner.cookie,
      'X-CSRFToken': owner.csrf,
    },
    body: JSON.stringify({
      customer_name: 'Order Owner',
      phone: '+8801711223344',
      address: 'Dhanmondi, Dhaka',
      payment_method: 'cod',
      promotion_code: 'NEXHAAT10',
    }),
  });
  assert.equal(checkoutRes.status, 200);
  const checkoutBody = await checkoutRes.json();
  const createdOrder = checkoutBody.data.orders[0];
  assert.equal(createdOrder.status, 'pending');
  assert.ok(Number(createdOrder.discount_amount) > 0, 'Expected promo discount applied server-side');

  // Other user cannot see or cancel owner's order
  const otherOrdersRes = await fetch(`${baseUrl}/orders`, { headers: { Cookie: other.cookie } });
  const otherOrders = (await otherOrdersRes.json()).data;
  assert.equal(otherOrders.length, 0);

  const otherCancel = await fetch(`${baseUrl}/orders/${createdOrder.order_number}/cancel`, {
    method: 'POST',
    headers: { Cookie: other.cookie, 'X-CSRFToken': other.csrf },
  });
  assert.equal(otherCancel.status, 404);

  const otherPayment = await fetch(`${baseUrl}/payments/${createdOrder.order_number}`, {
    headers: { Cookie: other.cookie },
  });
  assert.equal(otherPayment.status, 404);

  // Owner payment status endpoint succeeds
  const paymentRes = await fetch(`${baseUrl}/payments/${createdOrder.order_number}`, {
    headers: { Cookie: owner.cookie },
  });
  assert.equal(paymentRes.status, 200);

  // Cannot request return on pending order
  const badReturn = await fetch(`${baseUrl}/orders/${createdOrder.order_number}/return`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Cookie: owner.cookie,
      'X-CSRFToken': owner.csrf,
    },
    body: JSON.stringify({ reason: 'Testing invalid return state' }),
  });
  assert.equal(badReturn.status, 409);

  // Owner cancels order and stock is restored
  const cancelRes = await fetch(`${baseUrl}/orders/${createdOrder.order_number}/cancel`, {
    method: 'POST',
    headers: { Cookie: owner.cookie, 'X-CSRFToken': owner.csrf },
  });
  assert.equal(cancelRes.status, 200);
  const cancelledOrder = (await cancelRes.json()).data;
  assert.equal(cancelledOrder.status, 'cancelled');

  const prodAfter = (await (await fetch(`${baseUrl}/products/102`)).json()).data;
  const stockAfter = initialVariant
    ? prodAfter.variants.find((v: any) => v.id === initialVariant.id).stock
    : prodAfter.stock;
  assert.equal(stockAfter, initialStock);

  // Double cancel rejected
  const secondCancel = await fetch(`${baseUrl}/orders/${createdOrder.order_number}/cancel`, {
    method: 'POST',
    headers: { Cookie: owner.cookie, 'X-CSRFToken': owner.csrf },
  });
  assert.equal(secondCancel.status, 409);

  // Notifications recorded and read-all returns actual count
  const notifRes = await fetch(`${baseUrl}/notifications`, { headers: { Cookie: owner.cookie } });
  const notifBody = await notifRes.json();
  assert.ok(notifBody.data.notifications.length >= 2);
  const firstNotifId = notifBody.data.notifications[0].id;

  const markOneRes = await fetch(`${baseUrl}/notifications/${firstNotifId}/read`, {
    method: 'POST',
    headers: { Cookie: owner.cookie, 'X-CSRFToken': owner.csrf },
  });
  assert.equal(markOneRes.status, 200);

  const markAllRes = await fetch(`${baseUrl}/notifications/read-all`, {
    method: 'POST',
    headers: { Cookie: owner.cookie, 'X-CSRFToken': owner.csrf },
  });
  const markAllBody = await markAllRes.json();
  assert.ok(markAllBody.data.count >= 1);
});

test('Support tickets: validates input and persists user-scoped tickets', async () => {
  const user = await registerAndLogin('support@example.com', 'Support User');

  const invalidRes = await fetch(`${baseUrl}/support/tickets`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Cookie: user.cookie,
      'X-CSRFToken': user.csrf,
    },
    body: JSON.stringify({ subject: 'Hi', message: 'Too short' }),
  });
  assert.equal(invalidRes.status, 422);

  const createRes = await fetch(`${baseUrl}/support/tickets`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Cookie: user.cookie,
      'X-CSRFToken': user.csrf,
    },
    body: JSON.stringify({
      subject: 'Delivery timing inquiry',
      message: 'When will my Dhanmondi afternoon delivery slot arrive?',
    }),
  });
  assert.equal(createRes.status, 201);
  const created = (await createRes.json()).data;
  assert.match(created.ticket_number, /^NH-SUP-/);

  const listRes = await fetch(`${baseUrl}/support/tickets?page=1&limit=10`, {
    headers: { Cookie: user.cookie },
  });
  assert.equal(listRes.status, 200);
  const listBody = await listRes.json();
  const list = listBody.data.tickets;
  assert.equal(list.length, 1);
  assert.equal(list[0].ticket_number, created.ticket_number);
  assert.equal(list[0].category, 'other');
  assert.deepEqual(listBody.pagination, { page: 1, limit: 10, total: 1 });

  // Duplicate submission within 60s returns existing ticket idempotently
  const dupRes = await fetch(`${baseUrl}/support/tickets`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Cookie: user.cookie,
      'X-CSRFToken': user.csrf,
    },
    body: JSON.stringify({
      subject: 'Delivery timing inquiry',
      message: 'When will my Dhanmondi afternoon delivery slot arrive?',
    }),
  });
  assert.equal(dupRes.status, 200);
  const dupCreated = (await dupRes.json()).data;
  assert.equal(dupCreated.ticket_number, created.ticket_number);

  // Invalid category and invalid pagination rejected
  const badCat = await fetch(`${baseUrl}/support/tickets`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Cookie: user.cookie,
      'X-CSRFToken': user.csrf,
    },
    body: JSON.stringify({
      subject: 'Topic check',
      message: 'Testing invalid category handling in Express parity.',
      category: 'unknown_topic',
    }),
  });
  assert.equal(badCat.status, 422);

  const badPage = await fetch(`${baseUrl}/support/tickets?page=0&limit=200`, {
    headers: { Cookie: user.cookie },
  });
  assert.equal(badPage.status, 422);

  // Second user cannot see first user's ticket
  const otherUser = await registerAndLogin('support-other@example.com', 'Other Support');
  const otherListRes = await fetch(`${baseUrl}/support/tickets`, {
    headers: { Cookie: otherUser.cookie },
  });
  assert.equal(otherListRes.status, 200);
  const otherBody = await otherListRes.json();
  assert.equal(otherBody.data.tickets.length, 0);
  assert.deepEqual(otherBody.pagination, { page: 1, limit: 20, total: 0 });
});

test('Auth: repeated login attempts are rate-limited with a safe 429 response', async () => {
  const isolatedApp = express();
  isolatedApp.use(express.json());
  isolatedApp.use('/api/v1', createMarketplaceRouter());
  const isolatedServer = isolatedApp.listen(0, '127.0.0.1');
  await new Promise<void>((resolve) => isolatedServer.once('listening', () => resolve()));
  const address = isolatedServer.address() as AddressInfo;
  const loginUrl = `http://127.0.0.1:${address.port}/api/v1/auth/login`;
  try {
    for (let attempt = 0; attempt < 10; attempt += 1) {
      const response = await fetch(loginUrl, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email: `missing-${attempt}@example.com`,
          password: 'WrongPassword!',
        }),
      });
      assert.equal(response.status, 401);
    }
    const limited = await fetch(loginUrl, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email: 'missing-final@example.com', password: 'WrongPassword!' }),
    });
    assert.equal(limited.status, 429);
    assert.ok(Number(limited.headers.get('retry-after')) >= 1);
    assert.deepEqual(await limited.json(), {
      error: 'Request limit reached. Please try again later.',
    });
  } finally {
    await new Promise<void>((resolve, reject) => {
      isolatedServer.close((error) => (error ? reject(error) : resolve()));
    });
  }
});
