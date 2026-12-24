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
