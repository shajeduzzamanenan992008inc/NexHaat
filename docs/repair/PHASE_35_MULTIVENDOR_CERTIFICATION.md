# Phase 35 — Multi-Vendor Commerce Integrity Certification

**Date:** 2026-12-23  
**Scope:** Cart, multi-vendor order splitting, `Decimal` pricing, promotion discounts, commission splits, inventory reservation/release, returns, and Express preview parity.

---

## 1. Source-Verified Commerce Invariants (Flask Authoritative)

| Invariant | Verified Implementation | Status |
|---|---|---|
| Fixed-precision money arithmetic | `app/services/checkout.py` uses Python `Decimal` with `ROUND_HALF_UP` quantization (`Decimal("0.01")`) for `DELIVERY_FEE`, subtotals, promotion discount shares, and commission amounts | **CONFIRMED IN SOURCE** |
| Multi-vendor sub-order splitting | `create_checkout_orders()` groups cart lines by `seller_id`, computes per-seller subtotal, allocates eligible promotion discount shares, and applies platform commission rates | **CONFIRMED IN SOURCE** |
| Inventory release on cancellation/decline | `app/services/orders.py:release_reserved_stock()` restores stock during cancellation/decline transitions | **CONFIRMED IN SOURCE** |
| Idempotent seller ledger entries | `app/services/payments.py:_new_ledger_entry()` enforces `SellerLedgerEntry.idempotency_key` lookup before inserting ledger entries | **CONFIRMED IN SOURCE** |
| Boolean/non-integer input guards | `app/api/routes/commerce.py` rejects `bool`/non-int `variant_id`, `category_id`, and `stock_quantity` | **CONFIRMED IN SOURCE** |
| Strict seller order ownership | All `/api/v1/seller/orders/*` and `/api/v1/seller/products/*` queries scope by `seller_id == user.id` | **CONFIRMED IN SOURCE** |
| Client-side total distrust | Flask recomputes authoritative prices, discounts, delivery fees, and totals server-side inside checkout | **CONFIRMED IN SOURCE** |

---

## 2. Express Preview Parity (`serverMarketplace.ts`)
- Express preview supports catalog, cart, wishlist, checkout preview, orders, reviews, notifications, and support tickets with `60s` duplicate-submit idempotency and pagination validation (`tests-node/server-marketplace.test.ts`).
- Express preview is **non-authoritative** and must not be treated as the production commerce/payment ledger.

---

## 3. Verification Boundaries
- **Verified in this container:** Node/TypeScript marketplace API tests and variant validation tests (see Phase 39).
- **NOT RUN (missing Python runtime deps):** `pytest` multi-vendor concurrency, stock-race, and checkout DB transaction tests against SQLite/PostgreSQL.
- **Residual risk:** Seller/admin React portals now enforce real Flask calls when signed in, but multi-vendor checkout end-to-end tests against a live Flask + PostgreSQL staging instance are still required before production launch.
