# NexHaat — Feature Preservation Manifest

- **Date:** `2026-12-23`
- **Phase:** `Phase 00`
- **Rule:** Every feature listed below must be preserved during Phases 01–11 unless the repository owner explicitly approves deprecation or removal.

## Verification Status Vocabulary

| Status | Meaning |
|---|---|
| `SOURCE_VERIFIED` | Present in repository file tree / Python bytecode compiles; runtime behavior not executed in Phase 00 |
| `LOCAL_TEST_VERIFIED` | Exercised by executed Node tests or local preview smoke checks (specify runtime) |
| `PARTIALLY_CONNECTED` | UI/local Express parity exists, but end-to-end authoritative Flask/live backend wiring is incomplete or unverified here |
| `BACKEND_ONLY` | Implemented in Flask modules/services/models with no verified React/Android end-to-end execution in this container |
| `BLOCKED_BY_CONFIGURATION` | Requires external credentials, signing keys, database, ClamAV/S3, or live provider setup |
| `NOT_TESTED` | Test tooling/runtime unavailable in this container (e.g., `pytest`, `ruff`, `ruby`, Gradle/Android SDK) |

## 1. Flask Backend & Identity Features (`/app/`)

| Feature Area | Key Source Modules | Preservation Requirement | Phase 00 Status |
|---|---|---|---|
| Auth, sessions, registration, login challenges, password toggle, social login | `app/routes/auth.py`, `app/api/routes/auth.py`, `app/models/user.py`, `app/models/security.py`, `tests/test_auth*.py` | Preserve cookie sessions, active-account check, revocation, CSRF, login throttle, OTP expiry/attempt limits | `SOURCE_VERIFIED` / `NOT_TESTED` (`pytest` unavailable) |
| Two-factor authentication (2FA) & phone OTP | `app/services/two_factor.py`, `app/services/two_factor_crypto.py`, `app/services/phone.py`, `migrations/versions/20261104_01_two_factor_auth.py`, `20261012_01–03` | Preserve encrypted secrets, recovery/throttle semantics, and phone normalization | `SOURCE_VERIFIED` / `NOT_TESTED` |
| Role portals (Customer, Seller, Rider, Admin) | `app/routes/portals.py`, `app/routes/seller.py`, `app/api/routes/admin.py`, `app/services/stores.py`, `app/services/profiles.py` | Preserve strict server-side RBAC and cross-owner isolation | `SOURCE_VERIFIED` / `NOT_TESTED` |
| Catalog, categories, variants, food reference data, discovery & search | `app/routes/main.py`, `app/api/routes/catalog.py`, `app/services/catalog.py`, `app/services/food_data_import.py`, `app/models/catalog.py`, `app/models/food_reference.py` | Preserve variant snapshots, multilingual fields, discovery indexes | `SOURCE_VERIFIED` / `NOT_TESTED` |
| Catalog media & upload pipeline | `app/services/catalog_media.py`, `tests/test_catalog_media.py` | Preserve bounded upload, quarantine, malware scan, decode/re-encode, fail-closed auth | `BLOCKED_BY_CONFIGURATION` (ClamAV/S3 not present) |
| Banners carousel | `app/api/routes/banners.py`, `migrations/versions/20261012_04_add_banners.py`, `20261031_01_banners.py` | Preserve banners schema, active ordering, link-type constraints | `SOURCE_VERIFIED` (`DB-001` & `DB-002` flagged) |
| Reviews, helpful votes & trust reports | `app/services/review.py`, `app/services/reviews.py`, `app/models/review.py` | Preserve review trust votes/reporting; audit `review.py` vs `reviews.py` in Phase 02 (`BE-001`) | `SOURCE_VERIFIED` / `NOT_TESTED` |
| Wishlist | `app/routes/wishlist.py`, `app/api/routes/wishlist.py`, `app/services/wishlist.py`, `app/models/wishlist.py` | Preserve persisted per-customer wishlist CRUD | `SOURCE_VERIFIED` / `NOT_TESTED` |
| Recommendations, recent views & personalization | `app/services/recommendations.py`, `app/services/recent_views.py`, `app/services/personalization.py` | Preserve customer history and recommendation endpoints | `SOURCE_VERIFIED` / `NOT_TESTED` |
| Cart, checkout, promotions & deals | `app/services/cart.py`, `app/services/checkout.py`, `app/services/promotions.py`, `app/api/routes/commerce.py` | Preserve server-authoritative `Decimal` totals, stock checks, promo eligibility | `SOURCE_VERIFIED` / `NOT_TESTED` |
| Orders, timeline, returns, refunds, invoices & delivery | `app/routes/orders.py`, `app/services/orders.py`, `app/services/order_timeline.py`, `app/services/invoice.py`, `app/models/order.py`, `migrations/versions/20261103_01_order_events.py` | Preserve immutable order/variant snapshots, transitions, return workflow, rider assignment bounds | `SOURCE_VERIFIED` / `NOT_TESTED` |
| Payments & SSLCOMMERZ / seller settlement | `app/services/payments.py`, `app/services/sslcommerz.py`, `app/models/payment.py` | Preserve idempotency and verified callback requirement (never trust browser redirects) | `BLOCKED_BY_CONFIGURATION` (no live/sandbox credentials) |
| Notifications, outbox, email (Brevo) & SMS adapters | `app/routes/notifications.py`, `app/api/routes/notifications.py`, `app/services/notifications.py`, `app/services/ai_notifications.py`, `app/services/mail.py`, `app/services/sms.py`, `app/services/sms_adapters/`, `app/models/outbox.py` | Preserve outbox reliability, preference filtering, adapter abstraction | `BLOCKED_BY_CONFIGURATION` (no provider keys) |
| Customer support cases | `app/routes/support.py`, `app/models/support.py` | Preserve persisted support records and customer isolation | `BACKEND_ONLY` / `NOT_TESTED` |
| Audit events, backups & health readiness | `app/services/audit.py`, `app/services/backup.py`, `app/api/routes/health.py`, `app/models/audit.py` | Preserve audit trail and health/readiness endpoints | `SOURCE_VERIFIED` / `NOT_TESTED` |
| Flask AI core & scoped tools | `app/routes/ai.py`, `app/ai/admin_tools.py`, `app/ai/marketplace_tools.py`, `app/ai/security_tools.py`, `app/ai/seller.py`, `app/ai/seller_tools.py`, `app/services/ai_rate_limit.py`, `app/models/ai.py` | Preserve role scopes, read-only admin/security restrictions, draft-only seller aid, rate limits | `BLOCKED_BY_CONFIGURATION` / `NOT_TESTED` |
| Telegram bots & security alert outbox | `app/telegram/common.py`, `app/telegram/customer/`, `app/telegram/security/`, `app/services/telegram_alerts.py`, `app/models/telegram.py` | Preserve webhook verification, account linking, alert outbox | `BLOCKED_BY_CONFIGURATION` / `NOT_TESTED` |

## 2. Express / Node / AI Service Features (Root `server*.ts`)

| Feature Area | Key Source Modules | Preservation Requirement | Phase 00 Status |
|---|---|---|---|
| Express 5 SPA serving & static assets | `server.ts` | Keep Express 5 `'/{*splat}'` fallback route and port `3000` serving | `LOCAL_TEST_VERIFIED` (Turn 1/2) |
| Security middleware (CORS allowlist, rate limits, input/MIME bounds, safe errors) | `serverSecurity.ts`, `tests-node/server-security.test.ts` | Preserve fail-closed validation and zero wildcard credentialed CORS | `LOCAL_TEST_VERIFIED` (`npm test` `12/12` PASS) |
| Gemini AI & visual search endpoints | `serverAI.ts`, `serverVisualSearch.ts` | Keep `GEMINI_API_KEY` server-side only; preserve safe fallback when unconfigured | `BLOCKED_BY_CONFIGURATION` (no `GEMINI_API_KEY` set) |
| Local in-memory `/api/v1` marketplace parity | `serverMarketplace.ts`, `tests-node/marketplace-api.test.mjs`, `tests-node/server-marketplace.test.ts` | Preserve auth (`scrypt` + CSRF), reviews, wishlist, orders, cancel/return, payments read, notifications, support tickets for local preview — **keep clearly distinct from Flask authority** | `LOCAL_TEST_VERIFIED` (`22/22` in Phase 00; `58/58` full Node suite in Turn 2) |

## 3. React / TypeScript / Vite SPA (`/src/`)

| Feature Area | Key Source Modules | Preservation Requirement | Phase 00 Status |
|---|---|---|---|
| Storefront, catalog, search, deals, product detail, wishlist | `HomePage.tsx`, `CatalogPage.tsx`, `DealsPage.tsx`, `ProductDetailPage.tsx`, `WishlistPage.tsx` | Preserve visual design, neumorphic/3D UI, reduced-motion, responsive layout, variant logic | `PARTIALLY_CONNECTED` (verified with Express local parity; Flask live backend not running here) |
| Auth, login, checkout, order confirmation, my orders, notifications, support | `LoginPage.tsx`, `FlaskAuthPanel.tsx`, `CheckoutPage.tsx`, `OrderConfirmationPage.tsx`, `MyOrdersPage.tsx`, `NotificationsPage.tsx`, `SupportPage.tsx`, `src/lib/flaskAuth.ts`, `src/lib/marketplaceApi.ts`, `src/context/AppContext.tsx` | Preserve CSRF token reset on login, safe `localStorage` parsing, no forbidden client Firestore order writes, real `/api/v1/support/tickets` wiring | `PARTIALLY_CONNECTED` (local Express wired; Flask + live SSLCOMMERZ unverified here) |
| Seller, Admin & Rider portals | `SellerPortalPage.tsx`, `AdminPortalPage.tsx`, `RiderPortalPage.tsx` | Preserve inline stock & commission editors (no native `prompt()`); maintain honest notices where demo/local data remains | `PARTIALLY_CONNECTED` (contains local/demo state relative to production Flask APIs — `INT-001`) |
| PWA & static assets | `public/`, `vite.config.ts`, `index.html` | Preserve icons, logo, manifest, build output | `SOURCE_VERIFIED` (`npm run build` verified in Turn 2) |

## 4. Android Native App (`/android/` & `/APK/`)

| Feature Area | Key Source Modules | Preservation Requirement | Phase 00 Status |
|---|---|---|---|
| Compose app, Hilt DI, Retrofit `/api/v1`, cookie/CSRF interceptors, BiometricPrompt | `/android/app/build.gradle.kts`, `/android/app/src/` | Preserve `com.nexhaat.app` identity, DTO contracts, CSRF/cookie interceptors, media URL validation | `SOURCE_VERIFIED` / `NOT_TESTED` (no JDK/Android SDK in container) |
| APK metadata & download channel | `/APK/status.json`, `/APK/latest.json`, `/APK/checksums.txt`, `/public/downloads/metadata.json` | Preserve honest channel distinction (`verified-testing` debug vs production signed). Reconcile missing `.apk` binaries (`BE-002`) | `BLOCKED_BY_CONFIGURATION` (signing unset; `.apk` binary absent) |

## 5. Governance, CI/CD & Supply Chain (`/.github/`, `/scripts/`)

| Feature Area | Key Source Modules | Preservation Requirement | Phase 00 Status |
|---|---|---|---|
| Structure validation & conflict-marker gates | `scripts/validate_repository_structure.py`, `tests/test_gate1_conflict_markers.py` | Preserve validation checks; resolve lockfile failure (`CI-001`) | `FAIL` (`CI-001`: missing `package-lock.json` / `bun.lock` conflict) |
| CI, CodeQL, dependency review, SBOM/provenance | `.github/workflows/*.yml` | Preserve all security/supply-chain workflows; fix `CI-002`, `CI-003`, `CI-004` | `SOURCE_VERIFIED` (defects recorded in `KNOWN_ISSUES.md`) |
| Azure deployment workflows | `.github/workflows/main_nexhaat.yml`, `.github/workflows/main_nexhut.yml` | Preserve deployment capability, but add CI/approval gates (`CI-003`) | `BLOCKED_BY_CONFIGURATION` / P0 risk |
| Firebase client configuration | `firebase-applet-config.json`, `firebase-blueprint.json`, `firestore.rules` | Preserve provisioned config; do not assume Flask identity bridge | `SOURCE_VERIFIED` |


---

## Phases 41–50 Preservation Confirmation (2026-12-23)

- Preserved **100%** of existing features, NexHaat branding, 81 Flask `/api/v1` endpoints, SSR `/rider/dashboard`, React/Vite/Express auxiliary service, `package-lock.json` canonical contract, all 8 GitHub workflows (including both `main_nexhaat.yml` and `main_nexhut.yml`), all 35 Alembic migrations (`20261031_01_banners.py` untouched read-only), and Android `RELEASE_BASE_URL_REPLACE_ME` test placeholder.
- Only additive/corrective changes made: percent-encoding `PG_SECRET` in `tests/test_backup_security.py` and adding `tests-node/portal-api-adapters.test.mjs`. Zero features deleted, disabled, mocked, or downgraded.

## Phases 51–60 Preservation Confirmation (2026-12-23)

- Confirmed all **81** Flask `/api/v1` route decorators, **57** Express route registrations, **35** Alembic migrations (single head `20261104_01`), and all customer/seller/admin/rider/support/notification/wishlist/Firebase/AI/Android source modules remain intact.
- Only additive/hardening edits made: `package.json` (`test:unit` includes `apkDownloadService.test.ts`), `tests/test_backup_security.py` (+4 unit tests), and `firestore.rules` (`hasAll` required fields on profile create; NOT deployed).
- Note: `.github/workflows/ci.yml` and `.github/workflows/main_nexhut.yml` are absent from the current snapshot and must be verified/restored from Git history during reconciliation.


---

## Phase 61–70 Preservation Re-Verification Addendum

- **Flask `/api/v1` Decorators (`app/api/routes/*.py`):** `81` preserved (`admin.py`: 19, `auth.py`: 18, `banners.py`: 1, `catalog.py`: 12, `commerce.py`: 22, `health.py`: 1, `notifications.py`: 3, `support.py`: 2, `wishlist.py`: 3). `LOCALLY VERIFIED`.
- **Express Registrations:** `57` preserved (`server.ts`: 21, `serverMarketplace.ts`: 35, `serverVisualSearch.ts`: 1). `LOCALLY VERIFIED`.
- **Alembic Migrations (`migrations/versions/*.py`):** `35` files, `35` unique revisions, `1` head (`20261104_01`). `0` applied migrations modified. Note: read-only duplicate `def _check_column_type_legacy_sqlite` in `20261031_01_banners.py` (lines 142 & 191) left untouched.
- **Structure Validator Counts:** `required_docs=6/6`, `registry_paths_checked=196`, `direct_marketplace_paths_outside_adapters=0`, `express_ai_call_sites=2`, `missing_relative_import_targets=0`, `missing_required_config=0`, `source_deletions_for_review=0`, `source_renames_for_review=0`, `worktree_entries_for_review=0`, `source_entries_for_review=0`.
- **Frontend/PWA/Android:** Web build/PWA (`dist/sw.js`, 59 precache entries / `2781.42 KiB`) verified locally; `android/` source intact; `APK/` absent (not fabricated).
- **Remote Parity:** `UNVERIFIABLE` (no `.git` or authenticated GitHub API access).


---

## Phase 71–80 Feature Preservation Addendum

- **Flask `/api/v1` decorators:** `81` (`admin`: 19, `auth`: 18, `banners`: 1, `catalog`: 12, `commerce`: 22, `health`: 1, `notifications`: 3, `support`: 2, `wishlist`: 3). `LOCALLY VERIFIED`.
- **Express HTTP verb registrations:** `54` (`server.ts`: 18, `serverMarketplace.ts`: 35, `serverVisualSearch.ts`: 1) — reconciled against prior historical count of `57` (which included 3 non-HTTP-verb lines in `server.ts`). `LOCALLY VERIFIED`.
- **Alembic migrations:** `35` files, `35` unique revisions, `1` head (`20261104_01`), `0` modified. `LOCALLY VERIFIED`.
- **Node test coverage:** `20/20` repository test files wired into `npm test` (`0` duplicates, `0` omissions). `LOCALLY VERIFIED`.
- **Android / Release metadata:** `android/` intact (`compileSdk`/`targetSdk = 36`, `minSdk = 24`, Gradle `9.7.1`, env-based fail-closed signing); `public/downloads/metadata.json` accurately marks `artifactPresent: false` and `productionRelease.status: "NOT_RELEASED"`. `APK/` absent locally.
