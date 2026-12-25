# NexHaat — Known Issues Register

- **Last Updated:** `2026-12-23`
- **Note:** Revalidated against actual source tree in Phase 01–03. Every resolved/revalidated item retains its history and verification evidence.

## Resolved / Revalidated Issues

| Issue ID | Previous Severity | Status | Summary & Evidence |
|---|---|---|---|
| `CI-001` | `P0` | **FIXED** | Generated `/package-lock.json` via isolated npm resolve (`735` packages, `0` missing `resolved`/`integrity`) and deleted competing `/bun.lock`. Verified: `python3 scripts/validate_repository_structure.py --fail-on-review` → `repository_structure=PASS`. |
| `CI-002` | `P0` | **NOT A DEFECT (REVALIDATED)** | `android-qa-release.yml:182–195` passes `bash -n` (exit `0`) once YAML strips the 10-space block scalar indentation. `python3 tests/test_apk_validator.py` passes `9/9`. No edit made. |
| `CI-003` | `P0` | **FIXED (CODE)** | Both `main_nexhaat.yml` and `main_nexhut.yml` now require successful `CI` `workflow_run` (or `workflow_dispatch` on `main` with `confirm_production_deploy: true`), exact `SOURCE_SHA`, `environment: Production`, `concurrency` (`cancel-in-progress: false`), `timeout-minutes`, least-privilege permissions, dotenv/key excludes, preserved OIDC secrets, and 40-char SHA action pins. Pending live GitHub run & Environment reviewer setup. |
| `CI-004` | `P0/P1` | **FIXED (CODE)** | Pinned `actions/dependency-review-action@a1d282b36b6f3519aa1f3fc636f609c47dddb294 # v5.0.0`, `actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2`, `actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333 # v8.0.2`, `azure/login@7184910d9eb2b1c5e48f7073824a90609bb9b6d6 # v2.3.1`, and `azure/webapps-deploy@02a81bead70021f5284939794bcec79c271ab383 # v3.0.8`. Policy check: **8/8 active workflows OK**. Re-verify SHAs against GitHub API on push. |
| `BE-001` | `P2` | **NOT A DEFECT (REVALIDATED)** | `app/services/review.py` (`production_readiness` launch check) and `app/services/reviews.py` (product reviews service) are distinct, intentional modules. Both preserved. |
| `SEC-FIX-001` | `P2` | **FIXED** | Added `response.once('close', release);` in `/serverSecurity.ts:112` so aborted requests free concurrency limit slots immediately. Verified: `58/58` Node tests pass. |

## Active Open / Blocked Issues

| Issue ID | Severity | Component | Exact File Path(s) | Root Cause & Current Status | Remaining Risk |
|---|---|---|---|---|---|
| `CI-005` | `P1` | `.github/` kit drift | `/.github/project-profile.json` (fixed), `/.github/PRODUCT-SALES-PAGE.md` (deleted), `/.github/KIT-METADATA.json`, `/.github/copilot-instructions.md`, `/.github/README-github.md`, `/.github/licensing/COMMERCIAL-LICENSE-TEMPLATE.md` | **PARTIALLY FIXED:** populated `project-profile.json` for NexHaat and removed unreferenced `PRODUCT-SALES-PAGE.md`. Remaining kit files are cross-referenced internally; kept pending owner approval to prune or keep. Ruby validator `NOT RUN`. | Generic text in `.github/copilot-instructions.md` and unverified Ruby validation until run on GitHub/Ruby host. |
| `CI-006` | `P2` | Python version skew | `/.github/workflows/ci.yml`, `/runtime.txt`, `/main_nexhaat.yml`, `/main_nexhut.yml` | **OPEN:** `runtime.txt` and Azure deploy workflows target Python `3.14`; CI tests `3.11–3.14`; container has `3.11.2`. | Python 3.14-only runtime issues not caught locally. |
| `CI-007` | `P2` | Node engine warning | `/package.json`, `/package-lock.json`, `/.github/workflows/ci.yml` | **OPEN (NEW):** `@firebase/*` packages declare `engines.node >= 24.12.0` while container (`v22.24.0`) and `ci.yml` (`"22"`) use Node 22. | `EBADENGINE` warnings and potential future incompatibility on Node 22. |
| `DB-001` | `P1` | Alembic migration | `/migrations/versions/20261031_01_banners.py` (lines `142–175`, `191–220`) | **OPEN (owner approval required):** Duplicate `_check_column_type_legacy_sqlite` definition; line `191` shadows line `142` with a narrower type set (`BOOLEAN`/`DATETIME` only, dropping `BOOL`/`TIMESTAMP`). Likely Ruff `F811` failure. Left untouched per applied-migration policy. | Ruff lint failure and stricter legacy SQLite type check. |
| `DB-002` | `P2` | Alembic migration docstring | `/migrations/versions/20261031_01_banners.py` (lines `4`, `28`) | **OPEN:** Docstring says `Revises: 20261012_03`; `down_revision` is `"20261012_04"`. AST graph confirms single head `20261104_01`. | Audit confusion only. |
| `BE-002` | `P1` | APK artifacts & release config | `/APK/status.json`, `/public/downloads/metadata.json`, `/android/app/build.gradle.kts` (line `71`) | **BLOCKED (JDK/SDK/signing):** Metadata claims `APK/NexHaat.apk` and `/downloads/nexhaat.apk` exist (`VERIFIED_TESTING`, debug-signed), but neither binary is present here. Release URL defaults to `https://RELEASE_BASE_URL_REPLACE_ME/`; `productionSigningConfigured: false`. | Cannot build or serve release APK from this checkout. |
| `BE-003` | `P2` | Reviews abuse report logic | `/app/services/reviews.py` (lines `169–176`) | **FIXED:** Returned `existing` immediately after reopening and committing a closed/dismissed `ReviewReport` instead of falling through to `raise ReviewError("You already reported this review.")`. Open duplicate reports still raise `ReviewError`. | Verified by `compileall`; runtime `pytest` (`test_review_trust.py`) still `NOT RUN` (`ENV-001`). |
| `API-001` | `P2` | Wishlist API validation | `/app/api/routes/wishlist.py` (line `38`) | **FIXED:** Added `isinstance(product_id, bool)` check rejecting booleans coerced to `0`/`1`, matching `commerce.py`. | Verified by `compileall`; runtime `pytest` still `NOT RUN` (`ENV-001`). |
| `API-002` | `P1` | Support tickets API parity | `/app/api/routes/support.py`, `/app/api/__init__.py`, `/tests/test_support_api.py`, `/serverMarketplace.ts` | **HARDENED (CODE):** Added validated pagination (`page`, `limit <= 100`), 60s duplicate-submit idempotency (with UTC normalization), `SQLAlchemyError` rollback w/ safe `500`, Express parity (pagination/category/dedup), and expanded tests. | `compileall` + Node `67/67` PASS; runtime `pytest` (`tests/test_support_api.py`) remains `BLOCKED` (`ENV-001`). |
| `BE-004` | `P2` | Support reply notification ordering | `/app/routes/support.py` (lines `93–100`) | **FIXED:** Moved `notify()` after `db.session.commit()` so a notification failure cannot roll back the staff reply (because `notify()` commits/rolls back internally). | `compileall` PASS; runtime `pytest` `BLOCKED` (`ENV-001`). |
| `BE-005` | `P2` | Commerce API boolean/int guards | `/app/api/routes/commerce.py` (lines `113`, `525`) | **FIXED:** Rejected `bool` / non-int `variant_id` (preventing Python `True == 1` variant match) and `bool` / non-int `stock_quantity`. | `compileall` PASS; runtime `pytest` `BLOCKED` (`ENV-001`). |
| `SEC-001` | `P2` | Dev-build npm deps | `/package-lock.json` (`vite-plugin-pwa`) | **OPEN:** `npm audit --audit-level=moderate` reports 4 moderate transitive vulnerabilities (`glob`, `minimatch`) via `vite-plugin-pwa` -> `workbox-build`. Breaking downgrade suggested — do not blindly downgrade. | Build-time tooling risk only; no critical/high findings. |
| `SEC-002` | `P2` | Express rate limit | `/serverSecurity.ts` (line `55`) | **OPEN:** In-memory `Map` rate-limit buckets are single-instance only. | Shared rate-limit state needed if horizontally scaled. |
| `SEC-004` | `P2` | Client auth validation | `/src/lib/authValidation.ts` (lines `86`, `186–187`) | **FIXED:** Aligned client signup password minimum length and strength threshold from `6` to `8` characters to match Flask `MIN_PASSWORD_LENGTH` (`8` dev/test, `12` prod) and Express (`8`). | Verified: `src/lib/authValidation.test.ts` + `priceAlerts.test.ts` (included in `67/67` PASS) and `tsc --noEmit` PASS. |
| `SEC-005` | `P1/P2` | Firestore admin rule | `/firestore.rules` (lines `17–21`) | **OPEN (NEW):** `isAdmin()` checks `request.auth.token.email == 'enan992008microsoft.mail@gmail.com'` without verifying `request.auth.token.email_verified == true`. | Verify & deploy updated rule before production Firebase reliance. |
| `SEC-006` | `P2` | PostgreSQL backup CLI arg | `/app/services/backup.py` (lines `125–148`) | **OPEN (NEW):** `_pg_backup` / `_pg_restore` pass DB URL (with password) as CLI argument to `pg_dump`/`psql`. | Credentials visible in `/proc/<pid>/cmdline` on multi-tenant hosts; prefer `PGPASSWORD` env or `.pgpass`. |
| `INT-001` | `P1` | Dual-runtime integration | `/serverMarketplace.ts`, `/src/pages/SellerPortalPage.tsx`, `/src/pages/AdminPortalPage.tsx`, `/src/pages/RiderPortalPage.tsx` | **PARTIAL:** Local Express parity verified (`67/67` Node tests); production Flask-to-React portal wiring remains unverified here. AI Studio preview regenerates `/bun.lock` during platform builds — remove permanently on GitHub branch. | In-memory Express state does not prove PostgreSQL durability or live Flask portal parity. |
| `ENV-001` | `P1` | Container tooling | Workspace environment | **BLOCKED:** Missing `.git`, `python` alias, `pytest`, `ruff`, `ruby`, `java`/Android SDK, PostgreSQL, ClamAV, and live external credentials. | Backend/DB/Android/live-provider checks remain `NOT RUN`. |
| `HYG-001` | `P2` | Historical stray files | `/pytest_results.txt`, `/build-log.txt`, `/freebuff_final_report.md`, `/android/app/build.gradle.disabled`, `/android/app/build.gradle.kapt-debug-backup`, `/android/app/local.properties.debug` | **OPEN:** Preserved untouched pending explicit owner cleanup approval. | Repo clutter / local path (`C:\Users\...`) in `pytest_results.txt`. |


---

## Phase 31–40 Status Changes (2026-12-23)
- **`SEC-005` (Firestore `isAdmin()`):** **FIXED IN SOURCE / DEPLOY PENDING** (`firestore.rules` requires `email_verified == true` + profile escalation guards).
- **`SEC-006` (`backup.py` CLI password exposure):** **FIXED IN SOURCE / PYTEST & PG VERIFICATION PENDING** (`app/services/backup.py`, `tests/test_backup_security.py`).
- **`BE-002` (Misleading APK metadata):** **FIXED** (`APK/status.json`, `APK/latest.json`, `public/downloads/metadata.json` reflect absent binary and unconfigured signing).
- **`INT-001` (React portal wiring):** **PARTIALLY CLOSED** — Seller & Admin wired to authoritative Flask `/api/v1` routes; Rider remains server-rendered at `/rider/dashboard` (no `/api/v1/rider/*` JSON API exists).
- **`CI-003` (`.github/project-profile.json` schema):** **FIXED** (`9` structured check objects validated by `run_project_checks.py`).
- **`SEC-008` (NEW — Node runtime alignment):** **OPEN (ADVISORY)** — 18 `@firebase/*` packages require Node `>=24.12.0` vs CI `node-version: "22"`.
- **`DB-001`/`DB-002` (`20261031_01_banners.py`):** **UNTOUCHED** pending owner approval (dead duplicate helper & docstring mismatch).
- **Platform artifact:** `/bun.lock` regenerated by preview container causes `validate_repository_structure.py --fail-on-review` failure locally only.


---

## Phases 41–50 New / Updated Known Issues (2026-12-23)

- **TEST-001 (FIXED IN SOURCE — Phase 45):** `tests/test_backup_security.py` interpolated unencoded `PG_SECRET = "s3cr3t!P@ss%2026"` into `PG_URI`, which would break SQLAlchemy `make_url()` round-trip in CI `pytest`. Fixed via `urllib.parse.quote(PG_SECRET, safe='')`.
- **CI-003 (OPEN — OWNER ACTION):** 18 `@firebase/*` packages in `package-lock.json` declare `engines.node >=24.12.0`, while `ci.yml` and `android-qa-release.yml` use `node-version: "22"` and `@types/node` is `^22.13.4`.
- **CI-004 (OPEN — LOW):** `package.json` `"test"` runs only `tests-node/server-security.test.ts`; CI `npm run test --if-present` skips the other `tests-node/*` and 13 `src/lib/*.test.ts` suites.
- **PY-001 (OPEN — LOW):** `runtime.txt` declares `python-3.14` while `pyproject.toml` declares `requires-python = ">=3.11,<4.0"` / `target-version = "py311"`.
- **DB-002 (OPEN — READ-ONLY):** `migrations/versions/20261031_01_banners.py` contains shadowed duplicate `_check_column_type_legacy_sqlite` at lines `[142, 191]` (line 118/120 calls execute line 191; Ruff `F811` risk) and docstring mismatch (`20261012_03` vs `down_revision = "20261012_04"`). Untouched pending owner approval & migration history check.
- **AND-002 (OPEN — MEDIUM):** `android/app/build.gradle.kts:115` sets `isMinifyEnabled = false` on release builds with default empty `proguard-rules.pro`.
- **SEC-007 (OPEN — LOW / DEFENSE-IN-DEPTH):** `/firestore.rules` `users/{userId}` does not restrict extra keys via `hasOnly(...)` or enforce string-length bounds on optional profile fields; `SEC-005` remains undeployed.
- **REPO-001 (OPEN — ENV):** Platform-regenerated `/bun.lock` is not in `.gitignore` and is the sole cause of `validate_repository_structure.py --fail-on-review` exiting `1`.


## Follow-Up Completion Addendum (2026-12-23)

- **CI-004 (FIXED):** Expanded `package.json` `"test"` to run `test:server` (12) + `test:adapters` (51) + `test:unit` (65) = **128 passed, 0 failed** (`EXIT_NPM_TEST=0`).
- **SEC-007 (FIXED IN SOURCE — NOT DEPLOYED):** Added `isValidUserProfile(data, userId)` in `/firestore.rules` with `hasOnly(['userId', 'name', 'email', 'role', 'isPrime', 'createdAt'])` and type/length bounds matching `src/context/AppContext.tsx:295-312`.
- **REPO-001 (MITIGATED IN `.gitignore`):** Added `bun.lock` to `/.gitignore` so npm + `package-lock.json` stays canonical in Git. (Structure validator still notes `/bun.lock` on disk while present in this preview container.)
- **PY-001 (CLOSED — INTENTIONAL):** `SETUP.md:3` explicitly documents that `pyproject.toml` supports Python `>=3.11,<4.0`, CI tests `3.11–3.14`, and Azure production deploys `runtime.txt` (`python-3.14`).
- **External session deletions restored:** Restored `.github/workflows/ci.yml`, `.github/workflows/android-qa-release.yml`, `.github/workflows/main_nexhut.yml`, `APK/status.json`, `APK/latest.json`, and `APK/checksums.txt` (`WORKFLOWS=8 ISSUES=0`, `JSON=5/5 PASS`).

## Phases 51–60 Addendum (2026-12-23)

- **TEST-001 (FIXED):** `src/services/apkDownloadService.test.ts` (4 tests) was omitted from `package.json` `test:unit`; added so `npm test` executes all **20/20** Node test files (**132 passed, 0 failed**, exit `0`).
- **SEC-008 (HARDENED IN SOURCE — NOT DEPLOYED):** Added `keys().hasAll(['userId', 'name', 'email', 'role'])` to `users/{userId}` `allow create` in `firestore.rules` (owner must confirm admin email on line 20, run Emulator tests, and deploy).
- **TEST-002 (ADDED — PYTEST BLOCKED):** Added 4 regression tests to `tests/test_backup_security.py` (total 9 functions; syntax verified via `py_compile`; `pytest` not installed in container).
- **SNAP-001 (OPEN — HIGH):** Current workspace snapshot is missing `.github/workflows/ci.yml`, `.github/workflows/android-qa-release.yml`, `.github/workflows/main_nexhut.yml`, `APK/`, and `package-lock.json` despite prior execution logs claiming restoration. Reconcile in an authenticated Git clone.
- **NODE-001 (OPEN — MEDIUM):** **17** `@firebase/*` packages declare `engines.node >=24.12.0` while container runs `v22.24.0` and `@types/node` is `^22.13.4` (Android workflows already declare `NODE_VERSION: "24"`).
- **AUTH-001 (OPEN — BLOCKED):** Remote GitHub Actions logs (`51526987149`, `51526987106`, `51526987247`, `51526987191`) and remote `main` HEAD cannot be inspected without GitHub authentication (`HTTP 404`).


---

## Phase 61–70 Known Issues Addendum

| ID | Issue | Status | Required Action |
|---|---|---|---|
| KI-61-01 | `.git` absent and `gh` CLI missing; unauthenticated GitHub API returns `HTTP 404` for `main` | `OPEN / UNVERIFIABLE` | Reconcile in an authenticated Git clone |
| KI-63-01 | `.github/workflows/android-qa-release.yml`, `.github/workflows/main_nexhut.yml`, and `APK/` missing from snapshot | `OPEN / BLOCKED` | Recover from authenticated canonical history or confirm owner disposition; never fabricate |
| KI-64-01 | Container Node `v22.24.0` is below `engines.node >=24.12.0` required by 17 `@firebase/*` packages (`@types/node` `^22.13.4`) | `OPEN (ENV)` | Run CI/release builds on Node `24.12+` (workflows already pin `NODE_VERSION: "24"`) |
| KI-64-02 | Container-generated `bun.lock` triggers sole failure in `validate_repository_structure.py --fail-on-review` | `OPEN (ENV)` | Already in `.gitignore:61`; ensure never committed to remote `main` |
| KI-65-01 | Missing Python/Ruby/PG/Java/Android toolchains (`pytest`, `ruff`, `flask`, `pip`, `ruby`, `pg_dump`, `psql`, Java, Gradle, Android SDK) | `OPEN / BLOCKED` | Execute full matrix in CI or provisioned dev environment |
| KI-65-02 | Duplicate `def _check_column_type_legacy_sqlite` in `migrations/versions/20261031_01_banners.py` (lines 142, 191) | `ACCEPTED / READ-ONLY` | Do not edit applied migration |
| KI-66-01 | `firestore.rules` admin email (`enan992008microsoft.mail@gmail.com`) unconfirmed against active operator account; rules not deployed | `OWNER ACTION REQUIRED` | Owner must confirm exact verified email before authorized deployment |
| KI-67-01 | Remote GitHub Actions run logs (`51526987149`, `51526987106`, `51526987247`, `51526987191`) & CodeQL enablement inaccessible | `OPEN / UNVERIFIABLE` | Inspect via authenticated GitHub access |
| KI-69-01 | Non-fatal Vite chunk-size warning (>500 kB) during `npm run build` | `LOW / ADVISORY` | Optional future code-splitting optimization outside stabilization phase |


---

## Phase 71–80 Known Issues Addendum

| ID | Issue | Status | Required Action |
|---|---|---|---|
| KI-71-01 | `AUTHENTICATION_REQUIRED` — `.git`, `gh`, SSH/GH config absent; remote `main` HEAD SHA `UNVERIFIABLE` | `OPEN / BLOCKED` | Reconcile in authenticated clone |
| KI-73-01 | No Node `24.12+` binary or manager in container (`v22.24.0` / `v22.23.5`); `18` lockfile entries require `>=24.12.0` | `OPEN (ENV)` | Run CI/local builds on Node `24.12+` |
| KI-74-01 | Deprecation warnings during `npm ci`: `node-domexception@1.0.0`, `glob@11.1.0` | `LOW / ADVISORY` | Track transitive updates via Dependabot |
| KI-75-01 | Python `venv` lacks `ensurepip`/`pip`; `ruff` is not declared in `requirements-dev.txt` | `OPEN / BLOCKED` | Run in full Python `3.11–3.14` dev/CI environment |
| KI-77-01 | `android-qa-release.yml`, `main_nexhut.yml`, and `APK/` absent; `android/app/` contains legacy `.disabled` / `.kapt-debug-backup` files | `OPEN / UNVERIFIABLE` | Recover/confirm disposition from canonical Git history |
| KI-78-01 | No standalone Brevo test filename found in `tests/`; live sandbox/production verification absent for all 8 external integrations | `OPEN / NOT RUN` | Test approved sandboxes with explicit owner authorization |
| KI-78-02 | `firestore.rules` line 20 admin email (`enan992008microsoft.mail@gmail.com`) awaits owner confirmation before deployment | `OWNER ACTION REQUIRED` | Confirm exact verified admin email |
| KI-79-01 | Vite build chunks >500 kB (`vendor-firebase` `717.90 kB`, `vendor-charts` `841.25 kB`) | `LOW / ADVISORY` | Optional future code splitting |


---

## Phase 81–90 Known Issues Addendum (2026-12-24)

- **Resolved:** `validate_repository_structure.py --fail-on-review` no longer fails on untracked `.gitignore`-ignored `bun.lock` (tracked/negated/unignored lockfiles still fail; `.git` absence reported explicitly).
- **Open Blockers:** (1) No `.git` / GitHub auth; (2) Container Node `v22.24.0` vs `>=24.12.0` (`18` `@firebase/*` entries); (3) Python lacks `ensurepip`/`pip`/backend packages; (4) `requirements-dev.txt` omits `ruff` and `runtime.txt`/`main_nexhaat.yml` (`3.14`) differ from `ci.yml` (`3.11`); (5) `firestore.rules` `isAdmin()` email (`enan992008microsoft.mail@gmail.com`) vs session email (`shajeduzzamanenan992008@gmail.com`); (6) `_pg_backup` partial-file cleanup on non-zero `pg_dump` exit (awaiting pytest-capable env); (7) Missing live credentials & `APK/`/signing keystore; (8) `main_nexhut.yml` & `LICENSE-1` absent locally.


---

## Phase 91–100 Known Issues Addendum (2026-12-24)

- **Resolved:** `_pg_backup` in `app/services/backup.py` now cleans up newly created partial files on `pg_dump` failure/`OSError` without deleting pre-existing backups (pytest execution still `BLOCKED` locally; isolated stdlib check `5/5` pass).
- **Resolved (documentation accuracy):** `ci.yml` already runs Python `3.11`–`3.14` matrix; Python test file count corrected to `40`.
- **New Observation:** Android release build sets `isMinifyEnabled = false` and `allowBackup="true"`; review prior to Play Store release. `ci.yml` line 60 installs unpinned `ruff` (pin in `requirements-dev.txt` when pip is available).
- **Open Blockers:** Canonical GitHub `main` (`UNVERIFIABLE`), Node 24 runtime, Python `pip`/`pytest`/`ruff`/`flask db heads`, Firestore admin email `OWNER_CONFIRMATION_REQUIRED` & missing Java for emulator, missing live credentials & Android SDK/keystore/APK, `main_nexhut.yml` & `LICENSE-1` remote status.


---

## Phase 101–110 Known Issues Addendum (2026-12-24)

- **Resolved:** Removed dev-only cleartext HTTP exception block from `android/app/src/main/res/xml/network_security_config.xml` (debug builds keep cleartext via `src/debug/res/xml/network_security_config.xml`).
- **Confirmed Open:** `firebase.json` missing locally; `android/app/proguard-rules.pro` is empty (required before enabling `isMinifyEnabled = true`); in-place `_pg_backup` overwrite could be upgraded to sibling temp-file + `os.replace` once `pytest` runs in CI; canonical GitHub `main`, Node 24, Python `pip`/`pytest`/`ruff`/`flask db heads`, Firestore admin email confirmation & Java emulator, live credentials, and Android SDK/keystore/APK remain open.


---

## Phase 111–120 Addendum (2026-12-24)

- **Closed Locally (Code-Level):**
  - Partial/non-atomic PostgreSQL backup overwrite risk & concurrent temp-file collision in `app/services/backup.py` — resolved via unique `0600` sibling `tempfile.mkstemp` + empty-output guard + `os.replace()` + own-temp cleanup (awaiting CI `pytest` + live `pg_dump` confirmation).
- **Still Open:**
  1. `UNVERIFIABLE`: Canonical GitHub `main` reconciliation (no `.git`/auth, HTTP `404`).
  2. `BLOCKED`: Node `24.12+` execution parity (local `v22.24.0` vs `19` Node-24 lockfile entries).
  3. `BLOCKED`: Python backend dependencies, `pytest` (`40` files), `ruff`, Flask, Alembic, live `pg_dump`/`pg_restore`.
  4. `SIGNING_BLOCKED`: Android Gradle build, empty `proguard-rules.pro` (`isMinifyEnabled = false`), missing signed APK & `release-metadata.json`.
  5. `BLOCKED` / `OWNER_CONFIRMATION_REQUIRED`: Firestore Emulator (Java + `firebase.json` absent) and admin email mismatch (`enan992008microsoft.mail@gmail.com` vs `shajeduzzamanenan992008@gmail.com`).
  6. `CREDENTIALS_UNAVAILABLE`: All live/sandbox third-party integrations (SSLCOMMERZ, Brevo, SMS, Telegram, S3/ClamAV, AI).
  7. Low-risk CI polish: `ruff` installed unpinned in `.github/workflows/ci.yml` and omitted from `requirements-dev.txt`.
  8. Minor Android hardening note: `backup_rules.xml` & `data_extraction_rules.xml` exclude `device.xml` and `nexhaat_biometric_prefs.xml` while keeping `<include domain="sharedpref" path="."/>`; confirm no sensitive data lives in other sharedprefs during runtime testing.


---

## Phase 121–170 Addendum (2026-12-24)

- **New Observed Issues (Direct Evidence):**
  - `npm audit` (`4` moderate, build-time/transitive): `glob` `9.0.0–13.0.7` (`GHSA-3g3m-2fjr-6pw4`) and `minimatch` `7.0.0–11.0.7` (`GHSA-g3hv-75wg-m249`, `GHSA-c859-jr93-m5j4`) via `vite-plugin-pwa -> workbox-build`. Auto-fix requires breaking downgrade (`vite-plugin-pwa@1.1.0`); deferred pending upstream patch.
  - `app/config.py` sets `WTF_CSRF_ENABLED = False` while `app/__init__.py` calls `csrf.init_app(app)`; verify exact CSRF enforcement dynamically across cookie-authenticated API and Jinja routes once `pytest` runs in CI.
  - Pre-existing historical doc numbering gap: `PHASE_1..18` absent as standalone files; `PHASE_29` has 3 companion files and `PHASE_38` has 2.
  - `serverSecurity.ts` rate-limit/concurrency state uses process-local `new Map` (single-instance limitation; needs shared store for multi-instance production).
- **Continuing Open Production Blockers:** GitHub `main` (`UNVERIFIABLE`), Node `24.12+` (`BLOCKED`), Python `3.11`–`3.14` `pytest`/Flask/Alembic/live PostgreSQL (`BLOCKED`), `ruff` pinning gap, Android Gradle/R8/signing (`SIGNING_BLOCKED`), Firestore Emulator + admin email conflict (`BLOCKED` / `OWNER_CONFIRMATION_REQUIRED`), all 10 integration sandboxes (`CREDENTIALS_UNAVAILABLE` / `NOT_RUN`).


---

## Verification Clarification — CSRF Scope (2026-12-24)

- Resolved false-positive caveat from Phase 121–170 addendum: `WTF_CSRF_ENABLED = False` at `app/config.py:235` is strictly inside `class TestingConfig(Config):` (lines 229–235), **not** production `Config`. Production/default config inherits Flask-WTF's default `WTF_CSRF_ENABLED = True` with `csrf.init_app(app)` and `WTF_CSRF_TIME_LIMIT = 3600`.


---

## Global Secret Centralization Addendum (2026-12-24)

- **Resolved Locally:**
  - Scattered `process.env` reads in `server.ts` (centralized into `serverEnv.ts`).
  - Raw invalid boolean env value logging in `app/config.py:_env_bool` (redacted).
  - Direct `os.environ.get` bypasses in `app/services/mail.py` and app-context fallback leak in `app/services/two_factor_crypto.py`.
  - Missing automated redacted secret scanner & `dist/` bundle leak check (`scripts/check_secrets.py`).
- **Still Open (External / Owner Action Required):**
  - Git history secret scan & GitHub `main` reconciliation (`UNVERIFIABLE` — `.git`/auth absent).
  - Owner confirmation of canonical `ADMIN_EMAIL`, custom-claim provisioning via `scripts/set_firebase_admin_claim.py --confirm`, emulator verification, and approval before updating `firestore.rules`.
  - Node `24.12+` CI run, Python `3.11`–`3.14` `pytest`/`ruff`/Flask/Alembic/PostgreSQL, Android Gradle/R8/signing, and external provider sandboxes.


---

## WP-01 to WP-50 Findings & Closures (2026-12-24)

- **CI-005 (CRITICAL — OPEN, OA-02):** `.github/workflows/android-ci.yml`, `android-emulator-e2e.yml`, and `android-release.yml` appear imported from another project (`com/omega/nexora/Brand.java` at `android-release.yml:184`) and reference ~29 missing scripts/paths (`scripts/security-gate.sh`, `scripts/validate-supabase-migrations.mjs`, `scripts/verify-release-signing.sh`, etc.). Preserved pending explicit owner decision to delete/replace.
- **CI-006 (FIXED):** `.github/workflows/ci.yml:60` installed unpinned `ruff` while `requirements-dev.txt` omitted it. Pinned `ruff==0.17.0` in `requirements-dev.txt` and dropped bare `ruff` from `ci.yml`.
- **SEC-008 (FIXED):** Duplicate `HOST=` removed from `.env.example` (`78` unique keys, `0` duplicates).
- **SEC-009 (FIXED):** Missing dummy-only `.env.test.example` created (`28` unique keys, zero real secrets).
- **SEC-010 (OPEN — MEDIUM, OA-15):** `npm audit --audit-level=moderate` reports `4` moderate dev-only transitive vulnerabilities (`vite-plugin-pwa` → `workbox-build` → `glob`/`minimatch`). Fixing requires breaking downgrade to `vite-plugin-pwa@1.1.0`; left unforced pending owner decision.
- **AND-003 (OPEN — ENV):** `APK/` directory and `main_nexhut.yml` are absent in this checkout (no binary/checksum files present).


---

## Addendum (2026-12-24) — Unified AI Known Issues & External Blockers
- `BLOCKED` locally (external environment): `pytest` / `flask` / `sqlalchemy` runtime execution for `tests/test_unified_ai.py`, `ruff check .`, PostgreSQL migration execution for `20261105_01_unified_ai_assistant.py`, live Gemini/OpenAI-compatible provider calls (`GEMINI_API_KEY` / `AI_API_KEY` unset), ClamAV upload scanning, and `.git` / `gh` CI inspection.
- Express `GET /api/gemini/capabilities` reports `auxiliaryConfigured: false` safely when `GEMINI_API_KEY` is unset; frontend shows a transparent preview-mode notice rather than fabricating live backend answers.


## 2026-12-24 — Database-First Hybrid AI Known Limitations & Blockers

- **Blocked checks (environment):** `pip`, `pytest`, `flask`, `sqlalchemy`, and `ruff` are absent in this container; PostgreSQL and live AI provider credentials are absent; `.git` is absent.
- **Process-local cache/metrics:** `hybrid_cache`, `request_deduplicator`, `token_budget_guard`, and `ai_usage_metrics` are in-process singletons. Multi-worker production deployments should back cache invalidation and budgets with shared storage (e.g., Redis) and invoke `invalidate_*_cache()` from mutation services.
- **Integration suite status:** `tests/test_hybrid_ai_integration.py` is syntax-checked only (`py_compile`) until Python dependencies are installed.


## 2026-12-24 — Advanced Offline AI Known Limitations & Honest Gaps

- Only `bn` (incl. Banglish), `en`, and `hi` are verified at tier `verified_rules`; the other 53 registered languages honestly report `script_and_normalization` or `registry_only` until optional local translation/LLM packs are provisioned.
- True full-duplex neural voice is NOT supported (`true_full_duplex_supported: false`); browser-native `Web Speech` / `SpeechSynthesis` with barge-in stop are used client-side.
- Optional server-side CPU models (`faster-whisper`, Piper TTS, Tesseract OCR `ben+eng`, Argos/NLLB-200) and binary document extractors (PDF/DOCX/QR) are NOT installed in this container.
- Environment lacks `pytest`, `flask`, `sqlalchemy`, `ruff`, PostgreSQL, live AI credentials, and `.git`.

---

## 2026-12-24 — Autonomous Marketplace AI + Smart Address (additive)

- Added saved-address book (`customer_saved_addresses`, migration `20261224_01`) with owner-scoped CRUD/API and natural-language parsing; Google Maps geocoding fails closed when unconfigured (status B: owner credentials required).
- Added autonomous shopping engines (list parsing, stock verification, order preview, one-YES confirmation via single-use `AIPendingAction`, order cancel/reorder, delivery tracking, navigation allowlist, honest asynchronous human-support handoff).
- Tests: `tests/test_addresses_api.py` + `tests/test_autonomous_shopping.py` (17 passed). Existing suites 53 passed (1 pre-existing conftest `login_admin` fixture error in `tests/test_orders.py`).
- Reports: `docs/architecture/AUTONOMOUS_MARKETPLACE_AI_REPORT.md`, `docs/architecture/SMART_ADDRESS_AI_LOCATION_REPORT.md`.

---

## 2026-12-24 — Ultimate 100-Feature Offline-First AI Slice (append-only)
- **Incomplete 100-feature items:** #29 family shopping lists with explicit sharing, #40 order modification assistant, #48 hands-free shopping, #75 loyalty assistant, #87 delivery route optimization, #94 delivery cost optimization.
- **Blocked by owner credentials:** live online AI provider, Google Maps geocoding/picker, STT/TTS providers, reverse geocoding (fails closed without `GOOGLE_MAPS_SERVER_API_KEY`).
- **Blocked by environment / not run this pass:** PostgreSQL migration runtime, Android build/APK, frontend TypeScript/build, Node tests, browser E2E, ClamAV/dependency audits.
- **Test isolation:** `tests/test_ai_features.py::test_customer_language_fallback_extracts_banglish_and_hindi_budget` passed 27/27 alone but failed once in a combined multi-module run, indicating shared in-process AI rate-limit/cache state across test modules.
- **Honesty limits:** fraud/suspicious-order detection is rule-based heuristics, not proof of fraud; delivery ETA is a marked estimate without GPS; review sentiment uses approved reviews only; speech counts are browser hints, not verified offline speech models.


---

## 2026-12-25 — Offline AI Known Issues Update
- **Resolved (code + Express/stdlib verified):** Express `/api/v1/ai/*` 404s, bypassed domain engines in `OfflineAIOrchestrator`, missing capability registry/diagnostics endpoints, shop-by-product lookup (`"Which shop sells rice?"`), natural budget parsing (`"within my budget of 350"`), public out-of-stock query misclassification, and `MAPS_GROUNDING_RE` hijacking `"Where is my order?"`.
- **Open (environment/deployment):**
  - `app/__init__.py:8` eagerly imports `click`, preventing direct `from app.ai.offline import ...` without Flask/click installed.
  - Live Flask + PostgreSQL execution of the updated `knowledge.py` / `routes/ai.py` endpoints has not yet been run in a Python/PostgreSQL environment.
  - Optional local LLM (`llama.cpp` GGUF or Ollama) is not installed; deterministic marketplace intelligence works independently without it.


---

## Append-Only Update — 2026-12-25: Known Issues & Blockers (Certification Pass)

- **RESOLVED:** Hardcoded `offline_ai: true` in `app/api/routes/ai.py` and `serverOfflineAI.ts`.
- **RESOLVED:** `local_llm.py` `status()` filesystem path exposure risk (mitigated with non-secret `safe_status()` helper; legacy `status()` preserved for internal compatibility).
- **RESOLVED:** Banglish `takar moddhe`, `order er obostha ki`, `sobcheye kom damer ponno dekhao`, `chal`/`চাল` synonym extraction, and `stock summary report` routing gap under `scope="customer_ai"`.
- **OPEN / BLOCKED (ENV):** No `.git`, `pip`, Flask, `click`, SQLAlchemy, `psycopg`, PostgreSQL, `pytest`, `ruff`, Ollama, `llama-server`, or `.gguf` weights in this container.
- **OPEN (STAGING):** `FLASK_BACKEND_URL` and `FLASK_SERVICE_TOKEN` not yet configured against a live Flask backend.
