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

test('Server Variant Validation: Missing variant for variant-enabled product', async () => {
  // Product 107 has variants. Submitting without variant_id must return 422 VALIDATION_ERROR
  const res = await fetch(`${baseUrl}/cart/items`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ product_id: 107 }),
  });
  assert.equal(res.status, 422);
  const data = await res.json();
  assert.equal(data.success, false);
  assert.equal(data.error.code, 'VALIDATION_ERROR');
  assert.equal(data.error.message, 'Choose an active product variant.');
});

test('Server Variant Validation: Unauthorized / non-existent variant ID', async () => {
  // Product 107 does NOT have variant 9999. Must return 404 NOT_FOUND
  const res = await fetch(`${baseUrl}/cart/items`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ product_id: 107, variant_id: 9999, quantity: 1 }),
  });
  assert.equal(res.status, 404);
  const data = await res.json();
  assert.equal(data.success, false);
  assert.equal(data.error.code, 'NOT_FOUND');
  assert.equal(data.error.message, 'Product variant not found.');
});

test('Server Variant Validation: Out-of-stock variant rejected', async () => {
  // Fetch product 107 variants to find the out-of-stock one (v-107-white-pro has stock 0)
  const variantsRes = await fetch(`${baseUrl}/products/107/variants`);
  assert.equal(variantsRes.status, 200);
  const variantsData = await variantsRes.json();
  const outOfStockVariant = variantsData.data.variants.find((v: any) => v.stock === 0);
  assert.ok(outOfStockVariant, 'Expected an out-of-stock test variant on product 107');

  const res = await fetch(`${baseUrl}/cart/items`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ product_id: 107, variant_id: outOfStockVariant.id, quantity: 1 }),
  });
  assert.equal(res.status, 409);
  const data = await res.json();
  assert.equal(data.success, false);
  assert.equal(data.error.code, 'OUT_OF_STOCK');
  assert.equal(data.error.message, 'Product is out of stock.');
});

test('Server Variant Validation: Quantity exceeding available variant stock rejected', async () => {
  // Find low-stock variant (stock = 3)
  const variantsRes = await fetch(`${baseUrl}/products/107/variants`);
  const variantsData = await variantsRes.json();
  const lowStockVariant = variantsData.data.variants.find((v: any) => v.stock > 0 && v.stock <= 5);
  assert.ok(lowStockVariant, 'Expected a low stock variant on product 107');

  // Request quantity 10 (exceeds stock 3)
  const res = await fetch(`${baseUrl}/cart/items`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ product_id: 107, variant_id: lowStockVariant.id, quantity: 10 }),
  });
  assert.equal(res.status, 409);
  const data = await res.json();
  assert.equal(data.success, false);
  assert.equal(data.error.code, 'OUT_OF_STOCK');
  assert.equal(data.error.message, 'Requested quantity exceeds available stock.');
});

test('Server Variant Validation: Successfully adds valid in-stock variant', async () => {
  // Clear cart first
  await fetch(`${baseUrl}/cart`, { method: 'DELETE' });

  // Find in-stock variant
  const variantsRes = await fetch(`${baseUrl}/products/107/variants`);
  const variantsData = await variantsRes.json();
  const inStockVariant = variantsData.data.variants.find((v: any) => v.stock >= 5);
  assert.ok(inStockVariant);

  const res = await fetch(`${baseUrl}/cart/items`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ product_id: 107, variant_id: inStockVariant.id, quantity: 2 }),
  });
  assert.equal(res.status, 201);
  const data = await res.json();
  assert.equal(data.success, true);
  assert.equal(data.data.items.length, 1);
  assert.equal(data.data.items[0].product_id, 107);
  assert.equal(data.data.items[0].variant_id, inStockVariant.id);
  assert.equal(data.data.items[0].quantity, 2);
});

test('Checkout stock verification: Validates inventory before confirming order', async () => {
  // With the 2 items in cart from previous test, checkout succeeds
  const checkoutRes = await fetch(`${baseUrl}/checkout`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      customer_name: 'Test Customer',
      phone: '01711223344',
      address: 'Dhaka',
      payment_method: 'cod',
    }),
  });
  assert.equal(checkoutRes.status, 200);
  const checkoutData = await checkoutRes.json();
  assert.equal(checkoutData.success, true);
  assert.ok(checkoutData.data.orders.length > 0);
  assert.equal(checkoutData.data.orders[0].items[0].product_id, 107);
});
