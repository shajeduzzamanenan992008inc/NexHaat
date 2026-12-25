# NexHaat — API Integration Matrix

- **Date:** `2026-12-23`
- **Purpose:** Ground-truth comparison of `/api/v1` endpoints across **Flask (authoritative backend)**, **Express local preview parity (`serverMarketplace.ts`)**, and **React client adapters (`src/lib/marketplaceApi.ts`, `src/lib/flaskAuth.ts`)**.

## 1. Auth, Session, CSRF & 2FA

| Endpoint | Flask (`/app/api/routes/auth.py`) | Express Preview (`serverMarketplace.ts`) | React Adapter (`flaskAuth.ts`) | Status |
|---|---|---|---|---|
| `GET /api/v1/auth/csrf` | PRESENT | PRESENT | Wired | PARITY |
| `POST /api/v1/auth/register` | PRESENT (email OTP challenge) | PRESENT (direct local register, `scrypt`) | Wired | PARTIAL (preview skips OTP mail) |
| `POST /api/v1/auth/register/verify` | PRESENT | ABSENT | Not wired in preview | FLASK_ONLY |
| `POST /api/v1/auth/login` | PRESENT (customer/seller/rider; 2FA challenge) | PRESENT (`scrypt` + throttle) | Wired | PARITY (2FA Flask-only) |
| `POST /api/v1/auth/logout` | PRESENT | PRESENT (CSRF verified) | Wired | PARITY |
| `GET /api/v1/auth/me` | PRESENT | PRESENT | Wired | PARITY |
| `GET /api/v1/auth/2fa/status` | PRESENT | PRESENT (stub status) | Wired | PARTIAL |
| `POST /api/v1/auth/2fa/{setup,confirm,verify,challenge,regenerate-backup-codes,disable}` | PRESENT | ABSENT | Wired in `flaskAuth.ts` | FLASK_ONLY |
| `POST /api/v1/auth/admin/{code,verify}` | PRESENT | ABSENT | Not wired | FLASK_ONLY |
| `POST /api/v1/auth/{forgot-password,reset-password,social-login}` | PRESENT | ABSENT | Not wired | FLASK_ONLY |

## 2. Catalog, Banners, Stores & Reviews

| Endpoint | Flask (`/app/api/routes/catalog.py`, `banners.py`) | Express Preview | React Adapter | Status |
|---|---|---|---|---|
| `GET /api/v1/health` | PRESENT (`health.py`) | PRESENT (`server.ts`) | — | PARITY |
| `GET /api/v1/banners` | PRESENT (`banners.py`) | ABSENT | — | FLASK_ONLY |
| `GET /api/v1/categories`, `/categories/:slug` | PRESENT | PRESENT | Wired | PARITY |
| `GET /api/v1/products`, `/products/:id` | PRESENT | PRESENT | Wired | PARITY |
| `GET /api/v1/deals`, `/search`, `/stores/:slug`, `/products/:id/recommendations` | PRESENT | ABSENT (local search via `/products`) | Partial | FLASK_MOSTLY |
| `GET /api/v1/products/:id/reviews` | PRESENT | PRESENT | Wired | PARITY |
| `POST /api/v1/products/:id/reviews` | PRESENT (delivered purchase check) | PRESENT (auth + CSRF) | Wired | PARITY (local relaxes delivered check) |
| `POST /api/v1/products/:id/reviews/:reviewId/helpful` | PRESENT | PRESENT (verified in Turn 2 tests) | Wired | PARITY |
| `POST /api/v1/products/:id/reviews/:reviewId/report` | PRESENT (`BE-003` fixed!) | ABSENT | Not wired | FLASK_ONLY |

## 3. Cart, Checkout, Orders, Payments, Wishlist, Notifications & Support

| Endpoint | Flask (`/app/api/routes/commerce.py`, `wishlist.py`, `notifications.py`) | Express Preview | React Adapter | Status |
|---|---|---|---|---|
| `GET /api/v1/cart`, `POST /cart/items`, `PATCH/DELETE /cart/items/:key`, `DELETE /cart` | PRESENT | PRESENT | Wired | PARITY |
| `POST /api/v1/checkout/preview` | PRESENT | ABSENT | Not wired | FLASK_ONLY |
| `POST /api/v1/checkout` | PRESENT (`Decimal` totals, SSLCOMMERZ / COD) | PRESENT (integer cents, promos, stock decrement) | Wired | PARITY (SSLCOMMERZ Flask-only) |
| `GET /api/v1/orders`, `/orders/:orderNumber/timeline` | PRESENT | PRESENT (owner-scoped) | Wired | PARITY |
| `GET /api/v1/orders/:orderNumber` | PRESENT | ABSENT (via list) | Not wired | FLASK_ONLY |
| `POST /api/v1/orders/:orderNumber/{cancel,return}` | PRESENT | PRESENT (verified in Turn 2) | Wired | PARITY |
| `GET /api/v1/payments/:id`, `POST /payments/:group/retry` | PRESENT | `GET` PRESENT (no retry) | Partial | PARTIAL |
| `GET /api/v1/wishlist`, `POST /wishlist/items`, `DELETE /wishlist/items/:productId` | PRESENT (bool guard added: `API-001`) | PRESENT | Wired | PARITY |
| `GET /api/v1/notifications`, `POST /notifications/:id/read`, `POST /notifications/read-all` | PRESENT | PRESENT | Wired | PARITY |
| `GET/POST /api/v1/support/tickets` | PRESENT (`/app/api/routes/support.py`: customer auth, owner isolation, CSRF, pagination `page`/`limit<=100`, 60s dedup, `SQLAlchemyError` rollback) | PRESENT (pagination `page`/`limit<=100`, `category` validation, 60s dedup, CSRF) | Wired (`SupportPage.tsx`) | **PARITY (Node 67/67 PASS; Flask `pytest` BLOCKED)** |

## 4. Seller & Admin APIs (Flask-Authoritative)

- **Seller (`/app/api/routes/commerce.py`):** `GET /seller/dashboard`, `GET /seller/orders`, `PATCH /seller/orders/:id`, `GET /seller/orders/:id/timeline`, `GET/POST /seller/products`, `PATCH/DELETE /seller/products/:id` — **FLASK_ONLY** (`SellerPortalPage.tsx` still uses local/demo state in preview, tracked under `INT-001`).
- **Admin (`/app/api/routes/admin.py`):** `GET /dashboard`, `GET/PATCH /users`, `GET/PATCH /sellers`, `GET/POST/PATCH/DELETE /categories`, `GET/PATCH /products`, `GET/PATCH /orders`, `GET/PATCH /reviews`, `GET /payments`, `POST /payments/:id/approve-risk`, `POST /refunds/:id/refresh`, `POST /sellers/:id/payouts` — **FLASK_ONLY** (`AdminPortalPage.tsx` still uses local/demo state in preview, tracked under `INT-001`).
- **Note on `src/lib/authValidation.ts`:** Minimum signup password length updated from `6` to `8` (`SEC-004` fixed) to align with Flask `Config.MIN_PASSWORD_LENGTH` (`8` dev/test, `12` production) and Express (`8`).


---

## Phase 33 Portal API Matrix Addendum (2026-12-23)
- **Seller Portal (`SellerPortalPage.tsx`):** Connected to Flask `GET /api/v1/seller/dashboard`, `GET/POST /api/v1/seller/products`, `PATCH/DELETE /api/v1/seller/products/<id>`, `GET /api/v1/seller/orders`, `PATCH /api/v1/seller/orders/<id>` (`confirmed`/`preparing`/`declined`). Preview banner shown when not signed in as a Flask seller.
- **Admin Portal (`AdminPortalPage.tsx`):** Connected to Flask `GET /api/v1/admin/dashboard`, `GET/PATCH /api/v1/admin/products`, `GET/PATCH /api/v1/admin/sellers`, `GET /api/v1/admin/orders`, `GET /api/v1/admin/payments`. Adapters for `reviews`, `approve-risk`, and `refunds/refresh` added in `src/lib/marketplaceApi.ts`.
- **Rider Portal (`RiderPortalPage.tsx`):** **No `/api/v1/rider/*` JSON API exists in Flask.** Preview workspace only; links directly to server-rendered Flask `/rider/dashboard` for signed-in riders.


---

## 2026-12-25 — Offline AI Endpoint Matrix Update
| Endpoint | Flask (`app/api/routes/ai.py`) | Express (`serverOfflineAI.ts`) | Status |
|---|---|---|---|
| `GET /api/v1/ai/capabilities` | Implemented | Implemented (`runtime: express_local_marketplace`) | Express live-verified; Flask NOT RUN in container |
| `GET /api/v1/ai/offline/capabilities` | Added | Implemented | Express live-verified; Flask `py_compile` OK |
| `GET /api/v1/ai/offline/diagnostics` | Added (real `SELECT 1` DB check) | Implemented (real store + intent check) | Express live-verified (HTTP 200); Flask NOT RUN |
| `POST /api/v1/ai/chat` | Existing | Implemented | Express live-verified (HTTP 200) |
| `POST /api/v1/ai/chat/stream` (SSE) | Existing | Implemented | Node test PASS |
| `POST /api/v1/ai/offline/translate` | Existing | Implemented | Implemented |
