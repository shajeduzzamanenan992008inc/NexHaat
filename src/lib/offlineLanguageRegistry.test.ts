import assert from 'node:assert/strict';
import { describe, it } from 'node:test';
import {
  OFFLINE_LANGUAGES,
  OFFLINE_LANGUAGE_COUNT,
  computeLocalMathOrDiscount,
  detectOfflineLanguage,
  isRtlLanguage,
  normalizeBanglishText,
  normalizeSpeechTranscript,
  normalizeUnicodeDigits,
  translateLocalPhrase,
} from './offlineLanguageRegistry.ts';

describe('offlineLanguageRegistry: 56 languages & honest tiers', () => {
  it('registers all 56 priority languages with honest support tiers', () => {
    assert.equal(OFFLINE_LANGUAGE_COUNT, 56);
    const codes = new Set(OFFLINE_LANGUAGES.map((l) => l.code));
    for (const required of ['bn', 'en', 'hi', 'ur', 'ar', 'fa', 'he', 'ps', 'ta', 'ja', 'zh', 'ko', 'az']) {
      assert.equal(codes.has(required), true, `Missing language code: ${required}`);
    }
    const verified = OFFLINE_LANGUAGES.filter((l) => l.supportTier === 'verified_rules').map((l) => l.code).sort();
    assert.deepEqual(verified, ['bn', 'en', 'hi']);
  });

  it('flags RTL languages accurately and detects scripts', () => {
    for (const rtlCode of ['ar', 'ur', 'fa', 'he', 'ps']) {
      assert.equal(isRtlLanguage(rtlCode), true);
    }
    for (const ltrCode of ['en', 'bn', 'hi', 'ta', 'ru']) {
      assert.equal(isRtlLanguage(ltrCode), false);
    }
    assert.equal(detectOfflineLanguage('مرحبا بكم').rtl, true);
    assert.equal(detectOfflineLanguage('آج کی قیمت کیا ہے').code, 'ur');
    assert.equal(detectOfflineLanguage('قیمت این محصول چقدر است').code, 'fa');
    assert.equal(detectOfflineLanguage('שלום מה המחיר').code, 'he');
    assert.equal(detectOfflineLanguage('دا محصول څومره دی').code, 'ps');
    assert.equal(detectOfflineLanguage('২০০০ টাকার মধ্যে ফোন').code, 'bn');
  });

  it('normalizes Banglish, Unicode digits, speech transcripts, and local phrases', () => {
    const banglish = detectOfflineLanguage('amar headphone lagbe 2000 takar moddhe');
    assert.equal(banglish.code, 'bn');
    assert.equal(banglish.isBanglish, true);
    assert.equal(normalizeBanglishText('amar headphone lagbe').includes('আমার'), true);
    assert.equal(normalizeUnicodeDigits('২৫০০ টাকা'), '2500 টাকা');
    assert.equal(normalizeSpeechTranscript('show earbuds under tk ২০০'), 'Show earbuds under BDT 200?'.replace('Show', 'show'));

    const trBn = translateLocalPhrase('cash on delivery', 'bn');
    assert.equal(trBn.matched, true);
    assert.equal(trBn.translated.includes('ক্যাশ অন ডেলিভারি'), true);

    const trEn = translateLocalPhrase('ক্যাশ অন ডেলিভারি', 'en');
    assert.equal(trEn.matched, true);
    assert.equal(trEn.translated.toLowerCase().includes('cash on delivery'), true);
  });

  it('computes safe local math and discounts without eval', () => {
    assert.equal(computeLocalMathOrDiscount('(1200 + 300) * 2')?.value, 3000);
    assert.equal(computeLocalMathOrDiscount('20% off 1500')?.value, 1200);
    assert.equal(computeLocalMathOrDiscount('15% of 2000')?.value, 300);
    assert.equal(computeLocalMathOrDiscount('10 / 0'), null);
    assert.equal(computeLocalMathOrDiscount('globalThis.process.exit(1)'), null);
  });
});
