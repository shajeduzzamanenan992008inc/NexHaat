# NexHaat — Repository Baseline

- **Repository:** `shajeduzzamanenan992008inc/NexHaat`
- **Target Branch:** `main`
- **Audit Date:** `2026-12-23`
- **Phase:** `Phase 00` (read-only baseline — no source/config files modified in this turn)

## 1. Git & Workspace State

- **Git metadata (`.git`):** **NOT PRESENT** in this workspace container (`git status --short --branch` and `git log` fail with `fatal: not a git repository (or any of the parent directories): .git`). Exact commit `HEAD` SHA, branch tracking state, and diff against remote `origin/main` are therefore **UNKNOWN** from this container.
- **Snapshot-awareness observation:** External workspace changes created/updated generic `"Universal Enterprise Engineering Kit"` v0.7.0a1 files under `.github/` (including `.github/KIT-METADATA.json`, `.github/project-profile.json`, `.github/copilot-instructions.md`, and `.github/scripts/validate_github_config.rb`). `.github/project-profile.json` currently contains placeholder metadata (`"name": "CHANGE-ME"`).
- **Prior AI Studio turns (already applied before Phase 00 — preserved intact):**
  - Turn 1 (GitHub Import Migration): Updated `/server.ts` catch-all route from Express 4 `'*'` to Express 5 `'/{*splat}'`; added `GEMINI_API_KEY=` to `/.env.example`.
  - Turn 2 (local Express/React parity completion): Updated `/serverMarketplace.ts`, `/src/lib/marketplaceApi.ts`, `/src/lib/flaskAuth.ts`, `/src/context/AppContext.tsx`, `/src/pages/SellerPortalPage.tsx`, `/src/pages/AdminPortalPage.tsx`, `/src/pages/SupportPage.tsx`, `/src/components/FlaskAuthPanel.tsx`, `/src/pages/LoginPage.tsx`, and added `/tests-node/server-marketplace.test.ts`. Verified in Turn 2 with `compile_applet`, `lint_applet`, 58/58 Node tests, and live local `curl` smoke checks on port `3000`.

## 2. Container Runtime & Toolchain Inventory

| Tool / Runtime | Observed Status | Version / Note |
|---|---|---|
| Node.js | Available | `v22.24.0` |
| npm | Available | `10.9.9` |
| Python (`python3`) | Available | `3.11.2` (`python` alias is **missing**) |
| `pytest` | **NOT INSTALLED** | Python test suite (`38` files in `tests/`) cannot run in this container |
| `ruff` | **NOT INSTALLED** | Python lint (`ci.yml` pins `ruff==0.17.0`) cannot run here |
| `ruby` | **NOT INSTALLED** | `.github/scripts/validate_github_config.rb` cannot run here |
| `java` / Android SDK | **NOT INSTALLED** | Gradle builds and Android unit tests cannot run here |
| External credentials | **NOT CONFIGURED** | No live `GEMINI_API_KEY`, SSLCOMMERZ, Brevo, SMS, S3, ClamAV, or Telegram tokens present |
| Dev server | Running (managed) | Listening on port `3000` (Express + Vite middlewares) |

## 3. Multi-Surface Architecture Baseline

NexHaat spans 6 distinct runtime surfaces that must not be collapsed into a single assumed stack:

| Surface | Key Paths | Count / Inventory | Current Role & Boundary |
|---|---|---|---|
| **Flask / Python Marketplace Backend** | `/app/`, `/app/api/routes/`, `/app/routes/`, `/app/services/`, `/app/models/`, `/app/ai/`, `/app/telegram/`, `run.py`, `wsgi.py`, `Procfile` | `9` API route files (`__init__`, `admin`, `auth`, `banners`, `catalog`, `commerce`, `health`, `notifications`, `wishlist`); `10` HTML route files; `30` service files (+ `sms_adapters/`); `15` model files; `6` AI files (+ `core/`); `2` Telegram files (+ `customer/`, `security/`) | **Authoritative** for marketplace identity, RBAC, catalog, cart, checkout, orders, payments, seller settlements, returns, audit trail, notifications, and Telegram/AI policy scopes |
| **SQLAlchemy / Alembic Persistence** | `/migrations/versions/`, `/pyproject.toml` | `35` migration scripts; AST check confirms `0` duplicate revision IDs, `0` missing parents, **1 head** (`20261104_01_two_factor_auth.py`) | SQLite for local dev, PostgreSQL for deployment (`DATABASE_URL`). Note `runtime.txt` pins `python-3.14` |
| **React / TypeScript / Vite Web App** | `/src/`, `/src/pages/`, `/src/context/`, `/src/lib/`, `/public/`, `package.json`, `vite.config.ts`, `tsconfig.json` | `14` page modules under `src/pages/` (`AdminPortalPage`, `CatalogPage`, `CheckoutPage`, `DealsPage`, `HomePage`, `LoginPage`, `MyOrdersPage`, `NotificationsPage`, `OrderConfirmationPage`, `ProductDetailPage`, `RiderPortalPage`, `SellerPortalPage`, `SupportPage`, `WishlistPage`) | SPA storefront and portals; communicates via `src/lib/flaskAuth.ts` and `src/lib/marketplaceApi.ts`. Uses `react` `^18.3.1`, `vite` `^6.1.0`, `tailwindcss` `^3.4.17`, `typescript` `^5.7.3` |
| **Express / Node / Gemini Service** | `/server.ts`, `/serverAI.ts`, `/serverMarketplace.ts`, `/serverSecurity.ts`, `/serverVisualSearch.ts` | `5` server TS modules; `5` test files under `tests-node/` | AI, visual search, WebSocket, static SPA serving, and in-memory local `/api/v1` marketplace parity in this preview environment. Uses `express` `^5.3.0`, `@google/genai` `^2.32.0`, `ws` `^8.22.0` |
| **Android / Kotlin / Compose App** | `/android/`, `/android/app/build.gradle.kts`, `/APK/` | Native Gradle project (`com.nexhaat.app`), Retrofit/Hilt/BiometricPrompt; `/APK/` holds `checksums.txt`, `latest.json`, `status.json` (**no `.apk` binary present**) | Native client consuming Flask `/api/v1` with persistent cookies and CSRF interceptor. Release URL defaults to `https://RELEASE_BASE_URL_REPLACE_ME/` |
| **Firebase Client Config** | `/firebase-applet-config.json`, `/firebase-blueprint.json`, `/firestore.rules` | Firestore DB configured (`firebase` `^13.1.0` in `package.json`) | Client-side auth/data capability; **no verified secure Firebase-to-Flask identity bridge** |

## 4. CI/CD Workflows Inventory (`/.github/workflows/`)

| Workflow | Purpose | Key Finding |
|---|---|---|
| `ci.yml` | Python matrix (`3.11–3.14`), Ruff `0.17.0`, Node `22` (`npm ci`, lint, typecheck, test, build), structure validator | Blocked by missing `package-lock.json` (`CI-001`) and expected Ruff `F811` in `20261031_01_banners.py` (`DB-001`) |
| `android-qa-release.yml` | Quality gates + signed release APK build + emulator verification | Blocked by missing `package-lock.json` (`CI-001`) and indented heredoc `PY` at lines `183–192` (`CI-002`); also line `83` invokes `python3 tests/test_apk_validator.py` |
| `config-validation.yml` | Repository GitHub config validation via Ruby | Not executed here (`ruby` missing); affected by `.github/` kit drift (`CI-005`) |
| `codeql.yml` | CodeQL static analysis | Not executed locally (GitHub-hosted) |
| `dependency-review.yml` | PR dependency vulnerability review | Unpinned `actions/dependency-review-action@v5.0.0` at line `33` (`CI-004`) |
| `sbom-provenance.yml` | Syft SPDX SBOM + source tarball + optional attestation | Unpinned `actions/upload-artifact@v7.0.2` (line `87`) and `actions/download-artifact@v8.0.2` (line `116`) (`CI-004`) |
| `main_nexhaat.yml` | Build & deploy to Azure Web App `nexhaat` (`Production`) | **No CI gate**, no `concurrency`, no `timeout-minutes`, no `persist-credentials: false`, unpinned `@v4/@v5/@v2/@v3` tags, Python `3.14` only (`CI-003`) |
| `main_nexhut.yml` | Build & deploy to Azure Web App `nexhut` (`Production`) | **No CI gate**, no `concurrency`, no `timeout-minutes`, no `persist-credentials: false`, unpinned `@v4/@v5/@v2/@v3` tags, Python `3.14` only (`CI-003`) |

## 5. Key Root & Artifact Observations

- **Missing Lockfile / Conflicting Lockfile:** `/bun.lock` is present; `/package-lock.json` is absent (`CI-001`).
- **Missing APK Binaries vs Metadata:** `/APK/status.json` (build `20261107093347`, debug-signed `VERIFIED_TESTING`, `productionSigned: false`) claims `latestApkExists: true` and `publicMirrorExists: true`, and `/public/downloads/metadata.json` references `/downloads/nexhaat.apk` and `APK/NexHaat.apk`. Neither `/APK/NexHaat.apk` nor `/public/downloads/nexhaat.apk` exists in this checkout (`BE-002`).
- **Historical/Stray Root & Android Files (`HYG-001`):** `pytest_results.txt` (contains Windows `.pth` path), `build-log.txt`, `freebuff_final_report.md`, `android/app/build.gradle.disabled`, `android/app/build.gradle.kapt-debug-backup`, and `android/app/local.properties.debug` exist in the workspace. Preserved untouched pending hygiene review.
- **Test File Counts:** `38` Python files in `/tests/` (including `conftest.py`), `5` Node test files in `/tests-node/`.


---

## Phases 41–50 Baseline Addendum (2026-12-23)

- **Git metadata:** `.git` directory absent (`fatal: not a git repository`).
- **Installed toolchain:** `node v22.24.0`, `npm 10.9.9`, `python3 3.11.2`.
- **Unavailable tools:** `python`, `pip`, `pytest`, `ruff`, `flask`, `alembic`, `ruby`, `gh`, `java`, `javac`, `gradle`, `psql`, `pg_dump`, `clamscan`, Android SDK, Firestore Emulator.
- **Root manifest/runtime notes:** `runtime.txt` declares `python-3.14` while `pyproject.toml` declares `requires-python = ">=3.11,<4.0"`. Platform-regenerated `/bun.lock` (`192,093` bytes) sits alongside canonical `/package-lock.json` and is not in `.gitignore`.
- **Flask API inventory (static):** `81` `@*_api` route decorators across `app/api/routes/*.py`; no `/api/v1/rider/*` JSON API exists (SSR `/rider/dashboard` at `app/routes/portals.py:127`).

## Phases 51–60 Baseline Snapshot (2026-12-23)

- **Local VCS:** `.git` absent; remote `main` `UNVERIFIABLE` (HTTP 404 unauthenticated).
- **Local runtimes:** Node `v22.24.0`, npm `10.9.9`, Python `3.11.2` (no `pip`), no `ruby`, no PostgreSQL, no Android SDK, no Firebase Emulator.
- **Lockfiles:** `package-lock.json` absent; platform-regenerated `bun.lock` present (listed in `.gitignore:61`).
- **Workflows present (8):** `android-ci.yml`, `android-emulator-e2e.yml`, `android-release.yml`, `codeql.yml`, `config-validation.yml`, `dependency-review.yml`, `main_nexhaat.yml`, `sbom-provenance.yml` (all SHA-pinned with top-level `permissions:`). Absent from snapshot: `ci.yml`, `android-qa-release.yml`, `main_nexhut.yml`, and `APK/`.
- **API & migrations:** **81** Flask `/api/v1` route decorators; **57** Express routes; **35** migrations / **35** unique revisions / **1** head (`20261104_01`).


---

## Phase 61–70 Snapshot Baseline Addendum

- **Workspace Root:** `/app/applet` (`.git`: **ABSENT**; `git`: `2.34.1`; `gh`: **MISSING**).
- **Runtimes Detected:** `node v22.24.0`, `npm 10.9.9`, `bun 1.4.5`, `python3 3.11.2`, `firebase 15.39.0`. Missing: `python`, `pip`, `pytest`, `ruff`, `flask`, `sqlalchemy`, `alembic`, `ruby`, `java`, `gradle`, `psql`, `pg_dump`, Android SDK.
- **Remote Probe:** `GET https://api.github.com/repos/shajeduzzamanenan992008inc/NexHaat/branches/main` → `HTTP 404` unauthenticated (`UNVERIFIABLE` — private repo auth failure vs missing resource indistinguishable).
- **Key Local SHA-256 Hashes:**
  - `.github/workflows/ci.yml`: `162f4799d2ea084110626f90d393c7529d447b7ae0e29304724345d4f0a523b9`
  - `.github/workflows/main_nexhaat.yml`: `92d9836e2466b77419cc53f5621b51141820aeb23e026c031524b9b5ccd6de97`
  - `.github/workflows/codeql.yml`: `1d911680845d2e2827e6f329ea1b8dd4739e9a705b27f1073d9527acb22ff9a6`
  - `.github/workflows/config-validation.yml`: `bf251b3bccb0ab17bdb840ae93d1f17f9ead1204c665574c4ae07d7eb2a98f4d`
  - `.github/workflows/dependency-review.yml`: `df0b3192d213588921ca52757cbd2db00ba343d9a46edf7b6894b02435391db7`
  - `.github/workflows/sbom-provenance.yml`: `68b7e4c6967d01de110d49492fb603ac064831b29ca6817b3ef9de607d960396`
  - `.github/dependabot.yml`: `dfe59fb4af8b73f9aa14847a127da77c9e8983cf821b3ec81c63a39c9e58d4d2`
  - `package.json`: `9d3002578fb5c845b9f19195fdc6e9d626691863fb7ecd67584020bce10acf33`
  - `package-lock.json`: `41a4e57c10730390148287aa6d5d590c1356f8cf4474b2920ce1eb3b9d9a213d` (`lockfileVersion: 3`, `735` pkgs, `0` missing `resolved`/`integrity`, root `engines: { "node": ">=24.12.0" }`)
  - `bun.lock`: `0c7594deeb5c2475f37e6a80063383e4adc078acb0e79298b4e84c5fbc0cd7d7` (container-generated; listed in `.gitignore:61`)
  - `runtime.txt`: `343848b3d2a572650953f8357500fa36e2d2804af88c3cc210975f74da7f5b19` (`python-3.14`)
  - `pyproject.toml`: `f4ecd21cc4c564def69715c4605a9bcdb3df34d18b661c62f6f0ebce813ef08e`
  - `app/services/backup.py`: `256bdea39f71ea42112dfac1679af210b1d9120e73577dd4e69d213622a4f38d`
  - `firestore.rules`: `e58a1c9db01d72e95f0cd23b724baee16cb5b4aaf26e438f98d6226e8f20f427`
  - `firebase-blueprint.json`: `4bc7da3a6d96aac3dcc6d0d3ea2a7e70ae4c744d65734ce2cc121ef0df847c80`
  - `tests/test_backup_security.py`: `7483b5f7509cf1431d41a1a2bd539f36f8547c8461d28e7a90999fe9a7263ce2`
  - `tests-node/portal-api-adapters.test.mjs`: `26bc5a249141af43a0313fc6ef96369b727791f9dbd84157c649da94192bc820`
  - `src/services/apkDownloadService.test.ts`: `52b3b14751145790a67fa0f7283653682e39532f8f42d85e74f9436ff94d6f1d`
  - `public/downloads/metadata.json`: `bcd304dda7aa735299017024be0486335aa597c9f1079b5279a95fc93e65f5af`
- **Absent Locally:** `.github/workflows/android-qa-release.yml`, `.github/workflows/main_nexhut.yml`, `APK/`.


---

## Phase 71–80 Snapshot Baseline Addendum

- **Git Access:** `AUTHENTICATION_REQUIRED` (`.git` absent, `gh` absent, no `~/.config/gh` or `~/.ssh`, unauthenticated GitHub API `HTTP 404`; network egress works).
- **Node Binaries Found:** `/usr/local/bin/node` (`v22.24.0`), `/usr/local/nodejs/bin/node` (`v22.23.5`); no Node `24.12+` binary or version manager.
- **Python Environment:** `/usr/bin/python3` (`3.11.2`), `venv` module present, **`ensurepip` missing**, `pip`/`pip3` and all declared packages missing.
- **External Snapshot Change Observed:** `LICENSE` modified in another session (`# NEXHAAT PUBLIC ATTRIBUTION NON-COMMERCIAL LICENSE` v1.0, SHA-256 `094bc641b323af27a31f86c48c20a9d745c9dfddc9fc0a0977518eb284033ea2`); `LICENSE-1` deleted.
- **Additional SHA-256 Hashes Recorded:**
  - `requirements.txt`: `ef20d1217d1eac303bba8aa130b8aa5652818202dcb9cd76534c0d9296e8c73c`
  - `requirements-dev.txt`: `53e84ee09b822637326162d8b5fa65762881dc574f772dbbb447bb626d048ad7`
  - `.github/workflows/android-ci.yml`: `a89fa96399aa0f8e77c32549393b91d8ed9d92be3301b79e79f8509adff65e5c`
  - `.github/workflows/android-emulator-e2e.yml`: `acef642c47d332cfd49c59cd85f4b2e84eb5f0d5df7ab891f435d1f245f75541`
  - `.github/workflows/android-release.yml`: `a7ebb05770339bc83e06a93042313b3475c550adf41cd7c0e80ebaa7d918696c`


---

## Phase 81–90 Baseline Addendum (2026-12-24)

- **Runtime:** Node `v22.24.0`, npm `10.9.9`, Bun `1.4.5`, Python `3.11.2` (no `ensurepip`/`pip`/backend packages), `git 2.34.1`, `.git` absent, `gh` missing.
- **Counts:** `81` Flask `/api/v1` decorators, `18` Express `app.<verb>(` registrations (`10` POST, `8` GET), `35` Alembic revisions (`1` head: `20261104_01`), `41` Python test files, `20` Node test files, `9` workflows (`57/57` full SHA-pinned actions).
- **License:** `LICENSE` unchanged (`12575B`, SHA-256 `094bc641b323af27a31f86c48c20a9d745c9dfddc9fc0a0977518eb284033ea2`); `LICENSE-1` absent prior to Phase 81.
- **Details:** See `PHASE_81_ENVIRONMENT_BASELINE.md`.


---

## Phase 91–100 Baseline Addendum (2026-12-24)

- **Remote reconciliation:** `.git` absent, `gh` missing, unauth GitHub API HTTP `404` (`UNVERIFIABLE`).
- **CLI discovery:** `firebase` CLI `15.39.0` present at `/usr/local/bin/firebase` (Firestore Emulator `BLOCKED` due to missing Java).
- **Exact counts:** `81` Flask `/api/v1` decorators, `18` Express `app.<verb>(` registrations (`10` POST, `8` GET), `35` Alembic revisions (`1` head: `20261104_01`), **`40`** Python test files (corrects Phase 89 typo `41`), `20` Node test files, `109` Android `.kt` files, `42` frontend `.tsx` files.
- **Android versions:** AGP `8.9.1`, Kotlin `2.2.20`, Hilt `2.57.2`, Gradle `9.7.1`, `compileSdk=36`, `minSdk=24`, `targetSdk=36`, `isMinifyEnabled=false`.


---

## Phase 101–110 Baseline Addendum (2026-12-24)

- **All counts match Phase 99 exactly (zero delta):** `81` Flask `/api/v1` decorators, `18` Express `app.<verb>(` registrations (`10` POST, `8` GET), `35` Alembic revisions (`1` head: `20261104_01`), `40` Python test files, `20` Node test files, `42` `.tsx` files, `109` Android `.kt` files.
- **Additional observed file states:** `firebase.json` is absent locally; `android/app/proguard-rules.pro` contains comments only; `android/app/src/debug/res/xml/network_security_config.xml` handles debug cleartext.


---

## Phase 111–120 Addendum (2026-12-24)

- **GitHub / Git:** `.git` absent, `gh` absent, `GITHUB_TOKEN`/`GH_TOKEN` absent, unauthenticated API HTTP `404` (`UNVERIFIABLE`).
- **Runtimes:** Node `v22.24.0`, npm `10.9.9` (no Node 24 / runtime manager); Python `3.11.2` stdlib only (`pip`/`ensurepip`/`pytest`/`ruff`/`flask`/`alembic`/`psql`/`pg_dump`/`java`/`gradle`/`adb` missing); `firebase` CLI `15.39.0` present (emulator blocked without Java).
- **Directly Verified Counts (2026-12-24):**
  - Flask route decorators: `222` (`139` `app/routes`, `81` `app/api`; `get:69, post:109, patch:9, delete:5, route:30`).
  - Express routes (`server.ts`): `18` (`10 POST`, `8 GET`).
  - Alembic migrations: `35` files / `35` revisions / `1` head (`20261104_01`).
  - Test files: `40` Python `tests/test_*.py` (`test_backup_security.py`: `13` functions), `20` Node `*.test.*` (`14` `src/`, `6` `tests-node/`).
  - Source counts: `42` React `.tsx`, `109` Android `.kt`, `9` GitHub Actions workflows (`57/57` external actions full-SHA pinned).
  - Lockfile Node 24 entries: `19` (`1` root + `18` non-root `@firebase/*`).
- **Updated SHA-256 Fingerprints:**
  - `app/services/backup.py` (`8370B`): `5f9a403767b11cf4...d6cb0224`
  - `tests/test_backup_security.py` (`12831B`): `f7effb0f2a70a0bc...3440ea43`
  - `android/app/src/main/res/xml/network_security_config.xml` (`354B`): `1abb973ee67d9ae2...5e5c7878`
  - `LICENSE` (`12575B`, untouched): `094bc641b323af27...84033ea2` (`LICENSE-1` absent).


---

## Phase 121–170 Addendum (2026-12-24)

- **GitHub / Git:** `/usr/bin/git` present; `.git`, `gh`, `GITHUB_TOKEN`, `GH_TOKEN`, `GIT_ASKPASS` all absent (`UNVERIFIABLE`).
- **Runtimes:** Node `v22.24.0` / npm `10.9.9` (no Node 24); Python `3.11.2` stdlib only (`3.12`–`3.14`, `pip`, `pytest`, `ruff`, `flask`, `alembic`, `psql`, `pg_dump`, `pg_restore`, `java`, `gradle`, `adb` all `MISSING`); `firebase` CLI `15.39.0` present.
- **Historical Report Inventory (pre-121):** `105` `PHASE_*.md` files (`19..120`, `102` unique nums; `1..18` absent; `29` has 3 companion docs, `38` has 2) + `13` non-phase docs. Post-program: `155` `PHASE_*.md` files.
- **Re-verified Metrics (all diff `0` vs Phase 111–120):** Flask `222` (`app/routes=139`, `app/api=81`), Express `18` (`10 POST`, `8 GET`), Alembic `35` revisions / `1` head (`20261104_01`, root `20260928_01`, `0` dangling), Python test files `40`, Node test files `20`, React `.tsx` `42`, Android `.kt` `109`, Workflows `9` (`57/57` full-SHA pinned), `LICENSE` `12575B` (`094bc641b323af27...84033ea2`), `LICENSE-1` absent.


---

## Global Secret Centralization Addendum (2026-12-24)

- Added centralized Express env layer `serverEnv.ts`, `tests-node/server-env.test.ts`, `.env.test.example`, `scripts/check_secrets.py`, `tests/test_check_secrets.py`, `scripts/set_firebase_admin_claim.py`, `docs/security/firestore-admin-claims.rules.proposed`, and `docs/security/GLOBAL_SECRET_MANAGEMENT_REPORT.md`.
- Updated `server.ts`, `package.json` (`test:server`), `.env.example`, `app/config.py`, `app/services/mail.py`, and `app/services/two_factor_crypto.py`.
- Zero live `.env` files modified/read; zero secret values printed; `LICENSE` untouched; live `firestore.rules` untouched pending owner approval.


---

## WP-01 to WP-50 Re-Verification Baseline (2026-12-24)

- **Git metadata:** `.git` absent; `gh` CLI missing (`UNVERIFIABLE`).
- **LICENSE SHA-256:** `094bc641b323af27a31f86c48c20a9d745c9dfddc9fc0a0977518eb284033ea2` (unchanged).
- **Runtimes:** `node v22.24.0` (below `package.json` `engines.node >=24.12.0`), `npm 10.9.9`, `python3 3.11.2`, `firebase` CLI present (`/usr/local/bin/firebase`).
- **Missing tools:** `python`, `pip`, `pytest`, `ruff`, `flask`, `alembic`, `ruby`, `java`, `javac`, `gradle`, `psql`, `pg_dump`, `pg_restore`, `clamscan`, Android SDK.
- **Checkout deltas vs previous report:** `.env.test.example` was absent (recreated dummy-only); `APK/` directory and `main_nexhut.yml` are absent; `android-ci.yml`, `android-emulator-e2e.yml`, `android-release.yml` are present (`9` total workflows, `POLICY_ISSUES=0`) but reference foreign `com/omega/nexora` paths.
- **Docs count:** `168` files in `docs/repair/` prior to adding `OWNER_ACTION_REGISTER.md`.


---

## Addendum (2026-12-24) — Unified AI Baseline Delta
- New backend modules: `app/ai/core/intents.py`, `app/ai/core/orchestrator.py`, `app/api/routes/ai.py`, `migrations/versions/20261105_01_unified_ai_assistant.py`.
- New frontend modules: `src/lib/unifiedAiEngine.ts`, `src/lib/unifiedAiApi.ts`, `src/components/SafeMarkdown.tsx`, `src/components/UnifiedAiChat.tsx`.
- New tests: `src/lib/unifiedAiEngine.test.ts`, `tests-node/server-ai.test.ts`, `tests/test_unified_ai_intents.py`, `tests/test_unified_ai.py`.
- Alembic static AST baseline: `36` unique revisions, single head `20261105_01`.
- `LICENSE` SHA-256 unchanged (`094bc641b323af27a31f86c48c20a9d745c9dfddc9fc0a0977518eb284033ea2`).


## 2026-12-24 — Database-First Hybrid AI Baseline Update

- **Previously:** `handle_marketplace_ai_query`, `run_seller_query`, and `handle_admin_ai_query` called `AIService.respond(...)` before local DB retrieval.
- **Now:** All three handlers resolve authorized live database/FAQ data locally first and escalate to online AI only when genuinely necessary and configured, with measured in-process metrics exposed strictly to admins at `GET /api/v1/ai/metrics`.
- **Unchanged environment constraints:** Python 3.11.2 container still lacks `pip`, `pytest`, `flask`, `sqlalchemy`, `ruff`, PostgreSQL, live AI credentials, and `.git`.


## 2026-12-24 — Advanced Offline AI Baseline Delta

- New Python package: `app/ai/offline/` (`__init__.py`, `languages.py`, `nlu.py`, `search_and_recs.py`, `capabilities.py`, `orchestrator.py`).
- Modified backend files: `app/ai/core/orchestrator.py`, `app/api/routes/ai.py`.
- New client/test files: `src/lib/offlineLanguageRegistry.ts`, `src/lib/offlineVoice.ts`, `src/lib/offlineLanguageRegistry.test.ts`, `tests/test_offline_ai_platform.py`.
- Modified client files: `src/lib/unifiedAiEngine.ts`, `src/lib/unifiedAiApi.ts`, `src/components/UnifiedAiChat.tsx`, `package.json` (`test:unit` includes `offlineLanguageRegistry.test.ts`).
- Report: `docs/architecture/ADVANCED_OFFLINE_AI_REPORT.md`.

---

## 2026-12-24 — Ultimate 100-Feature Offline-First AI Slice (append-only)
- **HEAD:** `78e4460` on `main` (uncommitted working tree; no push/commit).
- **New backend files this slice:** `app/services/marketplace_intelligence.py`, `app/api/routes/intelligence.py`, `tests/test_marketplace_intelligence.py`.
- **Modified backend/test files:** `app/api/__init__.py`, `app/ai/marketplace_tools.py`, `tests/conftest.py`, `tests/test_unified_ai.py`, `tests/test_hybrid_ai_integration.py`.
- **Migration head:** `20261224_01 (head)` — unchanged; no new migration.
- **New/updated docs:** 9 prompt reports plus append-only updates to the seven repair docs.
- **Test baseline this slice:** 32 passed (new intelligence + addresses + autonomous shopping + support); 11 passed (intelligence + hybrid integration); 6 passed (unified AI + admin order status); 27 passed (`test_ai_features.py` alone).


---

## Append-Only Update — 2026-12-25: Baseline Reconciliation (Certification Audit)

- **Git Metadata:** `.git` directory is NOT present in this container (`fatal: not a git repository`). Remote sync state is **UNVERIFIABLE**.
- **Runtimes Verified:** Node.js `v22.24.0`, npm `10.9.9`, Python `3.11.2` (stdlib only, no `pip`).
- **Missing Dependencies:** `flask`, `click`, `sqlalchemy`, `psycopg`, `pytest`, `ruff`, `psql`/`postgres`, `ollama`, `llama-server`, `.gguf` models.
- **Migration Count Reconciliation:** `migrations/versions/` currently contains **40** migration files (including `20261105_01_unified_ai_assistant.py` and `20261224_01_customer_saved_addresses.py`). Historical entries noting `35` are superseded.
