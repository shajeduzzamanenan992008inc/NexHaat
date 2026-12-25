# Offline AI Runtime Certification Report

**Date:** 2026-12-25  
**Certification Verdict:** **B — Partially Verified**

## Executive Summary

NexHaat's offline-first AI core, Express local marketplace router, frontend grounding guards, and fail-closed Flask proxy have been hardened, honestly labeled, and verified across Python stdlib unit tests (**8/8 PASS**), Node/Express tests (**5/5 PASS**), full `npm test` (**88/88 unit + server PASS**), live `curl` checks against port `3000`, `compile_applet`, and `tsc --noEmit`.

Full end-to-end production certification against **Flask + PostgreSQL + Alembic + pytest + optional local LLM** remains **BLOCKED** by the current container environment (no `.git`, no `pip`, no Flask/click/SQLAlchemy/psycopg, no PostgreSQL, no `pytest`/`ruff`, no Ollama/`llama-server`/GGUF weights).

## Key Verified Fixes in This Pass

1. **Removed Hardcoded Readiness Claims:** `app/api/routes/ai.py` and `serverOfflineAI.ts` now derive `offline_ai` from real capability registry state (`ready_count > 0`) and expose `offline_ai_initialized`, `offline_ai_status`, and `verification_breakdown`.
2. **Enforced Flask vs. Express Authority Boundary:** Added fail-closed `FLASK_BACKEND_URL` proxy support in `serverOfflineAI.ts` with `X-NexHaat-Service-Token`, strict origin validation, `redirect: 'error'`, and `8000ms` timeout. Verified HTTP **502** (`flask_proxy_failed`) with **zero** silent substitution of Express in-memory data when Flask fails.
3. **Closed Local LLM Path Leak:** Added cross-platform non-secret `safe_status()` helper in `app/ai/core/local_llm.py` (preserves legacy functions without returning filesystem paths).
4. **Completed Bangla/Banglish/English NLU & Grounding Guard:** Fixed `takar moddhe`, `order er obostha ki`, `sobcheye kom damer ponno dekhao`, `kon dokane chal paoa jay`, `rice er stock ache`, canonical synonym mapping (`চাল`/`chal` -> `rice`), and `ORDER_OR_CATALOG_RE` protection against Maps grounding hijacking.
5. **Closed RBAC Routing Gap:** `"Show stock summary report"` now routes to `offline.inventory_intelligence` across all scopes so guests/customers/pending sellers are denied and approved sellers/admins receive scoped reports.
6. **Reconciled Migration Baseline Count:** `migrations/versions/` actually contains **40** migration files (historical baseline docs stated `35`).

## Remaining Owner / Environment Actions to Reach Verdict A

1. Provision a Python 3.11+ environment with `requirements.txt` and `pytest`/`ruff`, plus a disposable PostgreSQL instance.
2. Run `flask --app run.py db heads`, `python -m pytest -q`, `python -m ruff check .`, and `tests/test_offline_ai_platform.py`.
3. Configure `FLASK_BACKEND_URL` (and optional `FLASK_SERVICE_TOKEN`) on the Express service in staging to verify live proxy forwarding to Flask.
4. Optionally install Ollama or `llama-server` + a licensed `.gguf` model only if local generative LLM inference is required; otherwise deterministic offline intelligence remains active with zero auto-downloads.

---

## Addendum (2026-12-25) — Conversation Intelligence Reconstruction Verification

**Updated Verdict:** **B — Partially Verified** (unchanged honestly: live Flask+PostgreSQL and optional local LLM runtime remain absent in this container).

### Real Measured Results After Reconstruction
- **Python unit & regression suite (`tests/test_offline_ai_recovery.py` + `tests/test_offline_ai_conversation.py`):** **14/14 OK (0.067s)** (covers scenario A–F, BN/Banglish multi-turn, memory recall, ordinal priority, cross-user session isolation, `AnswerQualityValidator`, and optional `local_llm_callable` hook).
- **Express server test suite (`npm run test:server`):** **25/25 PASS (1208.5ms)** (includes Express scenario A–F, `DELETE /api/v1/ai/context`, BN script reply, repetitive unknown prompts, fail-closed Flask proxy).
- **700-case evaluation harness (`scripts/eval_offline_ai.py`):**
  - Intent accuracy: **100.0% (550/550)**
  - Entity/budget accuracy: **100.0% (35/35)**
  - Multi-turn context resolution: **100.0% (100/100)**
  - Marketplace query accuracy: **100.0% (100/100)**
  - Bangla & Banglish accuracy: **100.0% (100/100)**
  - Honest limitation accuracy: **100.0% (50/50)**
  - Repetitive regression uniqueness: **49/50 (2.0% dup rate; 0 duplicate fallbacks — 1 shared `water_cycle` reference doc for *salt evaporation* & *dew condensation*)**
  - Security unauthorized leaks: **0/50 (0.0%)**
  - Average latency: **1.732 ms**
- **Disclosures:** Evaluation uses an in-memory disposable DB adapter with `local_llm_available = false`. No ChatGPT-level open-ended generative reasoning is claimed without an installed local LLM or gated online provider.

