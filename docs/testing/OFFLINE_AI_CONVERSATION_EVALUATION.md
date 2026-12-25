# Offline AI Conversation Evaluation

**Date:** 2026-12-25  
**Harness:** `scripts/eval_offline_ai.py`  
**Dataset:** `tests/data/offline_ai_eval_dataset.json` (**700 repeatable cases**, version `2026-12-25.1`)  
**Regression Suites:** `tests/test_offline_ai_recovery.py`, `tests/test_offline_ai_conversation.py`, `tests-node/server-offline-ai.test.ts`

## 1. Environment & Mode Disclosure

- **Python:** `3.11.2` (pure stdlib; Flask/click/SQLAlchemy/PostgreSQL/`pytest`/`ruff` not installed in container)
- **Node:** `v22.24.0` (`npm run test:server`)
- **DB Mode:** In-memory disposable DB adapter (zero production data)
- **Local LLM Available:** `false` (`ollama` / `llama-server` / `.gguf` weights absent)

## 2. Dataset Composition & Real Measured Pass Rates

| Category | Cases | Pre-Fix Passed | Post-Fix Passed | Pass Rate |
|---|---:|---:|---:|---:|
| `general_knowledge` | 100 | 92 | **100** | 100.0% |
| `ordinary_conversation` | 100 | 54 | **100** | 100.0% |
| `multi_turn_context` | 100 | 60 | **100** | 100.0% |
| `bangla_banglish` | 100 | 75 | **100** | 100.0% |
| `marketplace` | 100 | 85 | **100** | 100.0% |
| `ambiguous` | 50 | 35 | **50** | 100.0% |
| `unknown_unsupported` | 50 | 40 | **50** | 100.0% |
| `repetitive_regression` | 50 | 50 | **50** | 100.0% |
| `privacy_authz` | 50 | 45 | **50** | 100.0% |
| **Total** | **700** | **536** | **700** | **100.0%** |

## 3. Exact Scenario A–F Verification (Both Python & Express)

Verified end-to-end in `tests/test_offline_ai_conversation.py::test_scenario_a_to_f_exact_conversation` and `tests-node/server-offline-ai.test.ts`:

| Turn | User Prompt | Result | Verified |
|---|---|---|---|
| A | `"What is Bangladesh?"` | `reasoning_layer="local_reference_rag"`, mentions Dhaka, distinct answer | PASS (Py + TS) |
| B | `"What is artificial intelligence?"` | `reasoning_layer="local_reference_rag"`, distinct from A | PASS (Py + TS) |
| C | `"Why is the sky blue?"` | `reasoning_layer="local_reference_rag"`, explains Rayleigh scattering, A/B/C all distinct | PASS (Py + TS) |
| D | `"Find rice under 350 taka."` | `intent="product_search"`, all returned items `<= 350` | PASS (Py + TS) |
| E | `"Which shop sells it?"` | `intent="shop_query"`, `context_used=True`, resolved `"rice"` from Turn D, returns approved shop | PASS (Py + TS) |
| F | `"Show cheaper alternatives."` | `context_used=True`, sorted ascending, reports actual cheapest matching item | PASS (Py + TS) |

## 4. Test Execution Summary

- `python3 -m unittest tests/test_offline_ai_recovery.py tests/test_offline_ai_conversation.py -v` → **14/14 OK (0.067s)**
- `npm run test:server` → **25/25 PASS (1208.5ms)**
- `python3 scripts/eval_offline_ai.py` → **700 cases, 0 sample failures, avg latency 1.732 ms**

## 5. How to Re-Run

```bash
python3 scripts/eval_offline_ai.py
python3 -m unittest tests/test_offline_ai_recovery.py tests/test_offline_ai_conversation.py -v
npm run test:server
```

## 6. Certification Boundary

This evaluation measures the curated 700-case deterministic & local-RAG benchmark against disposable in-memory adapters. It does **not** certify unseen open-ended natural language reasoning or live Flask+PostgreSQL deployment.
