import test from 'node:test';
import assert from 'node:assert/strict';
import {
  cleanVoiceQuery,
  getSpeechLocale,
  extractSpeechTranscripts,
  getSpeechErrorMessage,
} from './webSpeech.ts';

test('getSpeechLocale resolves appropriate locale for Bengali and English', () => {
  assert.equal(getSpeechLocale('bn'), 'bn-BD');
  assert.equal(getSpeechLocale('bn-BD'), 'bn-BD');
  assert.equal(getSpeechLocale('en'), 'en-US');
  assert.equal(getSpeechLocale('en-US'), 'en-US');
  assert.equal(getSpeechLocale('other'), 'en-US');
});

test('cleanVoiceQuery strips conversational English prefixes', () => {
  assert.equal(cleanVoiceQuery('search for Padma Ilish'), 'Padma Ilish');
  assert.equal(cleanVoiceQuery('find me organic mustard oil'), 'organic mustard oil');
  assert.equal(cleanVoiceQuery('look for chinigura rice'), 'chinigura rice');
  assert.equal(cleanVoiceQuery('show me fresh mangoes.'), 'fresh mangoes');
  assert.equal(cleanVoiceQuery('I want to buy hilsha fish!'), 'hilsha fish');
  assert.equal(cleanVoiceQuery('buy honey'), 'honey');
  assert.equal(cleanVoiceQuery('please search for spices'), 'spices');
});

test('cleanVoiceQuery strips conversational Bengali prefixes and suffixes', () => {
  assert.equal(cleanVoiceQuery('খুঁজুন ইলিশ মাছ'), 'ইলিশ মাছ');
  assert.equal(cleanVoiceQuery('দয়া করে খুঁজুন খাঁটি মধু'), 'খাঁটি মধু');
  assert.equal(cleanVoiceQuery('খুঁজে দিন সরিষার তেল'), 'সরিষার তেল');
  assert.equal(cleanVoiceQuery('আমাকে পোলাও চাল দেখাও'), 'পোলাও চাল');
  assert.equal(cleanVoiceQuery('আম কিনতে চাই'), 'আম');
  assert.equal(cleanVoiceQuery('ইলিশ মাছ খুঁজুন।'), 'ইলিশ মাছ');
});

test('cleanVoiceQuery preserves normal search queries without prefixes', () => {
  assert.equal(cleanVoiceQuery('Hilsha Fish 1kg'), 'Hilsha Fish 1kg');
  assert.equal(cleanVoiceQuery('কাতলা মাছ'), 'কাতলা মাছ');
});

test('extractSpeechTranscripts aggregates interim and final results accurately', () => {
  const mockEvent = {
    resultIndex: 0,
    results: [
      { isFinal: true, length: 1, 0: { transcript: 'Padma' } },
      { isFinal: false, length: 1, 0: { transcript: 'Ilish' } },
    ],
  };

  const extracted = extractSpeechTranscripts(mockEvent);
  assert.equal(extracted.final, 'Padma');
  assert.equal(extracted.interim, 'Ilish');
  assert.equal(extracted.combined, 'Padma Ilish');
});

test('getSpeechErrorMessage provides clear user feedback in both languages', () => {
  const notAllowedBn = getSpeechErrorMessage('not-allowed', 'bn');
  assert.match(notAllowedBn, /মাইক্রোফোন/);

  const notAllowedEn = getSpeechErrorMessage('not-allowed', 'en');
  assert.match(notAllowedEn, /Microphone access is blocked/);

  const noSpeechBn = getSpeechErrorMessage('no-speech', 'bn');
  assert.match(noSpeechBn, /কোন শব্দ শনাক্ত হয়নি/);

  const noSpeechEn = getSpeechErrorMessage('no-speech', 'en');
  assert.match(noSpeechEn, /No speech was detected/);
});
