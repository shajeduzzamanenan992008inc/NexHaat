# AI Security and Privacy Report

- **Date:** 2026-12-24
- **Scope:** Security/privacy review of the additive marketplace-intelligence slice and related test-harness repairs.
- **Verdict:** **B — IMPLEMENTATION COMPLETE, OWNER ACTION REQUIRED** for production security verification (live providers, PG runtime, full CI).

## Controls Verified in This Pass

- **Authentication:** delivery estimate/exceptions, suspicious orders, seller low-stock, watchlist require signed-in session; unauthenticated request returns `401` (tested).
- **Role isolation:**
  - customer cannot read seller low-stock endpoint (`403`, tested)
  - customer cannot read delivery exceptions (`403`, tested)
  - customer cannot read suspicious orders (`403`, tested)
- **Ownership isolation:** delivery estimate returns `404` for a different customer (tested); seller low-stock filters `seller_id == user.id`; watchlist filters `user_id == user.id`; failed deliveries filter rider own unless staff.
- **Read-only by design:** all new endpoints are GET/POST read-only queries; no order, payment, product, stock, or address mutation; no external calls.
- **Input validation:** decimal range checks for money, integer limit/threshold bounds, slug length limits, JSON object validation, `slugs` list 2–4.
- **Output honesty:** ETA marked `is_estimate`; suspicious orders note "not proof of fraud"; review sentiment uses approved reviews only; speech counts separated from text counts.
- **Secrets:** no secrets added; `.env.example` untouched; no `VITE_*` secrets; Google Maps absent fails closed (`GEOCODING_UNAVAILABLE`).
- **AI prompt-injection defenses:** existing flags in `app/ai/core/intents.py`; tests in existing AI suites passed.
- **Test harness repairs:** only fixtures/test setup; no assertions weakened.

## Existing Controls Preserved

CSRF (Flask-WTF), RBAC helpers, session auth (`auth_version`), rate limiting, audit logging, Pydantic-like schema validation in `ToolRegistry`, provider redaction/minimization helpers.

## Not Verified / Limitations

- No live paid provider calls, Google Maps calls, STT/TTS calls.
- PostgreSQL runtime, ClamAV malware scanning, full secret/dependency audit were not run in this pass; see existing CI/security reports.
- Rule-based suspicious-order flags are explainable heuristics, not a fraud certainty verdict.
- In-process AI rate-limit state can leak between test modules in one pytest process; noted as test-isolation limitation.
