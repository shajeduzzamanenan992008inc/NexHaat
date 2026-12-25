# Seller & Rider Intelligence Report

- **Date:** 2026-12-24
- **Verdict:** **C — PARTIALLY COMPLETE** (seller core verified; several rider features partial/missing).

## Seller Intelligence

Existing:
- `app/ai/seller_tools.py` — insights, forecast, price context, listing quality/context, duplicate checks.
- `app/ai/seller.py` — listing suggestions and price suggestions (read-only suggestions; no auto-publish).

New in this pass:
- `GET /api/v1/intelligence/seller/low-stock?threshold=5` — real current stock for the authenticated approved seller's own approved available products; tested for seller success and customer `403`.
- Tool `get_watchlist_status` and related read-only tools added to the customer toolbar registry; seller workflows preserved.

Tests:
- `tests/test_marketplace_intelligence.py::test_seller_low_stock_and_watchlist` passed.
- Seller tool tests inside `tests/test_ai_features.py` passed (27 passed alone).

Limitations:
- Forecasting and sales prediction are transparent heuristics based on available historical data; not guaranteed forecasts.
- Image analysis is limited to bounded offline analysis; no ML image model is installed.
- No automatic price changes or product publishing.

## Rider & Delivery Intelligence

New in this pass:
- `GET /api/v1/intelligence/delivery/estimate/<order_number>` — owner/rider/staff scoped; returns actual timestamp for delivered orders, carrier tracking estimate when an event has one, else a clearly labelled heuristic window (`is_estimate=true`, no GPS/rider location used).
- `GET /api/v1/intelligence/delivery/exceptions` — rider sees own `delivery_status='failed'` orders; staff see all; customer gets `403`.

Existing preserved: rider assignment statuses, delivery statuses, proof workflow, rider portal metrics.

Missing / partial:
- Delivery route optimization (#87) and delivery cost optimization (#94) are not implemented (routing/maps provider absent).
- Rider navigation assistant is allowlist-only; map guidance requires Google Maps credentials.
- Push exception alerts and full rider performance analytics were not re-verified in this pass.
