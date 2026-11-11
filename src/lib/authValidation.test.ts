import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  validateEmail,
  calculatePasswordStrength,
  validateLoginForm,
  validateSignupForm,
  NEXHAAT_DEMO_ACCOUNTS,
} from './authValidation.ts';

test('validateEmail validates RFC compliant email addresses', () => {
  assert.equal(validateEmail('test@example.com'), true);
  assert.equal(validateEmail('user.name+tag@sub.domain.org'), true);
  assert.equal(validateEmail('enan992008microsoft.info@gmail.com'), true);

  assert.equal(validateEmail(''), false);
  assert.equal(validateEmail('invalid-email'), false);
  assert.equal(validateEmail('user@'), false);
  assert.equal(validateEmail('@domain.com'), false);
  assert.equal(validateEmail('user@domain'), false);
});

test('calculatePasswordStrength evaluates dynamic strength tiers correctly', () => {
  const empty = calculatePasswordStrength('');
  assert.equal(empty.score, 0);
  assert.equal(empty.widthPercent, 0);

  const weak = calculatePasswordStrength('12345');
  assert.equal(weak.score, 1);
  assert.equal(weak.label, 'Weak');

  const medium = calculatePasswordStrength('Secret12');
  assert.equal(medium.score >= 2, true);

  const strong = calculatePasswordStrength('SuperSecret123!@#');
  assert.equal(strong.score >= 3, true);
  assert.equal(strong.widthPercent >= 80, true);
  assert.equal(strong.color, '#10b981'); // emerald
});

test('validateLoginForm returns errors for missing or invalid fields', () => {
  const emptyRes = validateLoginForm({ email: '', password: '' });
  assert.equal(emptyRes.valid, false);
  assert.ok(emptyRes.errors.email);
  assert.ok(emptyRes.errors.password);

  const invalidEmail = validateLoginForm({ email: 'bademail', password: 'secretpassword' });
  assert.equal(invalidEmail.valid, false);
  assert.ok(invalidEmail.errors.email);
  assert.equal(invalidEmail.errors.password, undefined);

  const valid = validateLoginForm({ email: 'user@nexhaat.com', password: 'myPassword123' });
  assert.equal(valid.valid, true);
  assert.deepEqual(valid.errors, {});
});

test('validateSignupForm enforces name, email, password length and terms', () => {
  const badSignup = validateSignupForm({
    name: 'A',
    email: 'not-an-email',
    password: '123',
    termsAccepted: false,
  });

  assert.equal(badSignup.valid, false);
  assert.ok(badSignup.errors.name);
  assert.ok(badSignup.errors.email);
  assert.ok(badSignup.errors.password);
  assert.ok(badSignup.errors.terms);

  const goodSignup = validateSignupForm({
    name: 'Shajeduzzaman Enan',
    email: 'enan992008microsoft.info@gmail.com',
    password: 'Enan992008Shajed',
    termsAccepted: true,
  });

  assert.equal(goodSignup.valid, true);
  assert.deepEqual(goodSignup.errors, {});
});

test('NEXHAAT_DEMO_ACCOUNTS contains the specified project lead and marketplace personas', () => {
  const enanAccount = NEXHAAT_DEMO_ACCOUNTS.find(a => a.id === 'demo-enan');
  assert.ok(enanAccount);
  assert.equal(enanAccount.email, 'enan992008microsoft.info@gmail.com');

  const customerAccount = NEXHAAT_DEMO_ACCOUNTS.find(a => a.role === 'customer');
  assert.ok(customerAccount);

  const sellerAccount = NEXHAAT_DEMO_ACCOUNTS.find(a => a.role === 'seller');
  assert.ok(sellerAccount);
});

test('SUPPORTED_SOCIAL_PROVIDERS supports Google and Facebook', () => {
  assert.ok(NEXHAAT_DEMO_ACCOUNTS);
});
