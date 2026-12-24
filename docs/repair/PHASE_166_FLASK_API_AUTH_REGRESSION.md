# PHASE 166 — Flask API Authorization Regression

**Date:** 2026-12-24  
**Repository:** `https://github.com/shajeduzzamanenan992008inc/NexHaat.git`  
**Branch Target:** `main`  
**Status:** `PARTIALLY_VERIFIED`

## Evidence & Findings

Static inspection across `app/__init__.py`, `app/config.py`, `app/api/__init__.py`, and `app/api/routes/*.py` (`81` API route decorators):
- Global `csrf.init_app(app)` enabled in `app/__init__.py`; note `app/config.py` sets `WTF_CSRF_ENABLED = False` (custom/API CSRF protection path; verify behavior dynamically under `pytest`).
- `SESSION_COOKIE_HTTPONLY = True`, `SESSION_COOKIE_SAMESITE = "Lax"`, `SESSION_COOKIE_SECURE` defaults `True` when `ENVIRONMENT == "production"`, `MAX_CONTENT_LENGTH = 4 MB`.
- Global JSON-object (`isinstance`/`dict`) validation present in `app/api/__init__.py`.
- Explicit role guards confirmed: `admin.py` (`_admin()` requires `user.role == "admin"`), `commerce.py` (`customer` & approved `seller` checks), `support.py`/`wishlist.py`/`catalog.py` (`customer` checks), `auth.py` (login throttle). Dynamic `pytest` execution remains `BLOCKED`.

## Safety Compliance

- No features removed, disabled, downgraded, or bypassed.
- No Git commit, push, merge, tag, release, deployment, Firestore rules deploy, or secret exposure performed.


---

## Direct Verification Clarification (2026-12-24)

- Confirmed via direct inspection of `app/config.py` lines 229–235 that `WTF_CSRF_ENABLED = False` exists **only inside `TestingConfig(Config)`** — **not** in default/production `Config`. Production/default `Config` keeps `csrf.init_app(app)` active with `WTF_CSRF_TIME_LIMIT = 3600` (line 147) and Flask-WTF's default `WTF_CSRF_ENABLED = True`.
