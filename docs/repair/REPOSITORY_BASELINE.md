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
