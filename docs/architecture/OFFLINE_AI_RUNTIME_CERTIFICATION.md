# Offline AI Runtime Certification

**Date:** 2026-12-25  
**Verdict:** **B — Partially Verified**

## 1. Environment Snapshot (Measured Directly)

| Component | Observed Runtime State | Status |
|---|---|---|
| Repository `.git` | Not present in container (`fatal: not a git repository`) | UNVERIFIABLE |
| Node.js / npm | `v22.24.0` / `10.9.9` | AVAILABLE |
| Python | `/usr/bin/python3` (`Python 3.11.2`, stdlib only) | PARTIAL (no `pip`) |
| Flask / click / SQLAlchemy / psycopg | Not installed | BLOCKED |
| pytest / ruff | Not installed | BLOCKED |
| PostgreSQL (`psql`, `postgres`, `pg_isready`) | Not installed / not configured | BLOCKED |
| Ollama / `llama-server` / `.gguf` models | Not installed / not reachable | UNAVAILABLE |
| `GEMINI_API_KEY` / `DATABASE_URL` / `FLASK_BACKEND_URL` | Not configured | NOT_CONFIGURED |
| Alembic migration files (`migrations/versions/`) | **40** files present (previous baseline docs stated `35` — reconciled) | PRESENT (unrun) |

## 2. Verification Dimension Breakdown

The runtime strictly separates these dimensions in diagnostics (`verification_breakdown`):

1. **Code Present:** `true` (Python offline engine, Flask routes, Express router, React UI, Android client files preserved).
2. **Dependency Available:** Node.js dependencies installed (`true`); Python Flask/SQLAlchemy/PostgreSQL dependencies absent (`false`).
3. **Database Accessible:** Express in-memory store accessible (`true`, **non-authoritative**); Flask/PostgreSQL database accessible (`false`, **BLOCKED**).
4. **Retrieval Verified:** Express in-memory catalog retrieval verified (`true`); Python stdlib orchestrator verified against disposable in-memory adapter (`true`); Flask/PostgreSQL retrieval (`false`, **BLOCKED**).
5. **Local LLM Model Loaded:** `false` (no GGUF model or Ollama model installed).
6. **Local LLM Inference Verified:** `false` (no inference runtime available).
7. **End-to-End Flask + PostgreSQL Verified:** `false` (**BLOCKED**).

## 3. Changes Completed in This Certification Pass

- Removed hardcoded `offline_ai: true` from `app/api/routes/ai.py` and `serverOfflineAI.ts`; derived readiness from actual capability registry state (`ready_count > 0`) plus `offline_ai_initialized` and `offline_ai_status`.
- Added cross-platform, non-secret `safe_status()` helper to `app/ai/core/local_llm.py` (never exposes server filesystem paths; preserves existing `status()`, `available()`, `ensure_started()`).
- Added explicit `dependency_available`, `model_loaded: false`, `inference_verified: false` fields to `LocalModelRegistry.probe_local_llm_runtime()` and `verification_breakdown` to orchestrator diagnostics.
- Upgraded Bangla, Banglish, and English NLU (including `takar moddhe`, `order er obostha ki`, `sobcheye kom damer ponno dekhao`, `kon dokane chal paoa jay`, `rice er stock ache`, canonical synonym mapping `chal`/`চাল` -> `rice`, and `stock summary`/`stock report` routing under `stock_query` across all scopes for consistent RBAC enforcement).
- Expanded `ORDER_OR_CATALOG_RE` in `src/lib/unifiedAiEngine.ts` so `MAPS_GROUNDING_RE` (`কোথায় আছে`) never hijacks Bangla/Banglish marketplace queries.
- Added fail-closed `FLASK_BACKEND_URL` proxy support in `serverOfflineAI.ts` (returns 502/504 without silent fallback to fabricated Express data on Flask failure).
- Fixed a real RBAC routing defect caught by the new security test matrix: `"Show stock summary report"` previously bypassed `stock_query` when `scope="customer_ai"`. Now routed to `offline.inventory_intelligence` for all scopes with strict seller/admin RBAC.

## 4. Certification Verdict Justification

Verdict **A (Fully Certified)** requires live execution against Flask + PostgreSQL + full `pytest` suite + (where applicable) local LLM inference verification. Because Flask, SQLAlchemy, PostgreSQL, `pip`, `pytest`, `ruff`, Ollama, `llama-server`, and `.gguf` weights are absent in this sandbox container, the honest certification verdict is **B — Partially Verified**.
