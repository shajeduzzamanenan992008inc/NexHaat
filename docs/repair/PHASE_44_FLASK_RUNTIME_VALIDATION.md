# Phase 44 — Python / Flask Runtime Validation

**Date:** 2026-12-23
**Verdict:** `BLOCKED` for live runtime tests (`pytest`/`ruff`/`flask`/`sqlalchemy` absent); **STATIC VERIFIED** for syntax and route/contract review.

## 1. Scope
Distinguish strictly between static checks achievable in this container and runtime validation requiring Python dependencies. Audit `/api/v1/support/tickets`, SSR support routes, `/api/v1/auth/*`, portal routes (`/api/v1/seller/*`, `/api/v1/admin/*`, Rider SSR), and notification error handling.

## 2. Files Inspected
- `/app/api/routes/support.py`
- `/app/routes/support.py`
- `/app/api/routes/auth.py`
- `/app/services/notifications.py`
- All files under `/app/api/routes/` (route decorator inventory)
- `/app/routes/portals.py` (`rider_dashboard` check)

## 3. Files Modified
None in Flask application code during Phase 44. (See Phase 45 for the `/tests/test_backup_security.py` URI-encoding fix.)

## 4. Exact Changes
None in Flask runtime modules.

## 5. Commands Executed
- `python3 -m compileall -q app migrations tests run.py wsgi.py scripts`
- Python regex inventory of all route decorators under `app/api/routes/*.py`
- `grep -rnE '/api/v1/rider|rider_api' app/`
- `grep -rnE 'rider/dashboard|def rider_' app/routes/`

## 6. Actual Results
- **API Route Inventory (static):** **81** total `@*_api` route decorators under `app/api/routes/`:
  - `admin.py`: 19 (`dashboard`, `users`, `sellers`, `categories`, `products`, `orders`, `reviews`, `payments`, `approve-risk`, `refunds/<id>/refresh`, `sellers/<id>/payouts`)
  - `auth.py`: 18 (`csrf`, `register`, `register/verify`, `login`, `logout`, `me`, `admin/code`, `admin/verify`, `forgot-password`, `reset-password`, `social-login`, `2fa/*`)
  - `banners.py`: 1
  - `catalog.py`: 12
  - `commerce.py`: 22 (14 customer + 8 `/seller/*`)
  - `health.py`: 1
  - `notifications.py`: 3
  - `support.py`: 2 (`GET/POST /support/tickets`)
  - `wishlist.py`: 3
  - **Rider JSON API:** **NONE** (`NO_RIDER_JSON_API`). Server-rendered `/rider/dashboard` exists at `app/routes/portals.py:127`.
- **Support Tickets API (`/app/api/routes/support.py`) — static verification:**
  - Auth/role isolation: `_customer()` returns `401 UNAUTHENTICATED` when signed out, `403 FORBIDDEN` for non-customer roles.
  - Ownership isolation: `list_support_tickets()` filters by `SupportConversation.user_id == user.id`.
  - Pagination validation: `_parse_pagination()` rejects non-integers, `page < 1`, and `limit` outside `1..100` (`422`).
  - Input validation: enforces JSON object, string types, subject `3..160`, message `1..5000`, allowed `_CATEGORIES`.
  - Duplicate prevention: 60-second window (`_DUPLICATE_WINDOW_SECONDS`) with UTC normalization (`_normalize_utc`) comparing `subject`, `category`, `status == "open"`, and initial message `body`.
  - Error handling: `SQLAlchemyError` triggers `db.session.rollback()` and returns safe `500 INTERNAL_ERROR` on both GET and POST.
  - Post-commit notifications: `notify()` runs after `db.session.commit()` and catches all exceptions internally (`app/services/notifications.py:22-35`, rolling back and returning `None`), so notification failures cannot convert a committed `201` into a `500`.
- **SSR Support Routes (`/app/routes/support.py`) — static verification:**
  - Customer/staff role checks enforced; staff reply calls `notify()` post-commit (`lines 93-100`).
- **Auth API (`/app/api/routes/auth.py`) — static verification:**
  - `GET /auth/csrf` issues Flask-WTF token; `login` throttles failures, enforces active accounts & role allowlist, supports 2FA challenge (`202`), clears session before challenge; `admin/code` + `admin/verify` restrict to active `admin` accounts; `social-login` fails closed (`503 SOCIAL_LOGIN_UNAVAILABLE`); `2fa/regenerate-backup-codes` & `2fa/disable` require password or TOTP re-auth.
- **Byte-compilation:** `compileall` exited `0`.

## 7. Test Counts / Exit Codes
- `python3 -m compileall -q app migrations tests run.py wsgi.py scripts`: `exit 0`.
- `pytest` / `ruff` / `flask db heads`: **NOT RUN** (tools missing).

## 8. Blocked Checks & Reasons
- `python -m pytest -q`: **BLOCKED** (`pytest`, `flask`, `sqlalchemy`, `pip` not installed).
- `python -m ruff check .`: **BLOCKED** (`ruff` not installed).
- Live HTTP runtime testing of CSRF, sessions, rate limiting, and SQLAlchemy rollbacks: **BLOCKED** (Flask runtime unavailable).

## 9. Security Impact
Static review confirmed fail-closed auth (`social-login` returns `503`), session revocation (`auth_version += 1` on password reset and 2FA changes), strict role checks, and safe rollback/error envelopes.

## 10. Feature-Preservation Confirmation
All 81 Flask `/api/v1` endpoints and SSR support/portal routes preserved unchanged.

## 11. Remaining Owner Actions
1. Run `python -m pytest -q`, `python -m ruff check .`, and `python -m flask --app run.py db heads` in CI or a Python 3.11–3.14 venv with `requirements-dev.txt`.
2. Reconcile `runtime.txt` (`python-3.14`) with `pyproject.toml` (`requires-python = ">=3.11,<4.0"`).
