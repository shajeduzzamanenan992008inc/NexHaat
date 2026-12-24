# Phase 33 — Seller, Admin & Rider Portal Integration Report

**Date:** 2026-12-23  
**Scope:** Connect React portals to real authoritative Flask `/api/v1` endpoints where they exist, clearly separate preview mode, and document backend-rendered-only boundaries honestly.

---

## 1. Backend Authority Inventory (Verified from Source)

| Portal | Flask JSON API (`/api/v1`) | Server-Rendered Flask Routes | Integration Status |
|---|---|---|---|
| **Seller** | `GET /api/v1/seller/dashboard`<br>`GET /api/v1/seller/products`<br>`POST /api/v1/seller/products`<br>`PATCH /api/v1/seller/products/<id>`<br>`DELETE /api/v1/seller/products/<id>`<br>`GET /api/v1/seller/orders`<br>`PATCH /api/v1/seller/orders/<id>` (`confirmed`, `preparing`, `declined`)<br>`GET /api/v1/seller/orders/<id>/timeline` | `/seller/*` | **CONNECTED in React** when `flaskUser.role === 'seller'` (preview banner shown otherwise) |
| **Admin** | `GET /api/v1/admin/dashboard`<br>`GET/PATCH /api/v1/admin/users`<br>`GET/PATCH /api/v1/admin/sellers`<br>`GET/POST/PATCH/DELETE /api/v1/admin/categories`<br>`GET/PATCH /api/v1/admin/products`<br>`GET/PATCH /api/v1/admin/orders`<br>`GET/PATCH /api/v1/admin/reviews`<br>`GET /api/v1/admin/payments`<br>`POST /api/v1/admin/payments/<id>/approve-risk`<br>`POST /api/v1/admin/refunds/<id>/refresh`<br>`POST /api/v1/admin/sellers/<id>/payouts` | `/admin`, `/admin/ai` | **CONNECTED in React** for dashboard, products moderation, sellers review, orders, and payments when `flaskUser.role` is `'admin'` or `'super_admin'` (preview banner shown otherwise) |
| **Rider** | **NONE** — no `/api/v1/rider/*` JSON endpoints exist in Flask | `/rider/dashboard`, `/rider/account`, `/rider/deliveries/<id>/status` | **PREVIEW ONLY in React** — links directly to authoritative Flask `/rider/dashboard` when signed in as a rider |

---

## 2. Changes Made

### 2.1 `/src/lib/marketplaceApi.ts`
Added typed, schema-validated adapters reusing `requestApi` (CSRF token header, `credentials: 'include'`, `MarketplaceApiError`):
- Seller: `fetchSellerDashboard`, `fetchSellerProducts`, `createSellerProduct`, `updateSellerProduct`, `deactivateSellerProduct`, `fetchSellerOrders`, `updateSellerOrderStatus`.
- Admin: `fetchAdminDashboard`, `fetchAdminProducts`, `moderateAdminProduct`, `fetchAdminSellers`, `reviewAdminSeller`, `fetchAdminOrders`, `updateAdminOrderStatus`, `fetchAdminPayments`, `approveAdminPaymentRisk`, `refreshAdminRefund`.

### 2.2 `/src/pages/SellerPortalPage.tsx`
- Detects `isLiveSeller = flaskUser?.role === 'seller'`.
- Hydrates KPIs (`sales`, `pending_orders`, `active_products`, `completed_orders`), products, and orders from Flask when authenticated.
- Routes `Add Product`, inline stock edits (noting Admin re-review requirement per Flask contract), product deactivation (`DELETE`), and order transitions (`confirmed`, `preparing`, `declined`) directly to Flask.
- Displays loading, empty, error with retry button, and `401` session-expired / `403` approval-required messages.
- Displays an explicit **Preview Mode (Local Workspace)** banner when not authenticated as a Flask seller; removed hardcoded `100%` / `99.4%` / `৳ 1,620.00` KPI claims.

### 2.3 `/src/pages/AdminPortalPage.tsx`
- Detects `isLiveAdmin = flaskUser?.role === 'admin' || flaskUser?.role === 'super_admin'`.
- Hydrates real dashboard metrics, product review queue, seller applications queue, orders, and payment records from Flask.
- Added live **Sellers** and **Payments** tabs when authenticated as Flask admin.
- Wired product moderation (`approved`/`rejected`) and seller review (`approved`/`rejected`) directly to Flask with button disabling during mutations and error handling.
- Removed fabricated KPI offsets (`+ 248000`, `14,820 Members`, `+ 840`, `48 Stores`, `Operational (100%)`).
- Clearly labels Commissions and Audit Trail sample entries as preview-only.

### 2.4 `/src/pages/RiderPortalPage.tsx`
- Removed misleading pulsing `GPS Live Tracking Online` badge and hardcoded `৳ 1,450.00` earnings claim.
- Added an honest **Preview Mode — No JSON Rider API** banner explaining that authoritative rider assignments and proof-of-delivery uploads live at Flask `/rider/dashboard`.
- Renders a direct link to `${getFlaskAuthOrigin()}/rider/dashboard` when `flaskUser?.role === 'rider'`.

---

## 3. Verification & Remaining Gaps
- TypeScript compilation & Vite production build verified in Phase 39 (`compile_applet` + `lint_applet`).
- End-to-end live Flask session testing against Seller/Admin/Rider accounts: **NOT RUN** (Flask Python runtime dependencies are unavailable in this container).
- Remaining backend-only or preview-only areas inside portals:
  - Seller Sponsored Ads console (no Flask backend table/endpoint) — labeled Preview.
  - Admin Fulfillment Hubs & Commission Matrix (no Flask API endpoints) — labeled Preview.
  - Admin Review moderation & Audit Log listing in React (Flask `/api/v1/admin/reviews` adapter can be wired to a UI tab; Audit events live on server-rendered `/admin`).
  - Rider JSON API (`/api/v1/rider/*`) — does not exist in Flask; server-rendered `/rider/dashboard` remains authoritative.
