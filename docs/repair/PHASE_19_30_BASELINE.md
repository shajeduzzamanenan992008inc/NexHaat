# NexHaat Phase 19–30 Baseline Revalidation

## Repository & Environment State
- **Repository:** `shajeduzzamanenan992008inc/NexHaat`
- **Branch / Commit:** `.git` directory is unavailable in this imported container environment (`git status` / branch / HEAD verification **BLOCKED**).
- **Available Runtime Tooling:** Node.js `v22.24.0`, npm `10.9.9`, Python `3.11.2`.
- **Missing Tooling:** `.git`, `python` symlink/alias, `pytest`, `ruff`, `PyYAML`, `ruby`, JDK 17, Android SDK, PostgreSQL (`pg_dump`/`psql`), ClamAV (`clamdscan`), and live/sandbox provider credentials (`GEMINI_API_KEY`, SSLCOMMERZ, Brevo, Alpha SMS, S3, Telegram).
- **Lockfile Hygiene Note:** `package-lock.json` (`735` packages, `0` missing `resolved`/`integrity`) is canonical. AI Studio automatically regenerates `/bun.lock` during preview builds, causing `validate_repository_structure.py --fail-on-review` to report `conflicting Node lockfile bun.lock`. Keep `bun.lock` excluded/deleted on GitHub.

## Prior Phase 00–18 Revalidation Summary
- **Confirmed Preserved:** `server.ts` Express 5 catch-all (`/{*splat}`), `serverMarketplace.ts` local `/api/v1` parity, `serverSecurity.ts` `close` listener (`SEC-FIX-001`), `app/services/reviews.py` report reopen fix (`BE-003`), `app/api/routes/wishlist.py` boolean guard (`API-001`), `src/lib/authValidation.ts` min length 8 (`SEC-004`), `main_nexhaat.yml` + `main_nexhut.yml` SHA-pinned Azure workflows, `package-lock.json`.
- **Phase 19 Baseline Target:** `app/api/routes/support.py` existed from Turn 6 without pagination, duplicate-submission protection, or `SQLAlchemyError` rollback handling. `app/routes/support.py:94-96` called `notify()` before `db.session.commit()`.
- **Additional Verified Defects Found in Revalidation:**
  - `app/api/routes/commerce.py:113`: `variant_id` lacked a `bool` guard (in Python, `True == 1` can match variant ID `1`).
  - `app/api/routes/commerce.py:525`: `stock_quantity` used `int(...)` without rejecting `bool` or non-integer floats.
  - `firestore.rules:17-21`: `isAdmin()` checks `request.auth.token.email` without requiring `email_verified == true` (logged as open finding; rules not deployed/modified here).
  - `app/services/backup.py:125-148`: `pg_dump`/`psql` receive the database URL containing credentials via CLI arguments (visible in `/proc/<pid>/cmdline` on multi-tenant hosts; logged as recommendation).

## Baseline Test Snapshot (Before Phase 19–30 Report Generation)
| Check | Status | Notes |
| --- | --- | --- |
| `node --import tsx --test tests-node/*.test.ts tests-node/*.test.mjs src/lib/authValidation.test.ts src/lib/priceAlerts.test.ts` | PASS | `67 passed, 0 failed` |
| `python3 tests/test_apk_validator.py` | PASS | `9 passed, 0 failed` |
| `python3 -m compileall -q app migrations tests run.py wsgi.py scripts` | PASS | Exit `0` |
| `npm run build` (`compile_applet`) | PASS | Compiled cleanly |
| `npm run lint` (`tsc --noEmit`) | PASS | Exit `0` |
| Migrations AST Check | PASS | `35` migrations, `35` unique revisions, single head `20261104_01` |
| `python3 scripts/validate_repository_structure.py --fail-on-review` | FAIL | Only failure: platform-regenerated `bun.lock` |
| `pytest`, `ruff`, `flask db heads`, Ruby validator, Gradle | BLOCKED | Tools unavailable in container |
