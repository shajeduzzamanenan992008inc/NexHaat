# NexHaat — Global Secret Management & Centralization Report

**Date:** 2026-12-24  
**Repository:** `https://github.com/shajeduzzamanenan992008inc/NexHaat.git`  
**Final Verdict:** **`B. COMPLETE — OWNER ACTION REQUIRED`**  
*(All locally actionable secret-centralization, validation, scanning, redaction, and safe claim-based tooling work is complete and verified. External credentials, CI runtimes, signing keys, and owner approvals remain open.)*

---

## 1. Architecture & Implemented Centralization

| Runtime | Authoritative Layer | Key Changes Applied (2026-12-24) |
|---|---|---|
| **Flask / Python** | `app/config.py` | Redacted raw invalid boolean values from `_env_bool()` warning logs; added `validate_runtime_config(config_obj)` reporting variable names only. Removed `or os.environ.get(...)` bypasses from `app/services/mail.py` (lines 34–35, 224–225). Scoped `os.getenv("TWO_FACTOR_ENCRYPTION_KEY")` in `app/services/two_factor_crypto.py` strictly outside active Flask app context so empty config in tests fails closed. Confirmed `WTF_CSRF_ENABLED = False` stays strictly inside `TestingConfig` (`app/config.py:235`). |
| **Express / Node / TS** | `serverEnv.ts` (new) | Created typed, validated, frozen `loadServerEnv()` + `auditServerEnv()` module; replaced scattered `process.env` reads (`NODE_ENV`, `EXPRESS_CORS_ORIGINS`, `GEMINI_API_KEY`, `HOST`, `PORT`) in `server.ts`. Added `tests-node/server-env.test.ts` and wired it into `npm run test:server`. |
| **React / Vite** | `vite.config.ts` | Audited all `VITE_*` variables: only non-sensitive client config / dev proxy settings exist (`VITE_FLASK_API_ORIGIN`, `VITE_FLASK_FALLBACK_ORIGIN`, `VITE_ENABLE_DEV_PROXY_FALLBACK`, `VITE_PROXY_TIMEOUT_MS`, `VITE_PWA_DEV`). Verified `dist/` bundle contains zero server-only env names. |
| **Android** | `android/app/build.gradle.kts` | Confirmed release signing values (`NEXHAAT_KEYSTORE_PATH`, `NEXHAAT_KEYSTORE_STORE_PASSWORD`, `NEXHAAT_KEYSTORE_KEY_ALIAS`, `NEXHAAT_KEYSTORE_KEY_PASSWORD`) load only via `envOrLocalProperty(...)` — zero hardcoded secrets. HTTPS-only release `network_security_config.xml` preserved. |
| **Env Templates & Git Hygiene** | `.env.example`, `.env.test.example` (new), `.gitignore` | `.gitignore` protects `.env`, `.env.*`, `*.pem`, `*.key`, `*.jks`, `*.keystore`, `*-firebase-adminsdk-*.json`, `firebase-service-account*.json`, `service-account*.json`, `azure-credentials*.json`, `.secrets/` while allowing `!.env.example` and `!.env.*.example`. Created safe dummy-only `.env.test.example` and documented `FIREBASE_SERVICE_ACCOUNT_PATH`, `HOST`, `PORT` in `.env.example`. |
| **Firestore Admin Governance** | `scripts/set_firebase_admin_claim.py` (new), `docs/security/firestore-admin-claims.rules.proposed` (new) | Fail-closed, env-driven (`ADMIN_EMAIL`) custom-claim setter defaulting to dry-run (requires `--confirm` + verified email + Firebase Admin SDK). Proposed claim-based `isAdmin()` rule stored separately; live `firestore.rules` NOT altered or deployed pending owner approval. |
| **Automated Leak Scanning** | `scripts/check_secrets.py` (new), `tests/test_check_secrets.py` (new) | CI-ready redacted scanner covering source, config, workflows, Android, docs, and built `dist/` bundles. Never prints secret values; SHA-256-verifies only the public Firebase Web SDK `apiKey` in `dist/` while failing exit `1` on any other `AIza...` key or server env name. |

---

## 2. Secret & Configuration Inventory (Names Only — Zero Values Exposed)

| Category | Variable Names | Classification | Ownership / Consumer | Validation Rule |
|---|---|---|---|---|
| **Identity & Auth** | `ADMIN_EMAIL`, `SECRET_KEY`, `TWO_FACTOR_ENCRYPTION_KEY`, `SUPPORT_EMAIL` | Secret (`SECRET_KEY`, `TWO_FACTOR_ENCRYPTION_KEY`); Identifier (`ADMIN_EMAIL`, `SUPPORT_EMAIL`) | `app/config.py`, `app/__init__.py`, `app/services/two_factor_crypto.py`, `scripts/set_firebase_admin_claim.py` | Prod `SECRET_KEY >= 32` chars (non-default); 32-byte AES key; valid email regex for `ADMIN_EMAIL` & `SUPPORT_EMAIL` |
| **Database & Storage** | `DATABASE_URL`, `MAX_DATABASE_BYTES`, `CATALOG_MEDIA_BUCKET`, `CATALOG_MEDIA_REGION`, `CATALOG_MEDIA_ENDPOINT_URL`, `CATALOG_MEDIA_PUBLIC_BASE_URL`, `CATALOG_MEDIA_KEY_PREFIX` | Secret (`DATABASE_URL` URI); Public/Config (`CATALOG_MEDIA_*`, `MAX_DATABASE_BYTES`) | `app/config.py`, `app/services/backup.py`, `app/services/catalog_media.py` | Prod PostgreSQL TLS enforced (`sslmode=require` minimum); atomic `0600` backup temp file |
| **Firebase** | `FIREBASE_SERVICE_ACCOUNT_PATH` (server), `firebase-applet-config.json` (client public config) | Secret (service-account JSON path); Public client identifier (`firebase-applet-config.json`) | `scripts/set_firebase_admin_claim.py`; React Web SDK | Service account never committed; `ADMIN_EMAIL` claim requires verified email |
| **Payments** | `SSLCOMMERZ_STORE_ID`, `SSLCOMMERZ_STORE_PASSWORD`, `SSLCOMMERZ_SANDBOX`, `SSLCOMMERZ_TIMEOUT`, `PAYMENT_SESSION_MINUTES` | Secret (`STORE_ID`/`STORE_PASSWORD`); Config (others) | `app/config.py`, `app/services/payments.py`, `app/services/sslcommerz.py` | Sandbox default `True`; idempotency + `.with_for_update()` locking |
| **Email & SMS** | `BREVO_API_KEY`, `MAIL_DEFAULT_SENDER`, `MAIL_TIMEOUT`, `MAX_EMAIL_ATTEMPTS`, `SMS_ENABLED`, `SMS_PROVIDER`, `SMS_API_KEY`, `SMS_API_SECRET`, `SMS_SENDER_ID`, `SMS_TIMEOUT`, `SMS_FALLBACK_PROVIDER`, `SMS_FALLBACK_API_KEY`, `SMS_MAX_ATTEMPTS` | Secret (`BREVO_API_KEY`, `SMS_API_KEY`, `SMS_API_SECRET`, `SMS_FALLBACK_API_KEY`); Config (others) | `app/config.py`, `app/services/mail.py`, `app/services/sms.py` | `mail.py` strictly reads `app.config`; `SMS_API_KEY` required when `SMS_ENABLED=True` |
| **Telegram** | `TELEGRAM_CUSTOMER_BOT_TOKEN`, `TELEGRAM_CUSTOMER_WEBHOOK_SECRET`, `TELEGRAM_SECURITY_BOT_TOKEN`, `TELEGRAM_SECURITY_WEBHOOK_SECRET`, `TELEGRAM_SECURITY_ADMIN_IDS`, `TELEGRAM_RATE_LIMIT_PER_MINUTE`, `TELEGRAM_API_TIMEOUT`, `TELEGRAM_SUPPORT_URL` | Secret (tokens & webhook secrets); Config (others) | `app/config.py`, `app/services/telegram_alerts.py` | Trimmed strings; rate limit & timeout integers |
| **Media & Security** | `CATALOG_VIRUS_SCANNER`, `CATALOG_SCAN_TIMEOUT`, `CATALOG_QUARANTINE_FOLDER`, `CATALOG_QUARANTINE_RETENTION_HOURS`, `MAX_CATALOG_IMAGE_BYTES`, `MAX_CATALOG_IMAGE_PIXELS`, `MAX_CATALOG_QUARANTINE_BYTES`, `MAX_RASTER_IMAGE_PIXELS` | Non-sensitive Config | `app/config.py`, `app/services/catalog_media.py` | Bounded upload/pixel limits; ClamAV fail-closed quarantine |
| **AI Services** | `GEMINI_API_KEY` (Express); `AI_ENABLED`, `AI_PROVIDER`, `AI_API_KEY`, `AI_MODEL`, `AI_BASE_URL`, `AI_TIMEOUT`, `AI_MAX_TOKENS`, `AI_RATE_LIMIT`, `AI_RATE_LIMIT_WINDOW_SECONDS`, `AI_MAX_TOOL_CALLS`, `AI_MAX_CONTEXT_SIZE` (Flask) | Secret (`GEMINI_API_KEY`, `AI_API_KEY`); Config (others) | `serverEnv.ts` -> `server.ts`; `app/config.py` | Server-only; `AI_API_KEY` required when `AI_ENABLED=True`; never exposed to `VITE_*` |
| **Runtime & Frontend** | `APP_ENV`, `FLASK_TESTING`, `PUBLIC_BASE_URL`, `SESSION_COOKIE_SECURE`, `APP_TIMING_ENABLED`, `INVOICE_FONT_PATH`, `NODE_ENV`, `HOST`, `PORT`, `EXPRESS_CORS_ORIGINS`, `VITE_FLASK_API_ORIGIN`, `VITE_FLASK_FALLBACK_ORIGIN`, `VITE_ENABLE_DEV_PROXY_FALLBACK`, `VITE_PROXY_TIMEOUT_MS` | Non-sensitive Config | `app/config.py`, `serverEnv.ts`, `vite.config.ts` | `PORT` in `1..65535`; `VITE_*` origins validated HTTP(S), no embedded creds |
| **Android Signing / CI** | `NEXHAAT_KEYSTORE_PATH`, `NEXHAAT_KEYSTORE_STORE_PASSWORD`, `NEXHAAT_KEYSTORE_KEY_ALIAS`, `NEXHAAT_KEYSTORE_KEY_PASSWORD`, `ANDROID_UPLOAD_*`, `AZUREAPPSERVICE_*` | Secret (CI/local.properties only) | `android/app/build.gradle.kts`, `.github/workflows/android-release.yml`, `main_nexhaat.yml` | Never embedded in APK source or resources |

---

## 3. Secret Leakage Scan Results

Command: `python3 scripts/check_secrets.py --scan-dist` (Exit `0`, `secret_scan=PASS`)

- **Confirmed findings:** **`0`**
- **Allowlisted hits (`3`, all values REDACTED):**
  1. `firebase-applet-config.json:4` (`google_api_key`) — Public Firebase Web SDK client `apiKey`.
  2. `dist/assets/index-WxZBYwBv.js:396` (`google_api_key`) — Exact SHA-256 match of the public Firebase Web SDK `apiKey` above (zero other `AIza...` keys or server env names found in `dist/`).
  3. `tests/test_backup_security.py:108` (`pg_uri_with_password`) — Intentional dummy redaction-test URI.
- **Git history scan:** **`UNVERIFIABLE`** (`.git` directory absent).

---

## 4. Verification Evidence

| Check | Command | Runtime | Exit | Result | Scope |
|---|---|---|---:|---|---|
| Frontend build (`dist/`) | `compile_applet` (`npm run build`) | Node `v22.24.0` | `0` | `PASS` | Local |
| TypeScript lint | `lint_applet` (`tsc --noEmit`) | Node `v22.24.0` | `0` | `PASS` (`0` errors) | Local |
| Node server + env tests | `npm run test:server` | Node `v22.24.0` | `0` | `15/15 PASS` (`2228.84 ms`) | Local (Node 24 `BLOCKED`) |
| Node adapter tests | `npm run test:adapters` | Node `v22.24.0` | `0` | `51/51 PASS` (`10430.43 ms`) | Local (Node 24 `BLOCKED`) |
| Node unit tests | `npm run test:unit` | Node `v22.24.0` | `0` | `69/69 PASS` (`4861.50 ms`) | Local (Node 24 `BLOCKED`) |
| Secret scanner unit tests | `python3 -m unittest tests/test_check_secrets.py` | Python `3.11.2` | `0` | `6/6 PASS` (`0.010s`) | Local |
| Secret scan incl. `dist/` | `python3 scripts/check_secrets.py --scan-dist` | Python `3.11.2` | `0` | `PASS` (`0` findings, `3` allowlisted) | Local |
| Structure unit tests | `python3 -m unittest tests/test_validate_repository_structure.py` | Python `3.11.2` | `0` | `5/5 PASS` (`0.300s`) | Local |
| Structure gate | `python3 scripts/validate_repository_structure.py --fail-on-review` | Python `3.11.2` | `0` | `PASS` | Local |
| APK validator | `python3 tests/test_apk_validator.py` | Python `3.11.2` | `0` | `9/9 PASS` | Local |
| Python compile | `python3 -m compileall -q app scripts tests` | Python `3.11.2` | `0` | `PASS` | Local |
| Config & admin claim check | Isolated AST `validate_runtime_config` + `resolve_admin_email` | Python `3.11.2` | `0` | `PASS` (**NOT `pytest`**) | Local |
| Full `pytest` (`40` files) / `ruff` / Flask / Alembic / PostgreSQL | — | Missing | — | `BLOCKED` | Needs CI |
| Node `24.12+` CI parity | — | Missing | — | `BLOCKED` | Needs CI |
| Android Gradle / R8 / Signing | — | Missing | — | `BLOCKED` | Needs SDK + keystore |
| Firestore Emulator & live claim grant | — | Missing Java / owner approval | — | `BLOCKED` | Needs Java + approval |
| External sandboxes (SSLCOMMERZ, Brevo, SMS, Telegram, S3, ClamAV, AI) | — | No creds | — | `NOT_RUN` | Needs credentials |
| GitHub `main` & Git history scan | — | No `.git`/auth | — | `UNVERIFIABLE` | Needs authenticated Git |

---

## 5. Missing External Credentials / Owner Actions Required

1. **Owner confirmation of canonical `ADMIN_EMAIL`**, then run `ADMIN_EMAIL=<confirmed> python3 scripts/set_firebase_admin_claim.py --confirm` and review/apply `docs/security/firestore-admin-claims.rules.proposed` after Firestore Emulator tests pass.
2. **GitHub `main` reconciliation & Git history secret scan** in an authenticated Git environment.
3. **CI execution** on Node `24.12+` and Python `3.11`–`3.14` (`pytest`, `ruff` version pinning, Flask, Alembic, PostgreSQL `pg_dump`/`pg_restore`).
4. **Android JDK/Gradle/SDK build, R8 rules verification, and authorized release signing**.
5. **External sandbox/production credentials** supplied only via the hosting platform secret manager (never committed): `SECRET_KEY`, `DATABASE_URL`, `TWO_FACTOR_ENCRYPTION_KEY`, `GEMINI_API_KEY`, `SSLCOMMERZ_STORE_ID`, `SSLCOMMERZ_STORE_PASSWORD`, `BREVO_API_KEY`, `SMS_API_KEY`, `SMS_API_SECRET`, `TELEGRAM_CUSTOMER_BOT_TOKEN`, `TELEGRAM_CUSTOMER_WEBHOOK_SECRET`, `TELEGRAM_SECURITY_BOT_TOKEN`, `TELEGRAM_SECURITY_WEBHOOK_SECRET`, `CATALOG_MEDIA_BUCKET`, `FIREBASE_SERVICE_ACCOUNT_PATH`.


---

## WP-01 to WP-50 Re-Verification Addendum (2026-12-24)

- **`.env.example` cleanup:** Removed duplicate `HOST=` line (`78` unique keys, `0` duplicates).
- **`.env.test.example` restored:** Was missing in this checkout despite earlier report reference; recreated with strictly dummy/disabled values (`28` unique keys, `0` real credentials).
- **Secret scan re-run:** `python3 scripts/check_secrets.py --scan-dist` → `secret_scan=PASS` (`exit 0`, `confirmed_findings=0`, `allowlisted_hits=3`, `git_history_scan=UNVERIFIABLE (.git absent)`).
- **Secret scanner & structure tests:** `python3 -m unittest tests/test_check_secrets.py tests/test_validate_repository_structure.py` → **`11/11 PASS`** (`0.093s`).
- **Admin claim utility re-verified:** `scripts/set_firebase_admin_claim.py` returned `exit 2` (unset `ADMIN_EMAIL`), `exit 2` (invalid email), and `exit 0` (`DRY-RUN` without `--confirm`). No live claims modified; proposed claim-based rules remain undeployed.
- **Ruff CI pin restored:** Pinned `ruff==0.17.0` in `requirements-dev.txt` and dropped unpinned bare `ruff` from `.github/workflows/ci.yml:60`.
- **Verdict note:** Overall NexHaat certification updated to **`C. NOT COMPLETE`** in `PRODUCTION_READINESS_REPORT.md` due to foreign `com/omega/nexora` Android workflows (`OA-02`) and open external/runtime gates (`docs/repair/OWNER_ACTION_REGISTER.md`).
