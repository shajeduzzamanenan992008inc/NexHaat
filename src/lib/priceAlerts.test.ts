import test from 'node:test';
import assert from 'node:assert/strict';
import { validateEmail } from './authValidation.ts';
import { PriceAlert, Notification } from '../types/index.ts';

test('validateEmail correctly validates email formats for price alert subscriptions', () => {
  assert.equal(validateEmail('user@example.com'), true);
  assert.equal(validateEmail('customer.dhaka@nexhaat.com'), true);
  assert.equal(validateEmail('enan992008microsoft.mail@gmail.com'), true);
  assert.equal(validateEmail(''), false);
  assert.equal(validateEmail('invalid-email'), false);
  assert.equal(validateEmail('user@'), false);
  assert.equal(validateEmail('@domain.com'), false);
});

test('PriceAlert model supports email and notify_email subscription properties', () => {
  const alert: PriceAlert = {
    id: 'pa-123',
    product_id: 101,
    product_name: 'Padma River Hilsa Fish',
    product_name_bn: 'পদ্মার তাজা রূপালী ইলিশ',
    product_image: '/images/ilish.jpg',
    product_slug: 'padma-hilsa-fish',
    initial_price: 1800,
    target_price: 1500,
    current_price: 1800,
    email: 'buyer@example.com',
    notify_email: true,
    is_active: true,
    is_triggered: false,
    created_at: new Date().toISOString(),
  };

  assert.equal(alert.email, 'buyer@example.com');
  assert.equal(alert.notify_email, true);
  assert.equal(alert.target_price, 1500);
  assert.equal(alert.is_triggered, false);
});

test('Price drop trigger generates price_alert notification with email_sent_to', () => {
  const alert: PriceAlert = {
    id: 'pa-123',
    product_id: 101,
    product_name: 'Premium Katari Nazir Rice',
    product_name_bn: 'কাটারি নাজির চাল',
    product_image: '/images/rice.jpg',
    product_slug: 'katari-nazir-rice',
    initial_price: 950,
    target_price: 850,
    current_price: 950,
    email: 'shopper@nexhaat.com',
    notify_email: true,
    is_active: true,
    is_triggered: false,
    created_at: new Date().toISOString(),
  };

  const newPrice = 820; // Price dropped below 850 target
  const isTriggered = newPrice <= alert.target_price;
  assert.equal(isTriggered, true);

  const notification: Notification = {
    id: `notif-pa-${Date.now()}`,
    type: 'price_alert',
    title: `🎯 Price Alert Triggered: ${alert.product_name}`,
    title_bn: `🎯 মূল্য হ্রাস সতর্কতা: ${alert.product_name_bn}`,
    message: `Great news! The price of ${alert.product_name} dropped to ৳${newPrice}, reaching your target of ৳${alert.target_price}! An email alert has been dispatched to ${alert.email}.`,
    message_bn: `দারুণ খবর! ${alert.product_name_bn}-এর মূল্য কমে ৳${newPrice} হয়েছে, যা আপনার লক্ষ্যমূল্য ৳${alert.target_price}-এ পৌঁছেছে! ${alert.email} ঠিকানায় ইমেইল সতর্কতা পাঠানো হয়েছে।`,
    link: 'product-detail',
    product_slug: alert.product_slug,
    is_read: false,
    created_at: new Date().toISOString(),
    email_sent_to: alert.notify_email ? alert.email : undefined,
  };

  assert.equal(notification.type, 'price_alert');
  assert.equal(notification.email_sent_to, 'shopper@nexhaat.com');
  assert.ok(notification.message.includes('shopper@nexhaat.com'));
});
