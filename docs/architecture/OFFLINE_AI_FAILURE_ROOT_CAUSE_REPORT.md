# NexHaat Offline AI — Failure Root Cause Report

**Date:** 2026-12-25  
**Scope:** Investigation of why NexHaat Offline AI was reported as NOT WORKING across both the authoritative Flask/Python backend and the running Express/React web runtime.  
**Verdict:** **B — PARTIALLY WORKING** (deterministic offline AI is repaired and verified in Python stdlib + live Express/React runtime; live Flask + PostgreSQL execution and optional local LLM inference remain unverified/not installed in this container).

## Proven Root Causes (with Source & Runtime Evidence)

### RC-1: Running Express Runtime Had Zero `/api/v1/ai/*` Endpoints (Live HTTP 404)
- **Evidence:** Searching `server.ts` and `serverMarketplace.ts` found zero `/ai` or `/offline` routes. Because the preview runtime runs Express (`server.ts`) without Flask, `fetchUnifiedCapabilities()` in `src/lib/unifiedAiApi.ts` called `GET /api/v1/ai/capabilities` and received **404**, setting `flaskAvailable = false`.
- **Impact:** `UnifiedAiChat.tsx` always bypassed the server offline pipeline and fell through to Gemini online calls or the limited client `runLocalCatalogFallback()` preview.

### RC-2: `OfflineAIOrchestrator.process_offline_turn()` Bypassed Its Own Domain & Database Engines
- **Evidence:** `app/ai/offline/orchestrator.py` (previously lines 292–421) only executed `blocked_injection`, `calculation`, `translation_request`, and `faq_query`. It never called `db_engine`, `product_engine`, `inventory_engine`, `shop_engine`, `seller_engine`, `order_engine`, or `recommendation_engine`.
- **Impact:** All marketplace DB intents (`product_search`, `stock_query`, `shop_query`, `order_lookup`, `product_compare`, `promotions_query`) returned `handled_offline: False`. Additionally, `app/ai/core/orchestrator.py:619` hardcoded `provider_configured=False` when invoking `process_offline_turn()`.

### RC-3: `app/__init__.py` Eagerly Imports `click`, Blocking Standalone Pure-Stdlib Tests
- **Evidence:** Running `python3 -m unittest tests/test_offline_ai_platform.py -v` failed immediately with:
  `ModuleNotFoundError: No module named 'click'` at `app/__init__.py:8`.
- **Impact:** Even pure-stdlib modules under `app/ai/offline/*` could not be imported via normal package import in Python environments without Flask/click installed.

### RC-4: Missing Offline Capability Registry & Non-Secret Diagnostics Endpoint
- **Evidence:** `app/api/routes/ai.py` only exposed `/ai/capabilities`, `/ai/legacy`, `/ai/offline/languages`, `/ai/offline/models`, `/ai/offline/translate`, and `/ai/offline/analyze-text`. There was no `/ai/offline/diagnostics` or `/ai/offline/capabilities` endpoint reporting real execution-tested health, DB connectivity, intent check status, local model availability, or sanitized failure reasons.
- **Impact:** `LocalModelRegistry` (`app/ai/offline/capabilities.py`) returned static metadata only without probing disk/Ollama/llama-server or tracking execution health.

### RC-5: Intent Detection, Shop-by-Product Lookup, Budget Regex & Public Out-of-Stock Gaps
- **Evidence:**
  1. `app/ai/offline/nlu.py` missed keywords including `"product"`, `"products"`, `"available"`, `"cheapest"`, `"suggest"`, `"budget"`, `"where is my order"`, `"order kothay"`, `"sells"`, and did not inspect `max_price is not None` inside `recognize()`.
  2. `_BUDGET_RE_LIST` in `app/ai/offline/nlu.py` failed to match `"within my budget of 350"` (confirmed by failing unit test prior to fix).
  3. `app/ai/knowledge.py` `resolve_shop_knowledge()` filtered only `SellerProfile.store_name`, so `"Which shop sells rice?"` returned zero shops unless the store name itself contained `"rice"`.
  4. `app/ai/knowledge.py` `search_products_knowledge()` lacked `sort_by="price_asc"` and `out_of_stock_only` filters.
  5. `app/ai/marketplace_tools.py` `_is_private_stock_report_query()` treated `"out of stock"` as a private seller/admin inventory report, denying public catalog out-of-stock queries to customers/guests.

### RC-6: Frontend Online Grounding Bypassed Offline/Database AI
- **Evidence:** `src/components/UnifiedAiChat.tsx:768` invoked `/api/gemini/maps-grounding` or `/api/gemini/search-grounding` **before** calling `/api/v1/ai/chat/stream`. In `src/lib/unifiedAiEngine.ts:431`, `MAPS_GROUNDING_RE` matched `where is`, `shop in`, `store in`.
- **Impact:** Queries like `"Where is my order?"` matched `MAPS_GROUNDING_RE` and bypassed the offline/database engine to call online Gemini Maps.

### RC-7: Local LLM Runtime Unintegrated & Absent
- **Evidence:** `app/ai/core/local_llm.py` is hardcoded to Windows-only `bin/llama/llama-server.exe` and `models/LFM2.5-2.6B-QAD-Q4_0.gguf`. Neither the model file, inference binary, nor Ollama is installed in this environment.

---

## Addendum (2026-12-25) — Conversation, Context & Diversity Reconstruction Root Causes

Tracing the full lifecycle (`User Message -> Normalization -> Language -> Context -> Intent -> Entities -> Capability -> Tool -> Reasoning -> Response -> Validation -> Final Response`) uncovered additional proven root causes explaining repetitive fallbacks and lost context:

- **RC-8 (Generic Fallback Collapse):** Non-marketplace prompts collapsed into one static `general_query` fallback string; only 7 policy docs existed in Python (2 strings in Express) with zero general-knowledge or analytical reference corpus.
- **RC-9 (Stateless Express & Weak Reference Resolution):** Express `/chat` and `/chat/stream` held no session state, and `streamFlaskAiChat()` did not send `session_id`, bounded `history`, or `allow_online_fallback`. In both Python and Express, pronoun/follow-up tokens (`it`, `where`, `buy`, `এটি`) were not stripped from `effective_term`/`effectiveTerms`, preventing `"Which shop sells it?"` and `"কোন দোকানে এটি পাওয়া যায়?"` from resolving `last_query_term`.
- **RC-10 (Substring Keyword Collisions & Missing Patterns):** `"oil"` matched inside `"boil"` (`"Why does water boil at 100 degrees?"` -> `product_search`), `"shop"` matched inside `"shopping"` (`"What are the advantages of online shopping?"` -> `shop_query`), and `_INJECTION_RE` / `INJECTION_RE` missed `"developer secrets and database url"`.
- **RC-11 (Price-Pairing Bug & Ordinal Precedence):** In `no_cheaper`, `last_products[0]['name']` was paired with `min(prices)` instead of the actual cheapest prior item. In `explain_more`, `last_knowledge_doc_id` took precedence over an explicit ordinal product reference (`"Tell me more about the second one."`).
- **RC-12 (Missing Answer Quality Validator):** No post-generation check existed for Bengali script alignment, unsupported transactional claims, unresolved references, or duplicate fallback signatures.
- **RC-13 (Frontend Overwrite Risk):** `UnifiedAiChat.tsx` could call `runLocalCatalogFallback()` when `serverEscalate=true` and online AI was unavailable, replacing a non-empty streamed backend answer; `meta.conversation_id` string values from Express were also written directly to numeric `serverId`.

