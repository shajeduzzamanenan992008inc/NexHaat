import test from 'node:test';
import assert from 'node:assert/strict';
import {
  addVoiceSearchEntry,
  removeVoiceSearchEntry,
  formatVoiceRelativeTime,
  VoiceSearchEntry,
} from './voiceSearchHistory.ts';

test('addVoiceSearchEntry adds a new voice query to the front and deduplicates case-insensitively', () => {
  const initial: VoiceSearchEntry[] = [
    { id: '1', query: 'Padma Ilish', timestamp: 1000 },
    { id: '2', query: 'Chinigura Rice', timestamp: 2000 },
  ];

  // Add duplicate with different casing
  const updated = addVoiceSearchEntry(initial, 'padma ilish');
  assert.equal(updated.length, 2);
  assert.equal(updated[0].query, 'padma ilish');
  assert.equal(updated[1].query, 'Chinigura Rice');
});

test('addVoiceSearchEntry respects maxItems constraint', () => {
  const initial: VoiceSearchEntry[] = [
    { id: '1', query: 'Query 1', timestamp: 1 },
    { id: '2', query: 'Query 2', timestamp: 2 },
    { id: '3', query: 'Query 3', timestamp: 3 },
  ];

  const updated = addVoiceSearchEntry(initial, 'Query 4', { maxItems: 3 });
  assert.equal(updated.length, 3);
  assert.equal(updated[0].query, 'Query 4');
  assert.equal(updated[1].query, 'Query 1');
  assert.equal(updated[2].query, 'Query 2');
});

test('addVoiceSearchEntry ignores empty or whitespace queries', () => {
  const initial: VoiceSearchEntry[] = [
    { id: '1', query: 'Padma Ilish', timestamp: 1000 },
  ];
  const updated = addVoiceSearchEntry(initial, '   ');
  assert.equal(updated.length, 1);
  assert.equal(updated[0].query, 'Padma Ilish');
});

test('removeVoiceSearchEntry removes matching query by string or id', () => {
  const initial: VoiceSearchEntry[] = [
    { id: '1', query: 'Padma Ilish', timestamp: 1000 },
    { id: '2', query: 'Chinigura Rice', timestamp: 2000 },
  ];

  const afterQueryRemoval = removeVoiceSearchEntry(initial, 'padma ilish');
  assert.equal(afterQueryRemoval.length, 1);
  assert.equal(afterQueryRemoval[0].query, 'Chinigura Rice');

  const afterIdRemoval = removeVoiceSearchEntry(initial, '2');
  assert.equal(afterIdRemoval.length, 1);
  assert.equal(afterIdRemoval[0].query, 'Padma Ilish');
});

test('formatVoiceRelativeTime formats time differences in English and Bengali', () => {
  const now = Date.now();
  assert.equal(formatVoiceRelativeTime(now - 30_000, false), 'Just now');
  assert.equal(formatVoiceRelativeTime(now - 30_000, true), 'এইমাত্র');

  assert.equal(formatVoiceRelativeTime(now - 15 * 60_000, false), '15m ago');
  assert.equal(formatVoiceRelativeTime(now - 15 * 60_000, true), '15 মি. আগে');

  assert.equal(formatVoiceRelativeTime(now - 3 * 3600_000, false), '3h ago');
  assert.equal(formatVoiceRelativeTime(now - 3 * 3600_000, true), '3 ঘণ্টা আগে');
});
