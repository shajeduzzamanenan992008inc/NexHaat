# NexHaat Offline Context Memory Architecture

**Date:** 2026-12-25  
**Modules:** `ConversationContextEngine` & `SessionState` in `app/ai/offline/orchestrator.py`; `OfflineContextStore` in `serverOfflineIntelligence.ts`; session & history forwarding in `src/lib/unifiedAiApi.ts` and `src/components/UnifiedAiChat.tsx`.

## 1. Isolation Key & Security Boundary

- Every session is keyed strictly by **`(principal, session_id)`**:
  - Authenticated user: `user:<user_id>|<session_id>`
  - Guest / unauthenticated: `guest|<session_id>`
- User B passing the exact same `session_id` string as User A **cannot** read or inherit User A's prior products, topic, constraints, or turns (verified by `test_cross_user_session_isolation_and_clear`).
- `session_id` is bounded to 64 characters and defaults to `'default'` when omitted.
- Per-user preference storage continues to block secret-like keys (`api_key`, `password`, `token`, `secret`).

## 2. Structured `SessionState` Schema

| Field | Purpose | Retention Bound |
|---|---|---|
| `active_topic` | Active topic/doc/query label for follow-up & memory recall | max 120 chars |
| `last_intent` | Previous turn's primary intent | max 64 chars |
| `last_query_term` | Cleaned canonical product/search term (pronouns/noise stripped) | max 120 chars |
| `last_products` | Last matched product cards for ordinal/pronoun/`cheaper_alternative` resolution | max 8 items |
| `last_shops` | Last matched shop cards | max 6 items |
| `last_constraints` | Carried constraints (e.g. `max_price`) | dict |
| `last_knowledge_doc_id` | Last matched `local_reference` / `verified_policy` document for `"Explain more"` | doc ID string |
| `last_answer_hash` | SHA-256 prefix (16 hex) of previous response | 16 chars |
| `recent_fallback_hashes` | Rolling signatures used to detect & prevent repeated generic fallbacks | last 6 hashes |
| `pending_clarification` | Optional clarification context when user sends a vague prompt | dict or `null` |
| `turns` | Bounded `{role, content, language, intent, answer_source}` turn buffer | max 16 turns |

In Express (`OfflineContextStore`), total active in-memory sessions are capped at `500` with LRU/oldest eviction to prevent unbounded memory growth.

## 3. Reference Resolution Rules

1. **Ordinal resolution (`ordinal_1`, `ordinal_2`, `ordinal_3`)**: Maps `"the first one"` / `"the second one"` / `"দ্বিতীয়টা"` to `last_products[idx]`. Checked **before** `last_knowledge_doc_id` inside `explain_more` so `"Tell me more about the second one."` returns Product #2 even if an earlier turn asked a general knowledge question.
2. **Pronoun & shop resolution (`shop_of_last_item`, `pronoun_item`)**: Noise/pronoun stripping ensures `"Which shop sells it?"`, `"Where can I buy it?"`, and `"কোন দোকানে এটি পাওয়া যায়?"` yield an empty `effective_term`, cleanly triggering resolution from `last_query_term` (or `last_products[0]`).
3. **Cheaper alternatives (`cheaper_alternative`)**: Computes `cheaper_than_price = min(prices)` from `last_products`, carries prior `max_price` and `last_query_term`, queries sorted `price_asc`, filters strictly `< cheaper_than_price`, and when none exist reports the **actual cheapest prior item** (fixing an earlier bug where `last_products[0]['name']` was paired with `min(prices)`).
4. **Memory recall (`memory_recall`)**: Returns up to the last **8** user questions in the current session (`"What did I ask earlier?"`, `"আগের প্রশ্ন"`).
5. **Explain more (`explain_more`)**: Expands `resolved_ordinal_product` → else `last_knowledge_doc_id` (using `details_*` fields) → else `last_products[0]` → else asks which topic/product to expand.

## 4. Client & API Synchronization

- `streamFlaskAiChat()` (`src/lib/unifiedAiApi.ts`) now forwards:
  - `session_id`: stable per-thread client conversation ID (`convId`).
  - `conversation_id`: numeric Flask DB ID when available (guarded by `typeof meta.conversation_id === 'number'` before updating `serverId`).
  - `history`: bounded recent window (last 8 non-empty `{role, content}` messages, each truncated to 1200 chars) so Express can hydrate context after restarts.
  - `allow_online_fallback`: explicit boolean.
- `DELETE /api/v1/ai/context?session_id=...` clears session memory in Express. Python exposes `ConversationContextEngine.clear_session(user_id, session_id)` and `clear_user(user_id)`.
- `UnifiedAiChat.tsx` guards `onDelta` against cumulative replay chunks and sets `serverHasContent = true` so `runLocalCatalogFallback()` never overwrites a non-empty streamed backend answer.

## 5. Known Limitations

- Express `OfflineContextStore` is process-local in-memory only; horizontal scaling or restarts rely on the client's bounded `history` hydration window until backed by authoritative Flask/PostgreSQL persistence.
