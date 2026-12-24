# PHASE 119 — Integration Sandbox Readiness & Feature-Preservation Metrics

**Date:** 2026-12-24  
**Status:** `CREDENTIALS_UNAVAILABLE` (all live/sandbox integrations `NOT_RUN`)

## 1. Integration Configuration Inventory (Env Var Names Only — Zero Values Read/Exposed)

Discovered from `app/config.py`:

| Integration | Key Env Variable Names | Runtime Status |
|---|---|---|
| Core / DB / Auth | `APP_ENV`, `DATABASE_URL`, `MAX_DATABASE_BYTES`, `SECRET_KEY`, `PUBLIC_BASE_URL`, `ADMIN_EMAIL`, `TWO_FACTOR_ENCRYPTION_KEY` | `SOURCE_PRESENT` / `CREDENTIALS_UNAVAILABLE` |
| AI Proxy | `AI_API_KEY`, `AI_BASE_URL`, `AI_MODEL`, `AI_PROVIDER`, `AI_MAX_CONTEXT_SIZE`, `AI_MAX_TOKENS`, `AI_MAX_TOOL_CALLS`, `AI_RATE_LIMIT`, `AI_RATE_LIMIT_WINDOW_SECONDS`, `AI_TIMEOUT` | `SOURCE_PRESENT` / `CREDENTIALS_UNAVAILABLE` |
| Object Storage / Media Scan | `CATALOG_MEDIA_BUCKET`, `CATALOG_MEDIA_ENDPOINT_URL`, `CATALOG_MEDIA_KEY_PREFIX`, `CATALOG_MEDIA_PUBLIC_BASE_URL`, `CATALOG_MEDIA_REGION`, `CATALOG_QUARANTINE_RETENTION_HOURS`, `CATALOG_SCAN_TIMEOUT`, `CATALOG_VIRUS_SCANNER`, `MAX_CATALOG_IMAGE_BYTES`, `MAX_CATALOG_IMAGE_PIXELS`, `MAX_CATALOG_QUARANTINE_BYTES`, `MAX_RASTER_IMAGE_PIXELS` | `SOURCE_PRESENT` / `CREDENTIALS_UNAVAILABLE` |
| Payments (SSLCOMMERZ) | `PAYMENT_SESSION_MINUTES`, `SSLCOMMERZ_STORE_ID`, `SSLCOMMERZ_STORE_PASSWORD`, `SSLCOMMERZ_TIMEOUT` | `SOURCE_PRESENT` / `CREDENTIALS_UNAVAILABLE` |
| Email (Brevo) | `BREVO_API_KEY`, `MAIL_DEFAULT_SENDER`, `MAIL_TIMEOUT`, `MAX_EMAIL_ATTEMPTS`, `SUPPORT_EMAIL` | `SOURCE_PRESENT` / `CREDENTIALS_UNAVAILABLE` |
| SMS | `SMS_API_KEY`, `SMS_API_SECRET`, `SMS_FALLBACK_API_KEY`, `SMS_FALLBACK_PROVIDER`, `SMS_MAX_ATTEMPTS`, `SMS_PROVIDER`, `SMS_SENDER_ID`, `SMS_TIMEOUT` | `SOURCE_PRESENT` / `CREDENTIALS_UNAVAILABLE` |
| Telegram Bots | `TELEGRAM_API_TIMEOUT`, `TELEGRAM_CUSTOMER_BOT_TOKEN`, `TELEGRAM_CUSTOMER_WEBHOOK_SECRET`, `TELEGRAM_RATE_LIMIT_PER_MINUTE`, `TELEGRAM_SECURITY_ADMIN_IDS`, `TELEGRAM_SECURITY_BOT_TOKEN`, `TELEGRAM_SECURITY_WEBHOOK_SECRET`, `TELEGRAM_SUPPORT_URL` | `SOURCE_PRESENT` / `CREDENTIALS_UNAVAILABLE` |
| Invoice | `INVOICE_FONT_PATH` | `SOURCE_PRESENT` |

No live payments, emails, SMS messages, Telegram webhooks, or cloud bucket uploads were triggered.

## 2. Verified Feature-Preservation Metrics (Directly Measured 2026-12-24)

| Metric | Value | Note |
|---|---:|---|
| Flask route decorators (`app/`) | `222` | `139` in `app/routes`, `81` in `app/api` |
| Express HTTP handlers (`server.ts`) | `18` | `10 POST`, `8 GET` |
| Alembic migration files / revisions | `35` / `35` | Single head: `20261104_01` |
| Python test files (`tests/test_*.py`) | `40` | Incl. `test_backup_security.py` (`13` functions) |
| Node test files (`*.test.*`) | `20` | `14` in `src/`, `6` in `tests-node/` (`4` `.test.ts`, `2` `.test.mjs`) |
| React components (`src/**/*.tsx`) | `42` | Preserved |
| Android Kotlin files (`android/**/*.kt`) | `109` | Preserved |
| GitHub Actions workflows | `9` | `57/57` external actions pinned to full 40-char SHA |
| CI `ruff` pinning | Unpinned in `ci.yml`, absent in `requirements-dev.txt` | Low-risk reproducibility gap |
| `LICENSE` | `12575B` (`094bc641b323af27...84033ea2`) | Untouched |
| `LICENSE-1` | Absent | Preserved absent |
| Repository structure validator | `PASS` (exit `0`) | `ignored_competing_lockfiles=1` (`bun.lock`) |
