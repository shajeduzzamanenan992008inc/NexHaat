# NexHaat — Deployment Runbook

- **Targets:** Azure Web Apps `nexhaat` and `nexhut` (`Production` slot), plus Android APK release pipeline
- **Workflows:** `/.github/workflows/main_nexhaat.yml`, `/.github/workflows/main_nexhut.yml`, `/.github/workflows/android-qa-release.yml`
- **WSGI Entry Point (`Procfile`):** `gunicorn --workers 2 --threads 4 --timeout 120 "run:app"`
- **Rule:** Never deploy directly from an unreviewed local machine or skip the `CI` gate.

## 1. Pre-Deployment Checklist (Required Owner/Operator Setup)
1. Confirm GitHub `Production` Environment exists with **required reviewers** enabled and branch protection restricting `main`.
2. Confirm repository secrets are configured in GitHub/Azure Key Vault (never committed):
   - Azure OIDC credentials for both `nexhaat` and `nexhut` (`AZUREAPPSERVICE_*` secrets referenced by workflows).
   - `SECRET_KEY` (random >= 32 chars), `DATABASE_URL` (PostgreSQL with `sslmode=require` or stronger), `SESSION_COOKIE_SECURE=true`, `PUBLIC_BASE_URL` (canonical HTTPS).
   - `ADMIN_EMAIL`, `TWO_FACTOR_ENCRYPTION_KEY`, `BREVO_API_KEY`, `MAIL_DEFAULT_SENDER`.
   - `SSLCOMMERZ_STORE_ID`, `SSLCOMMERZ_STORE_PASSWORD`, `SSLCOMMERZ_SANDBOX=false` (live only when approved).
   - `CATALOG_MEDIA_BUCKET`, `CATALOG_MEDIA_PUBLIC_BASE_URL`, `CATALOG_MEDIA_ENDPOINT_URL`, `CATALOG_VIRUS_SCANNER` (`clamdscan`).
   - `INVOICE_FONT_PATH` (Unicode font for Bangla/Latin invoices).
   - Optional: `TELEGRAM_*`, `SMS_*`, `AI_*`, `GEMINI_API_KEY` (server-side only).
3. Verify `python -m flask --app run.py production-check` reports zero blockers in the target environment.
4. Take and verify a database backup before applying any migrations (see `DISASTER_RECOVERY.md`).

## 2. Standard Release Sequence (Both `nexhaat` and `nexhut`)
1. Merge reviewed PR to `main` → wait for `CI` (`tests` across Python `3.11–3.14`, `lint`, `web-build`, `structure-validation`) and `CodeQL` / `Dependency Review` / `Config Validation` to pass.
2. `CI` packages the deployment artifact for `main` pushes after its Python, Node, and structure jobs pass. `main_nexhaat.yml` triggers automatically on `workflow_run` (`CI` completed with `success` on `main`), downloads the artifact for the exact `SOURCE_SHA` from that run (excluding `.git`, `.env*`, `*.pem`, `*.key`, `antenv/`), and pauses at the **`Production` Environment approval gate** without checking out source or rebuilding.
3. Reviewer approves deployment after confirming backup status and migration compatibility.
4. Post-deploy smoke verification:
   - `GET /api/v1/health` returns HTTP `200` (`{"success": true, "data": {"status": "ok"}}`).
   - Verify HTTPS redirect, login/CSRF endpoint (`GET /api/v1/auth/csrf`), catalog read (`GET /api/v1/products`), and no secret/stack-trace leakage in responses or logs.

## 3. Rollback Procedure
- If health checks or critical flows fail after deployment:
  1. Re-run `workflow_dispatch` on the previous known-good `main` commit (or swap back via Azure App Service deployment center).
  2. Do **not** run automatic destructive Alembic downgrades against populated tables (`20261031_01_banners.py` intentionally refuses automatic downgrade). Follow `DISASTER_RECOVERY.md` and `PHASE_29_OBSERVABILITY_RUNBOOK.md` if data rollback or incident triage is required.
  3. Confirm pre-launch resolution/review of `SEC-005` (`firestore.rules` `email_verified`), `SEC-006` (`backup.py` `PGPASSWORD`), and GitHub `bun.lock` removal.


---

## Phase 31–40 Deployment Gate Update (2026-12-23)
- Verify `bun.lock` is excluded from Git commits (`package-lock.json` is authoritative).
- Evaluate Node `24` upgrade in `ci.yml` / `android-qa-release.yml` (18 `@firebase/*` packages declare `>=24.12.0`).
- Enable GitHub Code Scanning before expecting `codeql.yml` to pass.
- Deploy updated `/firestore.rules` (Phase 32 `SEC-005`) via an authorized Firebase deployment window after emulator verification.
- Provide `NEXHAAT_KEYSTORE_*`, `NEXHAAT_RELEASE_BASE_URL`, and `NEXHAAT_MEDIA_BASE_URL` before running Android release builds.
