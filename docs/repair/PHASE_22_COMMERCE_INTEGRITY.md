# NexHaat Phase 22 — Commerce Integrity Report

## Authoritative Pricing, Money & Inventory Verification
- **Flask Decimal Precision:** `app/services/checkout.py`, `app/services/payments.py`, and `app/api/routes/commerce.py` use Python `Decimal` with explicit `ROUND_HALF_UP` / `quantize(Decimal("0.01"))`. No binary floats are used for Flask totals, discounts, commissions, or refunds.
- **Express Local Parity Math:** `serverMarketplace.ts` converts monetary amounts to integer cents (`toCents` / `centsToMoney`) to avoid float drift in cart subtotals, promo discounts, and order totals.
- **Server-Authoritative Totals & Splits:** `create_checkout_orders()` re-reads `Product` and `ProductVariant` rows from the DB with `.with_for_update().execution_options(populate_existing=True)`, validates availability/active category/variant requirement, decrements stock atomically, splits orders per `seller_id`, and allocates promo discounts proportionally via `allocate_discount_shares()`.
- **Promotion Concurrency Guard:** `PromotionCode.used_count` uses an atomic conditional `UPDATE ... WHERE usage_limit IS NULL OR used_count < usage_limit` and verifies `rowcount == 1` (`app/services/checkout.py:239-253`).
- **Order State Machine:** `app/services/orders.py` strictly constrains transitions via `ORDER_STATUS_TRANSITIONS` (`pending -> confirmed/declined/cancelled`, `confirmed -> preparing/declined/cancelled`, `preparing -> delivered/cancelled`, `delivered -> returned`). Online orders cannot be confirmed/prepared/delivered unless payment is `paid` or `partially_refunded`.
- **Stock Release & Refunds:** `release_reserved_stock()` caps restored stock at `MAX_STOCK = 2_147_483_647`. Paid online cancellations route through `cancel_order_with_refund()` -> `initiate_order_refund()` with `with_for_update()` locking and idempotent `PaymentRefund` tracking.
- **Phase 20 Hardening Applied:**
  - `app/api/routes/commerce.py:113`: rejected `bool` / non-int `variant_id` (fixes Python `True == 1` edge case).
  - `app/api/routes/commerce.py:525`: rejected `bool` / non-int `stock_quantity`.

## Gaps & Test Status
- **Node Commerce & Variant Tests:** **PASS** (variant selection, out-of-stock rejection, checkout stock verification, promo discount, cancel stock restore, double-cancel `409`, owner isolation all passed within the `67/67` Node test run).
- **Flask Concurrency / Transaction Tests:** **BLOCKED** (`pytest` and PostgreSQL unavailable in container).
- **Cross-Surface Note:** React `SellerPortalPage.tsx` / `AdminPortalPage.tsx` / `RiderPortalPage.tsx` still include local preview state (`INT-001`) and must not be treated as authoritative production admin consoles.
