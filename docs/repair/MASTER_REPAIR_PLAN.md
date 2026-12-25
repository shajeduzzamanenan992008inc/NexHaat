# NexHaat — Master Repair Plan

- **Repository:** `shajeduzzamanenan992008inc/NexHaat`
- **Target Branch:** `main`
- **Last Updated:** `2026-12-23`
- **Current Progress:** `Phase 00` DONE · `Phase 01` CODE COMPLETE (local checks passed; GitHub-hosted validation pending) · `Phase 02–03` AUDITED & hardened · `Phase 19–30` CODE COMPLETE / CONDITIONALLY CERTIFIED (see `PHASE_30_FINAL_CERTIFICATION.md`).

## 1. Non-Negotiable Preservation Rules

1. Never delete any existing working feature or test to make checks pass.
2. Never replace the established architecture (Flask authoritative backend, SQLAlchemy/Alembic, React/Vite SPA, Express/Gemini auxiliary service, Android Kotlin/Compose client, Firebase client config).
3. Never perform destructive migrations or edit already-applied migrations without explicit owner approval.
4. Preserve `/api/v1` contracts, response envelopes, cookies, CSRF, and security controls.
5. Never replace real integrations with mocks or claim unrun checks passed.
6. Never commit, push, merge, deploy, alter GitHub settings, or modify Azure/production infrastructure without explicit authorization.

## 2. Sequential Phase Status

| Phase | Title | Status | Notes |
|---|---|---|---|
| **00** | Repository baseline & feature inventory | **DONE** | All 7 core reports established |
| **01** | GitHub Actions & CI/CD repair | **CODE COMPLETE / READY FOR REVIEW** | `CI-001` fixed (`package-lock.json` created with 735 verified entries, `bun.lock` removed — note AI Studio regenerates `bun.lock`); `CI-002` revalidated false positive (`bash -n` exit 0, APK validator 9/9); `CI-003` both Azure workflows gated on CI + `Production` environment + exact `SOURCE_SHA` + OIDC preserved; `CI-004` all active workflows SHA-pinned; `CI-005` `project-profile.json` populated & `PRODUCT-SALES-PAGE.md` removed. Ruby validator & GitHub Actions run pending on GitHub. |
| **02** | Flask backend repair | **CODE COMPLETE (`pytest` BLOCKED)** | Revalidated `BE-001`; fixed `BE-003`, `API-001`, `API-002`, `app/routes/support.py` post-commit `notify()`, and `app/api/routes/commerce.py` `bool` guards. Full `pytest` / `ruff` **BLOCKED** (`ENV-001`). |
| **03** | Security hardening | **CODE COMPLETE (scans PASS; CodeQL BLOCKED)** | `SEC-FIX-001`, `SEC-004`, secret/conflict grep `0` hits. Open: `SEC-001`, `SEC-002`, `SEC-005` (`firestore.rules`), `SEC-006` (`backup.py`). See `SECURITY_FINDINGS.md` and `PHASE_24_SECURITY_CERTIFICATION.md`. |
| **04** | Database & migration integrity | **BLOCKED (owner decision + runtime)** | Static AST confirms `35` migrations / `1` head (`20261104_01`). `DB-001` & `DB-002` in `20261031_01_banners.py` held untouched pending owner approval (applied-migration rule). Runtime `flask db heads` / PostgreSQL tests **BLOCKED** (`ENV-001`). |
| **05** | React & backend integration | **PARTIAL (`INT-001`)** | Express/Node parity verified (`67/67` PASS). `SupportPage` connected to `/api/v1/support/tickets`. Seller/Admin/Rider portals still contain local preview state (`INT-001`). |
| **06** | Marketplace business logic | **CODE VERIFIED (`pytest` BLOCKED)** | `Decimal` precision, stock locking, promo concurrency, state machine verified statically (`PHASE_22_COMMERCE_INTEGRITY.md`). |
| **07** | Payment & external integrations | **BLOCKED (credentials)** | `sslcommerz.py`, `payments.py`, `mail.py`, `sms.py` audited (`PHASE_23_PAYMENT_LOGISTICS.md`). Sandbox/live provider tests require authorized credentials. |
| **08** | Android application repair | **BLOCKED (JDK/SDK/signing)** | `tests/test_apk_validator.py` passed `9/9`; static config audited (`PHASE_27_ANDROID_CERTIFICATION.md`). Missing `.apk` binaries (`BE-002`), placeholder release URL, and absent JDK/SDK block build. |
| **09** | AI & Telegram integration | **CODE VERIFIED (creds BLOCKED)** | `serverAI.ts`, `serverVisualSearch.ts`, `app/services/ai_notifications.py`, `app/telegram/common.py` audited (`PHASE_28_AI_NOTIFICATION_CERTIFICATION.md`). Live creds absent. |
| **10** | Performance & UX | **AUDITED (load test BLOCKED)** | See `PHASE_29_PERFORMANCE_REPORT.md`, `PHASE_29_OBSERVABILITY_RUNBOOK.md`, `PHASE_29_RECOVERY_VALIDATION.md`. |
| **11** | Production release certification | **NOT PRODUCTION-CERTIFIED** | See `PHASE_30_FINAL_CERTIFICATION.md` and `PRODUCTION_READINESS_REPORT.md`. |
| **19–30** | Support API hardening & full certification | **CONDITIONALLY CERTIFIED (Code/Node/Static)** | Hardened Flask `/api/v1/support/tickets` + Express parity + `tests/test_support_api.py` + `tests-node/server-marketplace.test.ts`; fixed `app/routes/support.py` & `commerce.py` bugs; generated all 14 `PHASE_19_30_*` reports. |

## 3. Approved Decisions Applied
- `npm` is canonical (`package-lock.json` authoritative; keep `bun.lock` removed on GitHub).
- Both Azure Web Apps (`nexhaat`, `nexhut`) remain active, gated on successful CI on `main`, exact CI-tested commit SHA, `Production` GitHub Environment approval, concurrency, and OIDC auth.
- NexHaat-specific GitHub automation preserved; only verified unreferenced generic sales sheet (`PRODUCT-SALES-PAGE.md`) removed.


---

## Phase 31–40 Update (2026-12-23)
- **Phase 31:** Fixed `.github/project-profile.json` `ci.checks` schema (`9/9` validated by `run_project_checks.py`); flagged `@firebase/*` `engines.node >=24.12.0` vs CI Node `22`; GitHub run logs `51526987149/106/247/191` marked **BLOCKED** (no `.git`/`gh`).
- **Phase 32:** Fixed **`SEC-005`** (`firestore.rules` `email_verified == true` + `isValidId` + non-admin `role`/`isPrime`/`createdAt`/`userId` protection — source-only, NOT deployed) and **`SEC-006`** (`app/services/backup.py` password-free argv + restricted env + SSL preservation + `tests/test_backup_security.py`).
- **Phase 33:** Wired `SellerPortalPage` and `AdminPortalPage` to real Flask `/api/v1/seller/*` and `/api/v1/admin/*` routes with preview fallback banners; made `RiderPortalPage` honest about server-rendered `/rider/dashboard`.
- **Phase 34:** Fixed misleading APK metadata (`APK/status.json`, `APK/latest.json`, `public/downloads/metadata.json`) — binary absent in checkout, production signing unconfigured.
- **Phase 35–40:** Completed audits & reports (`PHASE_31_*` through `PHASE_40_*`). Local checks passed (`compile_applet`, `tsc --noEmit`, Node `67/67`, `test_apk_validator.py` `9/9`, `compileall`, Alembic AST `35` / head `20261104_01`). Production verdict remains **NO-GO / CONDITIONALLY BLOCKED** on external runtime/signing/deployment gates.


---

## Phases 41–50 Update (2026-12-23) — Final Runtime Validation, CI Recovery & Go-Live Readiness

- **Reports added:** `PHASE_41_BASELINE.md`, `PHASE_42_NODE_CI_RECOVERY.md`, `PHASE_43_GITHUB_ACTIONS_RECOVERY.md`, `PHASE_44_FLASK_RUNTIME_VALIDATION.md`, `PHASE_45_DATABASE_RELIABILITY.md`, `PHASE_46_SECURITY_VALIDATION.md`, `PHASE_47_FRONTEND_BACKEND_INTEGRATION.md`, `PHASE_48_ANDROID_RELEASE_READINESS.md`, `PHASE_49_REGRESSION_REPORT.md`, `PHASE_50_FINAL_PRODUCTION_CERTIFICATION.md`.
- **Source fixes completed in Phases 41–50:**
  - `/tests/test_backup_security.py`: percent-encoded `PG_SECRET` inside `PG_URI` via `urllib.parse.quote` (fixes broken SQLAlchemy `make_url()` round-trip).
  - `/tests-node/portal-api-adapters.test.mjs`: added 5 unit tests covering Seller/Admin Flask `/api/v1` adapters (`CSRF`, HTTP methods, `401`/`403` propagation, payload validation).
- **Status:** Web/Node/TypeScript/static checks PASS (`128/128` Node tests, `compile_applet`, `lint_applet`, `compileall`, `test_apk_validator` `9/9`, `8/8` workflows clean, `35` Alembic revisions single head `20261104_01`). Final production verdict remains **`NO-GO`** pending external CI/runtime/database/Firestore-deployment/Android/provider verification.

## Phases 51–60 Reconciliation & Hardening Addendum (2026-12-23)

- **Reports added:** `PHASE_51_REPOSITORY_RECONCILIATION.md` through `PHASE_60_FINAL_RECONCILIATION_CERTIFICATION.md`.
- **Safe local fixes applied:**
  - `package.json`: added `src/services/apkDownloadService.test.ts` to `test:unit` (`npm test` now covers **20/20** Node test files, **132 passed, 0 failed**, exit `0`).
  - `tests/test_backup_security.py`: added 4 mocked regression tests (IPv6 + `PGOPTIONS`/`PGAPPNAME`, failed restore redaction, `OSError` redaction, missing `pg_dump`/`psql`); total 9 tests (`py_compile` PASS; `pytest` BLOCKED).
  - `firestore.rules`: added `keys().hasAll(['userId', 'name', 'email', 'role'])` to `users/{userId}` `allow create` (**NOT deployed**).
- **Critical discrepancies recorded:** `.git` absent and unauthenticated GitHub API returns HTTP 404; `ci.yml`, `android-qa-release.yml`, `main_nexhut.yml`, `APK/`, and `package-lock.json` are absent from the current snapshot; platform-generated `bun.lock` is present (ignored in `.gitignore:61`).
- **Final Verdict:** **`NO-GO`** (see `PHASE_60_FINAL_RECONCILIATION_CERTIFICATION.md`). No commit, push, merge, tag, release, or deployment occurred.


---

## Phase 61–70 Addendum — Canonical Recovery & Stabilization Certification

- **Execution Mode:** Read-only audit, local reconciliation inventory, regression pass, and certification (`NO` source, workflow, migration, rule, or secret edits in Phases 61–70).
- **Reports Added:** `docs/repair/PHASE_61_ENVIRONMENT_AND_ACCESS_AUDIT.md` through `docs/repair/PHASE_70_FINAL_RECOVERY_CERTIFICATION.md`.
- **Canonical Remote Status:** `UNVERIFIABLE` (`.git` absent, `gh` missing, unauthenticated GitHub API returned `HTTP 404`).
- **Missing Snapshot Artifacts:** `.github/workflows/android-qa-release.yml`, `.github/workflows/main_nexhut.yml`, and `APK/` remain absent locally; none were fabricated.
- **Local Verification Summary:** `npm test` `132/132` (`20/20` files), `npx tsc --noEmit` exit `0`, `npm run build` exit `0` (`13.89s`), `python3 -m compileall` exit `0`, `tests/test_apk_validator.py` `9/9`, workflows `9/9` SHA-pinned with top-level `permissions:`.
- **Blocked Checks:** `pytest`, `ruff`, `flask db heads`, `pip check`, `ruby`, PostgreSQL `pg_dump`/`psql` TLS drill, Firestore Emulator/deploy, Android Gradle/signing, remote CI logs (`51526987149`, `51526987106`, `51526987247`, `51526987191`), CodeQL enablement, live external sandboxes.
- **Final Verdict:** **`NO-GO`** (no Git commit/push/merge/tag/release or deployment performed).


---

## Phase 71–80 Addendum — Authenticated Access, Node 24, Python Runtime & Blocker Closure

- **Execution Mode:** Read-only audit, isolated disposable clean-install test, security/integration inventory, regression, and certification (`0` application/workflow/rule/migration edits).
- **Reports Added:** `docs/repair/PHASE_71_AUTHENTICATED_REPOSITORY_ACCESS.md` through `docs/repair/PHASE_80_FINAL_BLOCKER_CLOSURE.md`.
- **Key Corrections Verified:** `18` lockfile entries declare `engines.node >=24.12.0` (prior reports cited `17`); Express HTTP verb route registrations = `54` (`server.ts`: 18, `serverMarketplace.ts`: 35, `serverVisualSearch.ts`: 1; prior `57` included non-HTTP-verb lines); `requirements-dev.txt` does not declare `ruff`.
- **Disposable Clean Install:** `npm --prefix /tmp/nh_ci_test ci --ignore-scripts --no-audit --no-fund` exited **`0`** (`added 660 packages in 26s`, 18 `EBADENGINE` warnings under Node `v22.24.0`).
- **Final Verdict:** **`NO-GO`** (no Git/deployment/secret/Firestore-deploy action performed).


---

## Phase 81–90 Addendum (2026-12-24)

- **Verdict:** **`NO-GO`** (remote provenance UNVERIFIABLE; Node 24, Python pytest/ruff, live credentials, and Android release artifacts BLOCKED).
- **Resolved in Phase 86:** Fixed `scripts/validate_repository_structure.py` to handle ignored untracked competing lockfiles safely (`bun.lock`) while still failing on tracked, negated, or unignored lockfiles, and added `tests/test_validate_repository_structure.py` (`5/5` passed). `python3 scripts/validate_repository_structure.py --fail-on-review` now exits `0` (`repository_structure=PASS`).
- **Details:** See `PHASE_81_ENVIRONMENT_BASELINE.md` through `PHASE_90_FINAL_ENGINEERING_CERTIFICATION.md`.


---

## Phase 91–100 Addendum (2026-12-24)

- **Verdict:** **`NO-GO`** (remote `main` `UNVERIFIABLE`; Node 24, Python `pytest`/`ruff`/`flask db heads`, Firestore Emulator Java, Android build/signing, and live credentials `BLOCKED`).
- **Resolved in Phase 94:** Added safe partial-file cleanup (`_unlink_quietly` + `existed_before` guard) in `app/services/backup.py` `_pg_backup` so failed `pg_dump` runs remove only their own incomplete output and never delete pre-existing backups, plus 3 focused pytest tests in `tests/test_backup_security.py`.
- **Corrected factual findings:** `.github/workflows/ci.yml` already tests Python `3.11`–`3.14` in the matrix (aligned with `main_nexhaat.yml` / `runtime.txt` `3.14`); exact Python test file count is `40` (correcting Phase 89's double-count of `41`).
- **Details:** See `PHASE_91_GITHUB_RECONCILIATION.md` through `PHASE_100_FINAL_ENGINEERING_CERTIFICATION.md`.


---

## Phase 101–110 Addendum (2026-12-24)

- **Verdict:** **`NO-GO`** (remote `main` `UNVERIFIABLE`; Node 24, Python `pytest`/`ruff`/`flask db heads`, Firestore Emulator Java, Android Gradle/signing/APK, and live credentials `BLOCKED`).
- **Hardened in Phase 104:** Removed dev-only `cleartextTrafficPermitted="true"` block from `android/app/src/main/res/xml/network_security_config.xml` so release builds are strictly HTTPS-only; debug builds retain cleartext via `src/debug/res/xml/network_security_config.xml`. Validated all 5 Android XML files.
- **Details:** See `PHASE_101_GITHUB_RECONCILIATION.md` through `PHASE_110_FINAL_ENGINEERING_CERTIFICATION.md`.


---

## Phase 111–120 Addendum (2026-12-24)

- **Status / Verdict:** **`NO-GO`** (production release blocked by external runtime, signing, Firestore governance, Git reconciliation, and sandbox credential gates).
- **Safe Remediation Completed (Phase 114):**
  - `app/services/backup.py`: Upgraded `_pg_backup(destination)` to atomic `0600` sibling temp file (`tempfile.mkstemp`) + empty-output guard + `os.replace()` + own-temp cleanup only (`_unlink_quietly`).
  - `tests/test_backup_security.py`: Updated existing backup tests to `--file` semantics (`0o600` mode, zero leftover `.*.tmp`) and added `test_pg_backup_atomic_replacement_and_empty_output_guard` (`13` total pytest functions).
- **Key Verified Results:** `npm run test:server` `12/12`, `test:adapters` `51/51`, `test:unit` `69/69` (`132/132` local Node `v22.24.0`), `compile_applet` PASS, `lint_applet` PASS, `compileall` PASS, `py_compile` PASS, isolated stdlib AST `_pg_backup` checks `7/7` (NOT pytest), `test_apk_validator.py` `9/9`, `test_validate_repository_structure.py` `5/5`, `validate_repository_structure.py --fail-on-review` `PASS`, Android XML `5/5`.
- **Reports Created:** `PHASE_111_GITHUB_RECONCILIATION.md` through `PHASE_120_FINAL_ENGINEERING_CERTIFICATION.md`.
- **Safety:** No commit/push/merge/tag/release/deploy; no Firestore rules deploy; unresolved admin email untouched; `LICENSE` untouched; `isMinifyEnabled = false` preserved.


---

## Phase 121–170 Addendum (2026-12-24)

- **Program Completed:** 50-phase verification program (`PHASE_121`–`PHASE_170`) executed across Groups A–E.
- **Final Verdict:** **`NO-GO`** (production release blocked by external runtime, signing, Firestore governance, GitHub provenance, and sandbox credential gates).
- **New Evidence:** Direct `npm audit` identified `4` moderate build-time advisories (`glob`/`minimatch` via `vite-plugin-pwa -> workbox-build`; no blind downgrade). Confirmed `app/api/routes/` explicit role guards, `app/services/payments.py` `.with_for_update()` + `idempotency_key` + `Decimal`, `app/config.py` cookie/CSRF settings, `BiometricStorage.kt` (`EncryptedSharedPreferences`), `CookieJar.kt` (in-memory only), `AndroidManifest.xml` (only `.MainActivity` exported, 3 minimal permissions), and `10`-integration sandbox matrix.
- **Reports Created:** `PHASE_121_REPOSITORY_BASELINE.md` through `PHASE_170_FINAL_50_PHASE_CERTIFICATION.md` (`50` files).


---

## Global Secret Centralization Addendum (2026-12-24)

- **Verdict:** **`B. COMPLETE — OWNER ACTION REQUIRED`** (all locally actionable secret centralization, validation, redaction, leak scanning, and claim-based admin tooling completed and verified; external CI/credentials/approvals remain open).
- **Implemented:** `serverEnv.ts` (wired into `server.ts`), `app/config.py` (`_env_bool` redaction + `validate_runtime_config`), `app/services/mail.py` (removed `os.environ.get` bypasses), `app/services/two_factor_crypto.py` (respect explicit Flask config before env fallback), `scripts/check_secrets.py` + `tests/test_check_secrets.py`, `tests-node/server-env.test.ts` (wired into `test:server`), `scripts/set_firebase_admin_claim.py`, `docs/security/firestore-admin-claims.rules.proposed`, `.env.test.example`, and `docs/security/GLOBAL_SECRET_MANAGEMENT_REPORT.md`.
- **Verified:** `compile_applet` PASS, `lint_applet` PASS, `npm test` **`135/135` PASS** (Node `v22.24.0`), `check_secrets.py --scan-dist` **`PASS`** (`0` confirmed findings, `3` allowlisted redacted), `test_check_secrets.py` `6/6`, `test_validate_repository_structure.py` `5/5`, `test_apk_validator.py` `9/9`, structure gate `PASS`.


---

## WP-01 to WP-50 — Final Owner-Action Closure & Production Certification Update (2026-12-24)

- **Owner-Action Register created:** `docs/repair/OWNER_ACTION_REGISTER.md` (`OA-01` through `OA-16`).
- **Real defects closed in this checkout:**
  - `requirements-dev.txt` + `.github/workflows/ci.yml:60`: pinned `ruff==0.17.0` (eliminated unpinned bare `ruff` drift in CI).
  - `.env.example`: removed duplicate `HOST=` line (`78` unique keys, `0` duplicates).
  - `.env.test.example`: created dummy-only test template (`28` unique keys, `0` real secrets; previously reported present but missing from checkout).
- **Critical new finding flagged (NOT deleted without approval):** `android-ci.yml`, `android-emulator-e2e.yml`, and `android-release.yml` appear imported from another project (`com/omega/nexora/Brand.java`) and reference **29 missing script/test paths** (`scripts/security-gate.sh`, `validate-supabase-migrations.mjs`, `verify-release-signing.sh`, etc.). Tracked as `OA-02`.
- **Final Verdict (per strict rubric):** **`C. NOT COMPLETE`** (due to foreign broken Android workflows `OA-02` plus external/missing-toolchain blockers `OA-01`, `OA-03`–`OA-16`). Do **not** label as production-ready.


---

## Addendum (2026-12-24) — Unified AI ChatGPT-Style Assistant
- Implemented unified Flask orchestration (`/app/ai/core/{intents,orchestrator}.py`), versioned `/api/v1/ai/*` blueprint (`/app/api/routes/ai.py`), additive migration `20261105_01_unified_ai_assistant.py` (36 total revisions, single head `20261105_01`), auxiliary Express `GET /api/gemini/capabilities` + redaction helpers, and ChatGPT-style React UI (`SafeMarkdown.tsx`, `UnifiedAiChat.tsx`, updated `AIAssistantDrawer.tsx` & `AICopilotFAB.tsx`).
- Full report: `docs/architecture/UNIFIED_AI_ASSISTANT_REPORT.md`.
- Truthful verdict: **`B`** (all runnable checks pass; Flask `pytest`, `ruff`, PG migration runtime, ClamAV, and live provider calls remain `BLOCKED`).


## 2026-12-24 — Database-First Hybrid AI Intelligence Engine Upgrade

- **Status:** Implemented (Verdict: **B — IMPLEMENTED, OWNER ACTION REQUIRED**).
- **Summary:** Extended the existing unified Flask + React AI assistant into a Database-First Hybrid AI system (`app/ai/core/credit_guard.py`, `app/ai/core/hybrid.py`, `app/ai/knowledge.py`) wired into `marketplace_tools.py`, `seller.py`, `admin_tools.py`, `orchestrator.py`, `provider.py`, `logging.py`, `app/api/routes/ai.py`, `src/lib/unifiedAiEngine.ts`, `src/lib/unifiedAiApi.ts`, and `src/components/UnifiedAiChat.tsx`. Added admin-only `GET /api/v1/ai/metrics`. See `docs/architecture/DATABASE_FIRST_HYBRID_AI_REPORT.md`.
- **Owner action required:** Run `pytest` integration tests, `ruff`, and staging PostgreSQL/provider validation in an environment with Python dependencies installed.


## 2026-12-24 — Omega-Class Advanced Offline AI Extension (Verdict B)

- Added pure-stdlib offline intelligence package `app/ai/offline/` wiring all 17 named services, 56-language honest capability registry, CPU-only model registry, bounded document analyzer, RBAC workflow planner, and resource guard.
- Wired `offline_ai_orchestrator` additively into `app/ai/core/orchestrator.py` and added `/api/v1/ai/offline/{languages,models,translate,analyze-text}` in `app/api/routes/ai.py`.
- Added client modules `src/lib/offlineLanguageRegistry.ts` and `src/lib/offlineVoice.ts` and extended `src/components/UnifiedAiChat.tsx` with browser-native TTS read-aloud/stop/repeat/auto-read/speed/56-language selector, barge-in stop, RTL message rendering, and local math/discount/phrase fallback.
- Report: `docs/architecture/ADVANCED_OFFLINE_AI_REPORT.md`. Verdict: **B — IMPLEMENTED, OWNER ACTION REQUIRED** (container lacks `pytest`/`flask`/`ruff`/PostgreSQL/optional Whisper, Piper, Tesseract, NLLB weights).

---

## 2026-12-24 — Autonomous Marketplace AI + Smart Address (additive)

- Added saved-address book (`customer_saved_addresses`, migration `20261224_01`) with owner-scoped CRUD/API and natural-language parsing; Google Maps geocoding fails closed when unconfigured (status B: owner credentials required).
- Added autonomous shopping engines (list parsing, stock verification, order preview, one-YES confirmation via single-use `AIPendingAction`, order cancel/reorder, delivery tracking, navigation allowlist, honest asynchronous human-support handoff).
- Tests: `tests/test_addresses_api.py` + `tests/test_autonomous_shopping.py` (17 passed). Existing suites 53 passed (1 pre-existing conftest `login_admin` fixture error in `tests/test_orders.py`).
- Reports: `docs/architecture/AUTONOMOUS_MARKETPLACE_AI_REPORT.md`, `docs/architecture/SMART_ADDRESS_AI_LOCATION_REPORT.md`.

---

## 2026-12-24 — Ultimate 100-Feature Offline-First AI Slice (append-only)
- Added read-only marketplace intelligence slice: `app/services/marketplace_intelligence.py`, `app/api/routes/intelligence.py` (11 endpoints under `/api/v1/intelligence/*`), 5 read-only customer tools in `app/ai/marketplace_tools.py`, and `tests/test_marketplace_intelligence.py` (8 passed).
- Covered: budget search, cheapest available listings, same-category alternatives, product comparison, approved-review sentiment, honest delivery estimate, failed-delivery exceptions, staff-only suspicious-order rules, honest voice/text language matrix, seller low-stock alerts, watchlist status.
- Repaired broken pytest harness fixtures in `tests/conftest.py`, `tests/test_unified_ai.py`, `tests/test_hybrid_ai_integration.py` without weakening assertions.
- No new migration (head remains `20261224_01`); no frontend/Android changes; no commit/push/deploy.
- Reports: `docs/architecture/ULTIMATE_100_FEATURE_IMPLEMENTATION_REPORT.md` and the 9 required prompt reports. Verdict: **C — PARTIALLY COMPLETE** (#29, #40, #48, #75, #87, #94 missing; live providers/Maps/voice blocked).


---

## 2026-12-25 — Offline AI Recovery Update (Verdict: B — Partially Working)
- Completed root-cause investigation (`docs/architecture/OFFLINE_AI_FAILURE_ROOT_CAUSE_REPORT.md`), recovery (`docs/architecture/OFFLINE_AI_RECOVERY_REPORT.md`), and verification (`docs/testing/OFFLINE_AI_RUNTIME_VERIFICATION_REPORT.md`).
- Fixed Python Offline AI core (`app/ai/offline/{nlu,capabilities,orchestrator,__init__}.py`, `app/ai/knowledge.py`, `app/ai/marketplace_tools.py`, `app/ai/core/orchestrator.py`, `app/api/routes/ai.py`), added live Express `/api/v1/ai/*` runtime (`serverOfflineAI.ts`, mounted in `serverMarketplace.ts`), and fixed frontend offline-first routing (`src/lib/unifiedAiEngine.ts`, `src/lib/unifiedAiApi.ts`, `src/components/UnifiedAiChat.tsx`).
- Gate status: Do NOT advance the remaining 100 feature groups until owner runs live Flask/PostgreSQL verification to promote Offline AI from Verdict **B** to **A**.


---

## Append-Only Update — 2026-12-25: Offline AI Runtime Certification & Universal AI Brain Integration

- **Verdict:** **B — Partially Verified** (honest verdict; Flask, PostgreSQL, `pip`, `pytest`, `ruff`, Ollama, `llama-server`, and `.gguf` weights are absent in container).
- **Completed:** Authority boundary & fail-closed `FLASK_BACKEND_URL` proxy in `serverOfflineAI.ts`, removed hardcoded `offline_ai: true` claims in `app/api/routes/ai.py` and `serverOfflineAI.ts`, cross-platform non-secret `safe_status()` in `app/ai/core/local_llm.py`, Bangla/Banglish/English NLU + canonical synonym mapping + Maps grounding protection, RBAC routing fix for `"stock summary report"` across all scopes, expanded Python (8/8 PASS) and Node (5/5 PASS) suites, and 6 certification reports under `docs/architecture/`, `docs/security/`, and `docs/testing/`.
- **Next Gate to Reach Verdict A:** Execute full Flask + PostgreSQL + Alembic (`40` migrations) + `pytest` + `ruff` verification in a provisioned Python/PostgreSQL environment.
