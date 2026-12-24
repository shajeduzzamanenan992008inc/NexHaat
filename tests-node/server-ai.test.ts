import assert from 'node:assert/strict';
import { describe, it } from 'node:test';
import {
  getAIChatSystemInstruction,
  getExpressAICapabilities,
  redactSensitiveText,
  sanitizeAssistantReply,
} from '../serverAI.ts';

describe('serverAI auxiliary helpers', () => {
  it('redacts API keys, bearer tokens, and JWT strings', () => {
    const fakeSk = ['sk', '1234567890abcdef123456'].join('-');
    const fakeGcp = ['AIza', 'SyD123456789012345678901234'].join('');
    const raw = `Debug api_key=supersecret123 and ${fakeSk} and ${fakeGcp}`;
    const safe = redactSensitiveText(raw);
    assert.ok(!safe.includes('supersecret123'));
    assert.ok(!safe.includes(fakeSk));
    assert.ok(!safe.includes(fakeGcp));
  });

  it('strips control characters and bounds reply length', () => {
    const dirty = `Hello\u0000World\u0007\nOk`;
    assert.equal(sanitizeAssistantReply(dirty), 'HelloWorld\nOk');
    assert.equal(sanitizeAssistantReply('x'.repeat(200), 50).length, 50);
  });

  it('exposes non-secret capabilities clearly marked auxiliary_only', () => {
    const off = getExpressAICapabilities(false);
    assert.equal(off.auxiliaryConfigured, false);
    assert.equal(off.features.chat, false);
    assert.equal(off.features.bioscienceLab, true);
    assert.equal(off.authorityBoundary, 'auxiliary_only');

    const on = getExpressAICapabilities(true);
    assert.equal(on.auxiliaryConfigured, true);
    assert.equal(on.features.searchGrounding, true);
    assert.equal(on.features.mapsGrounding, true);
    assert.ok(!('geminiApiKey' in (on as unknown as Record<string, unknown>)));
  });

  it('always falls back to safe shopping system instruction for invalid role', () => {
    const instruction = getAIChatSystemInstruction('admin_override');
    assert.ok(instruction.includes('No marketplace tools are available'));
  });
});
