# NexHaat Offline AI — Recovery Report

**Date:** 2026-12-25

## Summary of Changes Made

1. **Repaired Python Offline AI Core (Pure Stdlib + Lazy DB Adapter)**
   - `app/ai/offline/nlu.py`: Expanded `IntentRecognitionEngine.recognize()` to accept `max_price` and detect product availability, budget suggestions, cheapest product, shop-by-product (`"which shop sells rice"`), order tracking (`"where is my order"`), and public out-of-stock queries. Fixed `_BUDGET_RE_LIST` to parse natural phrases such as `"within my budget of 350"` and `"tk."`.
   - `app/ai/offline/capabilities.py`: Added `OfflineCapabilitySpec` and `OfflineCapabilityRegistry` declaring capability ID, description, mechanism (`deterministic` vs `local_llm`), supported intents, required DB models, required dependencies, required local models, auth/permission requirements, timeout, `test_status`, `availability_status`, execution counts, and sanitized failure reasons. Enforces honest gating: a capability **never** reports `"ready"` until an actual execution test passes. Added cross-platform non-secret `LocalModelRegistry.probe_local_llm_runtime()` (GGUF + `llama-server` + optional localhost Ollama check with short timeout; zero auto-download, zero exposed paths).
   - `app/ai/offline/orchestrator.py`: Wired `OfflineCapabilityRegistry`, deterministic DB adapter execution for all marketplace intents (product search, compare, cheapest, budget, public availability, out-of-stock, RBAC-scoped stock summary, shop-by-product, ownership-scoped orders, promotions), `allow_online_fallback` opt-out enforcement in `HybridEscalationEngine.decide()`, structured non-secret error IDs (`err_off_*`), and `diagnostics_snapshot()`.
   - `app/ai/offline/__init__.py`: Exported `OfflineCapabilityRegistry` and `OfflineCapabilitySpec`.

2. **Enhanced Flask Authoritative Knowledge & AI API**
   - `app/ai/knowledge.py`: Added `out_of_stock_only` and `sort_by` (`featured | price_asc | price_desc`) to `search_products_knowledge()`, and updated `resolve_shop_knowledge()` to match approved sellers carrying active matching products (e.g., `"Which shop sells rice?"`).
   - `app/ai/marketplace_tools.py`: Separated public catalog out-of-stock lookups from private seller/admin inventory summary reports so customers/guests can ask `"Which products are out of stock?"` without leaking private inventory metrics.
   - `app/ai/core/orchestrator.py`: Passed `user=user` and real `_is_provider_configured()` instead of hardcoded `provider_configured=False` to `offline_ai_orchestrator.process_offline_turn()`.
   - `app/api/routes/ai.py`: Added non-secret `GET /api/v1/ai/offline/capabilities` and `GET /api/v1/ai/offline/diagnostics` performing a parameterized `SELECT 1` DB check and returning honest runtime health.

3. **Added Live Express Deterministic Offline AI Router**
   - `serverOfflineAI.ts` (mounted at `/api/v1/ai` in `serverMarketplace.ts`): Serves `/capabilities`, `/tools`, `/offline/languages`, `/offline/models`, `/offline/capabilities`, `/offline/diagnostics`, `/offline/translate`, `/chat`, and SSE `/chat/stream` backed by the live in-memory Express marketplace store and existing cookie session auth. Clearly labeled `runtime: "express_local_marketplace"` and `data_freshness: "local_store"` (never claims Flask/PostgreSQL authority).

4. **Fixed Frontend Offline-First Routing**
   - `src/lib/unifiedAiEngine.ts`: Added `ORDER_OR_CATALOG_RE` guard in `autoRoutePrompt()` so marketplace/order/shop/stock queries never set `useMapsGrounding=true` or `useSearchGrounding=true`. Updated `classifyClientHybridRoute()` to keep `"where is my order"`, `"which shop sells"`, `"cheapest"`, `"available products"`, and `"within my budget"` strictly `databaseFirst: true`.
   - `src/lib/unifiedAiApi.ts`: Added `should_escalate`, `capability_id`, and `runtime` optional fields to `StreamHandlers.onMeta`.
   - `src/components/UnifiedAiChat.tsx`: Reordered `sendPrompt()` to execute `/api/v1/ai/chat/stream` **before** online Gemini Web/Maps grounding or chat for all database-first/marketplace queries, preserving Gemini grounding for non-marketplace queries.

5. **Added Automated Verification Tests**
   - `tests/test_offline_ai_recovery.py`: Pure-stdlib Python test suite (runs without Flask/click) verifying all 10 required queries, capability registry honest gating, RBAC/cross-user isolation, online fallback opt-out, DB error/timeout safe errors, and diagnostics.
   - `tests-node/server-offline-ai.test.ts`: Node/TS integration test suite (added to `npm run test:server`) verifying Express `/api/v1/ai/*` diagnostics, all core queries, cross-user order isolation, private stock RBAC denial, online opt-out, and SSE streaming.

## Boundaries Preserved
- No duplicate chatbot or competing AI UI created.
- Deterministic Marketplace Intelligence remains completely independent of optional Local LLM Intelligence.
- No large models downloaded automatically; no mandatory paid AI provider added.
- Flask/PostgreSQL remains documented as authoritative for production marketplace records; Express runtime is honestly labeled as local in-memory store.
- Existing 5 studio tabs, Telegram integration files, and UI layout preserved.

---

## Addendum (2026-12-25) — Offline AI Intelligence Reconstruction

1. **Curated Bilingual Reference Corpus & Retrieval:** Added `app/ai/offline/knowledge_base.py` (`REFERENCE_DOCUMENTS`) and `OFFLINE_REFERENCE_DOCS` in `serverOfflineIntelligence.ts`, distinctly tagged `source_type="local_reference"` (separate from `verified_policy`), with phrase-weighted + word-boundary short-acronym (`ai`, `ml`, `uk`) scoring.
2. **Upgraded NLU & Security:** Added structured additive fields on `OfflineNLUResult`, conversational/analytical/knowledge/clarification/memory-recall intents, word-boundary ASCII matching (fixing `boil`/`oil` and `shopping`/`shop`), pronoun/ordinal/cheaper reference detection, and hardened injection detection (`developer secrets`, `database url`).
3. **Structured Session Memory & Four-Layer Reasoning:** Added `SessionState`, `AnswerQualityValidator`, `ConversationContextEngine.clear_session()`, and optional `local_llm_callable` hook in `app/ai/offline/orchestrator.py`; mirrored via `OfflineContextStore`, `validateAnswerQuality()`, and `DELETE /api/v1/ai/context` in Express. Fixed the `no_cheaper` price-pairing bug and ordinal precedence inside `explain_more`.
4. **Frontend Stream & Context Hardening:** Updated `src/lib/unifiedAiApi.ts` and `src/components/UnifiedAiChat.tsx` to pass stable `session_id`, bounded recent `history` (max 8 turns), and `allow_online_fallback`, guard numeric `serverId`, prevent cumulative SSE chunk duplication, and preserve streamed backend answers (`serverHasContent`).
5. **Evaluation & Regression Suites:** Added `tests/data/offline_ai_eval_dataset.json` (700 cases), `scripts/eval_offline_ai.py`, `tests/test_offline_ai_conversation.py`, and multi-turn scenario A–F tests in `tests-node/server-offline-ai.test.ts`.
6. **New Architecture & Evaluation Docs:** See `OFFLINE_CONVERSATION_INTELLIGENCE.md`, `OFFLINE_CONTEXT_MEMORY_ARCHITECTURE.md`, `OFFLINE_REASONING_ENGINE.md`, `OFFLINE_AI_ANSWER_QUALITY_REPORT.md`, `OFFLINE_AI_CONVERSATION_EVALUATION.md`, and `OFFLINE_AI_REPETITIVE_RESPONSE_REGRESSION.md`.

