import assert from 'node:assert/strict';
import test from 'node:test';
import { auditServerEnv, loadServerEnv } from '../serverEnv.ts';

test('loadServerEnv provides safe defaults without requiring secrets', () => {
  const cfg = loadServerEnv({});
  assert.equal(cfg.nodeEnv, 'development');
  assert.equal(cfg.isProduction, false);
  assert.equal(cfg.isTesting, false);
  assert.equal(cfg.host, '0.0.0.0');
  assert.equal(cfg.port, 3000);
  assert.equal(cfg.corsOriginsRaw, undefined);
  assert.equal(cfg.geminiApiKey, undefined);
  assert.equal(cfg.hasGeminiApiKey, false);
});

test('loadServerEnv validates production mode, trimming, and port bounds', () => {
  const cfg = loadServerEnv({
    NODE_ENV: 'production',
    HOST: '127.0.0.1',
    PORT: '8080',
    EXPRESS_CORS_ORIGINS: ' https://nexhaat.example ',
    GEMINI_API_KEY: '  dummy-test-value  ',
  });
  assert.equal(cfg.isProduction, true);
  assert.equal(cfg.host, '127.0.0.1');
  assert.equal(cfg.port, 8080);
  assert.equal(cfg.corsOriginsRaw, 'https://nexhaat.example');
  assert.equal(cfg.hasGeminiApiKey, true);

  assert.throws(() => loadServerEnv({ PORT: '0' }), /PORT/);
  assert.throws(() => loadServerEnv({ PORT: '99999' }), /PORT/);
  assert.throws(() => loadServerEnv({ HOST: 'bad host/name' }), /HOST/);
});

test('auditServerEnv reports missing variable names without exposing values', () => {
  const cfg = loadServerEnv({
    NODE_ENV: 'production',
  });
  const issues = auditServerEnv(cfg);
  assert.equal(issues.length, 2);
  assert.match(issues[0], /EXPRESS_CORS_ORIGINS/);
  assert.match(issues[1], /GEMINI_API_KEY/);

  const configured = loadServerEnv({
    NODE_ENV: 'production',
    EXPRESS_CORS_ORIGINS: 'https://nexhaat.example',
    GEMINI_API_KEY: 'sentinel-must-never-appear',
  });
  const joined = auditServerEnv(configured).join('\n');
  assert.equal(joined, '');
  assert.ok(!joined.includes('sentinel-must-never-appear'));
});
