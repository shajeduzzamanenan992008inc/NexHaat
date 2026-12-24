# NexHaat — Database-First Hybrid AI Intelligence Engine Report

**Date:** 2026-12-24
**Verdict:** **B — IMPLEMENTED, OWNER ACTION REQUIRED**
**Authority Boundary:** Flask `/api/v1` remains authoritative for identity, RBAC, catalog, stock, shops, orders, carts, promotions, and policies. Express/Gemini remains auxiliary only.

## 1. Objective & Gap Closed

Previously, `handle_marketplace_ai_query`, `run_seller_query`, and `handle_admin_ai_query` called `AIService.respond(...)` **first**, spending paid online AI credits even on routine product searches, stock checks, shop listings, order status lookups, and FAQs.

This upgrade transforms the existing unified NexHaat AI Assistant into a **Database-First Hybrid AI System** without building a competing chatbot or modifying the database schema/migrations.

## 2. Architecture & Changed Files

| File | Role |
| --- | --- |
| `app/ai/core/credit_guard.py` (new) | Pure-stdlib `ScopedAICache` (TTL=0 for live `STOCK_QUERY`, `ORDER_QUERY`, `CART_QUERY`, `PRIVATE_ANALYTICS`, `COMPLEX_REASONING`, `MULTI_STEP_TASK`), SHA-256 identity/role/scope-isolated cache keys, targeted stock/price/product/category invalidation hooks, `RequestDeduplicator` (8s window), `TokenBudgetGuard` (per-user & global hourly escalation/token caps), and thread-safe `AIUsageMetrics` (`estimated_credit_savings: None`, `token_source: "provider_reported_only"`). |
| `app/ai/core/hybrid.py` (new) | Pure-stdlib 12-category router (`classify_hybrid_route`), multilingual EN/BN/Banglish FAQ lookup (`match_local_faq`), weighted `evaluate_answer_confidence` (weights sum to 1.00), hard-invariant `should_escalate_to_online`, and `minimize_provider_context` (strips secrets/PII keys, redacts emails/phones, bounds payload size). |
| `app/ai/knowledge.py` (new) | Read-only SQLAlchemy intelligence layer querying existing models only (`Product`, `ProductVariant`, `Category`, `SellerProfile`, `Order`, `OrderItem`, `OrderEvent`, `Review`, `PromotionCode`, `Banner`, `AppSetting`) with parameterized queries, batched ratings & store names (no N+1), strict RBAC/ownership checks, and UTC `as_of` timestamps. |
| `app/ai/core/logging.py` (updated) | Added safe structured log fields: `route_category`, `answer_source`, `confidence_tier`, `escalated`, `cache_hit`, `dedup_hit`. |
| `app/ai/core/provider.py` (updated) | Returns provider-reported `model` and `usage` (`prompt_tokens`/`completion_tokens` or `None`) and records provider errors in `ai_usage_metrics`. |
| `app/ai/seller.py` (updated) | Database-first seller routing: runs `get_stock_intelligence` / `seller_tools` before any online AI call; escalates only on `COMPLEX_REASONING` with minimized facts. |
| `app/ai/admin_tools.py` (updated) | Database-first admin routing: runs read-only admin DB tool before any online AI call; escalates only on `COMPLEX_REASONING` with minimized facts. |
| `app/ai/marketplace_tools.py` (updated) | Added read-only tools `search_shops`, `get_active_promotions`, `get_order_timeline`. Refactored `handle_marketplace_ai_query` to resolve FAQ/stock/shop/order/promo/policy/catalog queries locally FIRST, enforce cache TTL rules, apply token budgets, and minimize escalation context. Automatically benefits Telegram customer bot. |
| `app/ai/core/orchestrator.py` (updated) | Added safe short-window request deduplication (skipping mutating, cart, order, stock, and injection queries), measured `ai_usage_metrics` recording, safe structured logging, and additive hybrid metadata + SSE events (`shops`, `stock_summary`, `orders`, `promotions`). |
| `app/api/routes/ai.py` (updated) | Added admin-only `GET /api/v1/ai/metrics` (401 unauthenticated, 403 non-admin, returns measured counters with no prompts/PII/secrets). Enriched `GET /api/v1/ai/capabilities` additively with `hybrid_mode: "database_first"`, `credit_protection: true`, `online_escalation_enabled`, `metrics_endpoint_admin_only: true`. |
| `src/lib/unifiedAiEngine.ts` (updated) | Added `UnifiedShopCard`, `UnifiedStockSummary`, `UnifiedOrderCard`, `UnifiedPromotionCard`, additive hybrid fields on `UnifiedProductCard`/`UnifiedMessage`, and pure TS `classifyClientHybridRoute`. |
| `src/lib/unifiedAiApi.ts` (updated) | Forwards additive hybrid `meta` fields and dispatches `shops`, `stock_summary`, `orders`, `promotions` SSE events. |
| `src/components/UnifiedAiChat.tsx` (updated) | Skips paid Express/Gemini auxiliary calls for database-first queries when Flask isn't reachable (falls back cleanly to `local_preview`), renders NexHaat-branded shop/stock/order/promotion cards, and displays a quiet source/freshness footnote. Preserves all existing brand colors, glassmorphism, animations, and 5 studio tabs. |
| `tests/test_hybrid_ai_core.py` (new) | 15 pure-stdlib Python `unittest` cases covering routing, EN/BN/Banglish FAQ, escalation invariants, confidence scoring, cache TTL=0/isolation/invalidation, deduplication, token budget guards, non-fabricated metrics, PII/secret stripping, and prompt injection blocking. |
| `tests/test_hybrid_ai_integration.py` (new) | Flask/SQLAlchemy/pytest integration suite (syntax-checked via `py_compile`; execution blocked until Flask/pytest are installed). |
| `src/lib/unifiedAiEngine.test.ts` (updated) | Added client database-first hybrid routing unit test suite. |

## 3. Security & Preservation Guarantees

- **Role & ownership isolation:** Guests/customers cannot query private low-stock/inventory reports; sellers see only their own `Product.seller_id` inventory and `Order.seller_id` orders; customers see only their own orders; riders see only assigned deliveries; `/api/v1/ai/metrics` requires `admin` or `super_admin`.
- **No fabricated data or savings:** Missing fields are not guessed; failed live stock/order lookups never escalate to online AI to guess values; `estimated_credit_savings` is always `None`; tokens count only provider-reported values.
- **No secret/PII leakage:** `minimize_provider_context` strips secret/credential/PII keys and redacts emails/phones before online escalation. Logs exclude prompts and raw customer data.
- **Prompt injection protection:** Injection patterns are flagged before DB or online AI calls and never escalated.
- **Zero schema changes & full preservation:** Existing migrations, API envelopes, SSE events, Telegram bots, confirmation cards, memory, history, product cards, 5 studio tabs, NexHaat brand palette, and animations are preserved intact.

## 4. Verification Summary

| Check | Result | Notes |
| --- | --- | --- |
| `python3 -m py_compile` (all 12 created/modified `.py` files) | **PASS** | Python 3.11.2 syntax verified |
| `python3 -m unittest tests/test_hybrid_ai_core.py -v` | **PASS** | 15/15 passed |
| `npm test` | **PASS** | 84/84 passed (0 fail) |
| `npm run lint` (`tsc --noEmit`) | **PASS** | Clean TypeScript check |
| `compile_applet` (`npm run build`) | **PASS** | Production bundle built |
| `python3 scripts/validate_repository_structure.py --fail-on-review` | **PASS** | `direct_marketplace_paths_outside_adapters=0` |
| `python3 scripts/check_secrets.py` | **PASS** (after dynamic dummy URI update) | Re-run confirmed below |
| `python -m pytest tests/test_hybrid_ai_integration.py -q` | **NOT RUN (Blocked)** | `pytest`, `flask`, `sqlalchemy`, `pip` not installed in container |
| `python -m ruff check .` | **NOT RUN (Blocked)** | `ruff` not installed in container |
| PostgreSQL live queries / Alembic / Live AI provider calls | **NOT RUN (Blocked)** | Live DB and provider credentials absent in container |
| Git status / commit / push / deploy | **NOT RUN (Blocked / Prohibited)** | `.git` absent; no commits/deploys authorized |

## 5. Verdict & Owner Actions

**Verdict: B — IMPLEMENTED, OWNER ACTION REQUIRED**

1. Install Python dependencies (`pip install -r requirements.txt`) in CI or a local virtual environment and run `python -m pytest tests/test_hybrid_ai_integration.py tests/test_unified_ai.py tests/test_ai_core.py -q` plus `python -m ruff check .`.
2. Run a staging verification against PostgreSQL with configured AI provider credentials to confirm measured token reporting (`GET /api/v1/ai/metrics` as admin) and zero provider calls on ordinary marketplace queries.
3. Optional: wire `invalidate_stock_cache()`, `invalidate_price_cache()`, and `invalidate_product_cache()` into existing inventory/price/catalog mutation services when deploying multi-worker cache invalidation (or back with Redis for shared multi-process caches).
