# NexHaat Phase 20 — Backend Certification Report

## Scope
Authoritative Flask marketplace backend (`app/api/routes/`, `app/routes/`, `app/services/`) and local Express parity (`serverMarketplace.ts`).

## Phase 19 & Phase 20 Changes Applied
1. **`app/api/routes/support.py` (Hardened):**
   - Added validated pagination (`page >= 1`, `1 <= limit <= 100`, `422` on invalid input) returning `data: { tickets: [...] }` and top-level `pagination: { page, limit, total }` for backward compatibility with `src/lib/marketplaceApi.ts`.
   - Added 60-second content-based duplicate-submission idempotency (`_find_recent_duplicate`) scoped by `user_id`, `subject`, `category`, `status == "open"`, and initial message body with UTC normalization for naive SQLite datetimes. No DB migration required.
   - Wrapped DB queries and commit in `try ... except SQLAlchemyError:` with `db.session.rollback()` and safe `500` `INTERNAL_ERROR` response (zero stack/SQL leakage).
   - Preserved customer role check (`401`/`403`), owner isolation, and best-effort `notify()` strictly after `db.session.commit()`.
2. **`app/routes/support.py` (Bug Fix):**
   - Moved `notify()` after `db.session.commit()` at lines `93-100` so a notification failure cannot silently roll back a staff reply (because `app/services/notifications.py:notify()` commits/rolls back internally).
3. **`app/api/routes/commerce.py` (Input Validation Fix):**
   - Rejected `bool` and non-integer `variant_id` at line `113` (preventing Python `True == 1` variant matching).
   - Rejected `bool` and non-integer `stock_quantity` at line `525`.
4. **`serverMarketplace.ts` (Express Parity):**
   - Aligned `GET /api/v1/support/tickets` pagination (`page`, `limit <= 100`, `422` on invalid) and `POST /api/v1/support/tickets` optional `category` validation plus 60-second duplicate-submit idempotency.
   - Preserved existing `message.length >= 10` contract verified by `tests-node/server-marketplace.test.ts`.
5. **Regression Tests Expanded:**
   - `tests/test_support_api.py`: added pagination, empty results, invalid pagination, duplicate submit, `SQLAlchemyError` rollback safety, and CSRF enforcement tests.
   - `tests-node/server-marketplace.test.ts`: added category validation, duplicate-submit idempotency, pagination validation, and cross-user isolation tests.

## Route Inventory & Status
| Surface | Files | Status | Notes |
| --- | --- | --- | --- |
| Auth / Session / 2FA / OTP | `app/api/routes/auth.py`, `app/routes/auth.py` | COMPLETE (code) / BLOCKED (`pytest`) | `MAX_PASSWORD_LENGTH`, throttle, `hmac.compare_digest`, `session.clear()` |
| Catalog / Search / Banners | `app/api/routes/catalog.py`, `app/api/routes/banners.py` | COMPLETE (code) / BLOCKED (`pytest`) | Pagination, active category & moderation filtering |
| Cart / Checkout / Orders | `app/api/routes/commerce.py`, `app/services/checkout.py`, `app/services/orders.py` | COMPLETE (code) / BLOCKED (`pytest`) | Server-authoritative prices, stock locking, `Decimal`, `bool` guards added |
| Wishlist | `app/api/routes/wishlist.py` | COMPLETE (code) / BLOCKED (`pytest`) | `bool` `product_id` guard in place (`API-001`) |
| Notifications | `app/api/routes/notifications.py`, `app/services/notifications.py` | COMPLETE (code) / BLOCKED (`pytest`) | Owner-scoped read/read-all; best-effort internal commit |
| Support Tickets API | `app/api/routes/support.py`, `app/routes/support.py` | COMPLETE (code) / BLOCKED (`pytest`) | Pagination, 60s idempotency, rollback safety, post-commit `notify()` |
| Admin API | `app/api/routes/admin.py` | COMPLETE (code) / BLOCKED (`pytest`) | `_admin()` role checks, `_paged()`, audit logging, refund/payout hooks |
| Health | `app/api/routes/health.py` | COMPLETE (code) | Liveness/readiness routes present |

## Verification Status
- `python3 -m compileall -q app migrations tests run.py wsgi.py scripts`: **PASS**
- `node --import tsx --test tests-node/*.test.ts tests-node/*.test.mjs src/lib/authValidation.test.ts src/lib/priceAlerts.test.ts`: **PASS (67/67)**
- `pytest` runtime execution of `tests/test_support_api.py` and full Flask suite: **BLOCKED** (`pytest` not installed in container).
