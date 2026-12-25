# Universal Marketplace AI Report

- **Date:** 2026-12-24
- **Verdict:** **C — PARTIALLY COMPLETE** (core read-only intelligence and navigation/actions implemented; several assistants remain partial/missing).

## New Read-Only Intelligence Slice

Service: `app/services/marketplace_intelligence.py`
Routes: `app/api/routes/intelligence.py` (registered under `/api/v1/intelligence`)

| Endpoint | Purpose | Auth | Tested |
|----------|---------|------|--------|
| `GET /intelligence/budget?max_price=&min_price=&q=` | In-stock products within budget, ascending price | Public read | Yes |
| `GET /intelligence/products/cheapest?q=` | Cheapest available approved listings | Public read | Yes |
| `GET /intelligence/products/alternatives/<id>` | Same-category in-stock alternatives | Public read | Yes |
| `POST /intelligence/products/compare` | Compare 2–4 products, approved ratings only | Public read | Yes |
| `GET /intelligence/reviews/sentiment/<slug>` | Approved-review rating buckets | Public read | Yes |
| `GET /intelligence/delivery/estimate/<order_number>` | Honest estimate (never fabricated GPS) | Owner/rider/staff | Yes |
| `GET /intelligence/delivery/exceptions` | Real `delivery_status=failed` orders | Rider own/staff | Yes |
| `GET /intelligence/suspicious-orders` | Explainable rule flags, scan-only | Staff | Yes |
| `GET /intelligence/voice/languages` | Text vs speech capability matrix | Public | Yes |
| `GET /intelligence/seller/low-stock` | Seller-owned low-stock list | Approved seller | Yes |
| `GET /intelligence/watchlist` | Customer watchlist price/stock status | Signed-in user | Yes |

Also added 5 read-only tools to the unified customer registry in `app/ai/marketplace_tools.py` so the assistant can use the same backend services.

## Universal Navigation & Actions (existing from prior slice)

- Allowlisted page routes only (`navigate_marketplace`), role/ownership checked.
- Sensitive operations preview first and execute only after explicit confirmation through single-use pending actions.
- Existing cancel, reorder, delivery tracking, support handoff, address draft routes remain active.

## Gaps

- Order modification assistant (#40), family shared shopping lists (#29), loyalty assistant (#75) are not implemented.
- Cart builder is proposal-based, not fully automatic.
- Return/refund assistant gives verified policy guidance and reuses existing workflows, but does not automate refunds (correctly requires policy/owner rules).
