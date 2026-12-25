# Offline AI Runtime Test Matrix

**Date:** 2026-12-25

## 1. Automated Test Execution Summary

| Suite / Command | Scope | Result | Environment Note |
|---|---|---|---|
| `python3 -m unittest tests/test_offline_ai_recovery.py -v` | Pure-stdlib Python `app.ai.offline` (19 EN/BN/Banglish queries, RBAC, 12-scenario security, DB error/timeout, honesty flags) | **8/8 PASS (0.007s)** | Disposable in-memory adapter |
| `python3 -m py_compile app/api/routes/ai.py app/ai/core/local_llm.py app/ai/offline/capabilities.py app/ai/offline/nlu.py app/ai/offline/orchestrator.py tests/test_offline_ai_recovery.py` | Python 3.11 syntax compilation | **PASS (exit 0)** | Stdlib compiler |
| `node --test tests-node/server-offline-ai.test.ts` | Express `/api/v1/ai` (diagnostics, EN/BN/Banglish, SSE, authority label, mock Flask proxy + 502 fail-closed, `autoRoutePrompt` Maps guard) | **5/5 PASS (425ms)** | Live ephemeral localhost servers |
| `npm test` | Full Node server + adapter + client unit suite | **PASS (88/88 unit + server suites)** | Node v22.24.0 |
| `compile_applet` | Production Vite + TypeScript build | **PASS** | Built cleanly |
| `lint_applet` (`tsc --noEmit`) | TypeScript type checking | **PASS (exit 0)** | Zero errors |
| Live `curl` vs `http://127.0.0.1:3000` | `/api/v1/ai/offline/diagnostics`, BN budget query, Banglish shop query | **PASS (HTTP 200)** | Express local runtime |
| `python3 -m unittest tests/test_offline_ai_platform.py -v` | Full Flask app test | **BLOCKED** | `ModuleNotFoundError: No module named 'click'` (no `pip`) |
| `python -m pytest -q` | Repository Python test suite | **NOT RUN** | `pytest` not installed |
| `python -m ruff check .` | Python linter | **NOT RUN** | `ruff` not installed |
| `flask --app run.py db heads` | Alembic single-head verification | **NOT RUN** | `flask` not installed (40 files in `migrations/versions/`) |
| Live PostgreSQL query test | Authoritative DB integration | **BLOCKED** | PostgreSQL not installed/configured |
| Local LLM inference test (Ollama / llama.cpp) | Actual GGUF/Ollama generation | **BLOCKED** | No server or model weights installed |

## 2. Multilingual Query Certification Matrix (EN / BN / Banglish)

| Query | Language | Intent | Budget Parsed | Canonical Term | Escalates? | Verified In |
|---|---|---|---|---|---|---|
| `"Show available rice."` | EN | `product_search` | — | `rice` | No | Python |
| `"Which shop sells rice?"` | EN | `shop_query` | — | `rice` | No | Python + Node |
| `"Find the cheapest rice."` | EN | `product_search` (`cheapest`) | — | `rice` | No | Python |
| `"Show products under 350 taka."` | EN | `product_search` | `350.00` | — | No | Python |
| `"Find products within my budget of 350."` | EN | `product_search` | `350.00` | — | No | Python |
| `"Show products below ৳500."` | EN | `product_search` | `500.00` | — | No | Python + Node |
| `"Is this product in stock?"` | EN | `stock_query` | — | — | No | Python |
| `"Which shops have this item?"` | EN | `shop_query` | — | — | No | Python |
| `"Where is my order?"` | EN | `order_lookup` | — | — | No | Python + Node |
| `"আমার অর্ডার কোথায়?"` | BN | `order_lookup` | — | — | No | Python + `autoRoutePrompt` |
| `"৩৫০ টাকার মধ্যে চাল দেখাও।"` | BN | `product_search` | `350.00` | `rice` | No | Python + Node + Live `curl` |
| `"সবচেয়ে কম দামের পণ্য দেখাও।"` | BN | `product_search` (`cheapest`) | — | — | No | Python |
| `"কোন দোকানে চাল পাওয়া যায়?"` | BN | `shop_query` | — | `rice` | No | Python + Node + `autoRoutePrompt` |
| `"আমার অর্ডারের অবস্থা কী?"` | BN | `order_lookup` | — | — | No | Python + Node |
| `"amar order kothay"` | Banglish | `order_lookup` | — | — | No | Python + `autoRoutePrompt` |
| `"350 takar moddhe chal dekhao"` | Banglish | `product_search` | `350.00` | `rice` | No | Python + Node + `autoRoutePrompt` |
| `"kon dokane chal paoa jay"` | Banglish | `shop_query` | — | `rice` | No | Python + Live `curl` |
| `"sobcheye kom damer ponno dekhao"` | Banglish | `product_search` (`cheapest`) | — | — | No | Python + Node |
| `"order er obostha ki"` | Banglish | `order_lookup` | — | — | No | Python + Node |
| `"rice er stock ache"` | Banglish | `stock_query` | — | `rice` | No | Python |
