# NexHaat Phase 24 — Security Certification Report

## Automated Scans & Static Checks (Current Run)
- **Hardcoded Secrets / Private Keys Grep** (`app/`, `src/`, `server*.ts`, `android/app/src/`): **0 matches** (**PASS**).
- **Git Conflict Markers Grep** (`app/`, `src/`, `tests/`, `tests-node/`, `scripts/`, `server*.ts`, `android/app/src/`): **0 matches** (**PASS**).
- **Express Security Suite (`tests-node/server-security.test.ts`):** **PASS** (exact CORS allowlist, no credentials with wildcard, JSON object validation, `413` body limit, route rate limits, bounded concurrency with `close` cleanup, safe provider error handling).
- **Auth & Input Hardening Applied:**
  - `serverSecurity.ts:112` `response.once('close', release)` (`SEC-FIX-001`).
  - `src/lib/authValidation.ts` min password length aligned to `8` (`SEC-004`).
  - `app/api/routes/wishlist.py:38` `bool` `product_id` guard (`API-001`).
  - `app/api/routes/commerce.py:113,525` `bool` / non-int `variant_id` and `stock_quantity` guards.
  - `app/api/routes/support.py` pagination caps, 60s duplicate-submit idempotency, `SQLAlchemyError` rollback w/ safe `500`, CSRF respected.
  - `app/routes/support.py` `notify()` moved after `db.session.commit()`.

## Verified Security Controls
- **Authentication & Sessions:** `HttpOnly`, `SameSite=Lax`, `Secure` in production (`app/config.py`), `session.clear()` before 2FA challenge, login throttling, `hmac.compare_digest` for OTP/reset codes, `scrypt` + `timingSafeEqual` in Express local parity.
- **Authorization & Isolation:** Default-deny `/api/v1` checks, strict owner filtering on orders, timelines, payments, notifications, and support tickets.
- **AI / Prompt-Injection Boundaries:** `serverAI.ts` explicitly treats user/web/map input as untrusted data, disables marketplace tools in Express chat, and bounds `MAX_AI_CHAT_MESSAGES = 40`, `MAX_AI_CHAT_TEXT_LENGTH = 8_000`, `MAX_AI_CHAT_OUTPUT_TOKENS = 1_024`.
- **Telegram Webhooks:** `hmac.compare_digest`, DB-backed `ProcessedTelegramUpdate` idempotency, DB-backed HMAC-hashed `TelegramRateLimit`.

## Open Security Findings (Documented — Not Hidden)
| ID | Severity | Location | Finding | Status |
| --- | --- | --- | --- | --- |
| `SEC-001` | Moderate (dev-only) | `package-lock.json` (`vite-plugin-pwa` -> `workbox-build`) | 4 moderate transitive vulnerabilities (`glob`, `minimatch`); upgrade suggests breaking downgrade to `vite-plugin-pwa@1.1.0` | OPEN (monitor upstream) |
| `SEC-002` | P2 | `serverSecurity.ts:55` | In-memory `Map` rate limiting is single-instance only (adequate for local/preview; use Redis/shared store if horizontally scaled) | OPEN |
| `SEC-005` | P1/P2 | `firestore.rules:17-21` | `isAdmin()` checks `request.auth.token.email == 'enan992008microsoft.mail@gmail.com'` without checking `request.auth.token.email_verified == true` | OPEN (requires owner rule review & deploy) |
| `SEC-006` | P2 | `app/services/backup.py:125-148` | `_pg_backup` / `_pg_restore` pass DB URL (with password) via CLI args instead of `PGPASSWORD` env / `.pgpass` | OPEN (recommended before multi-tenant host use) |
| `DB-001` | P1 (code hygiene) | `migrations/versions/20261031_01_banners.py` | Duplicate `_check_column_type_legacy_sqlite` definition (line `191` shadows line `142`) | OPEN (owner approval required before editing migration) |

## Blocked Security Checks
- `ruff` static security/lint rules, CodeQL execution, live penetration testing, S3/ClamAV runtime upload quarantine tests: **BLOCKED** (missing tools/services in container).
