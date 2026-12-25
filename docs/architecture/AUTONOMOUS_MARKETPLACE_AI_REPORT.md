# Autonomous Marketplace AI Action Engine — Implementation Report

Date: 2026-12-24
Status: **B — Implemented, owner action required** for live human-agent connectivity and
payment-provider verification.

## What was added (additive to the existing Unified AI assistant)

| Area | File |
|---|---|
| Action engines | `app/services/autonomous_shopping.py` |
| Pending-action dispatch | `app/ai/core/orchestrator.py` (`bulk_order_confirm`, `order_cancel`, `address_save`) |
| Read-only AI tools | `app/ai/marketplace_tools.py` (`navigate_marketplace`, `track_delivery`, `get_saved_addresses`, `check_shopping_list`) |
| API endpoints | `app/api/routes/ai.py` |
| Tests | `tests/test_autonomous_shopping.py` |

Existing chat, tool registry, offline AI, memory, history, streaming, Telegram and Android contracts
are unchanged.

## Shopping list intelligence

`parse_shopping_list` splits Bangla/English/Banglish text into items with quantity and unit
(কেজি/kg, লিটার/liter, প্যাকেট/packet, etc.), normalizes Bangla digits, and drops filler words.
`verify_shopping_items` resolves each item against real approved catalog products via
`ranked_search_products` and returns one of: `AVAILABLE`, `PARTIALLY_AVAILABLE`, `OUT_OF_STOCK`,
`PRODUCT_NOT_FOUND`, `VARIANT_UNAVAILABLE`, `REQUIRES_CLARIFICATION`. Ambiguous queries return
candidate products instead of guessing. Unavailable items are never silently removed.

`build_order_preview` totals eligible items with the existing `DELIVERY_FEE` per seller group and
returns `subtotal`, `delivery_fee`, `total`, and `separate_orders`. All figures come from the backend.

## One-YES bulk order confirmation

`POST /api/v1/ai/shopping/preview` (body: `text`, optional saved `address_id` or name/phone/address)
creates a single-use `bulk_order_confirm` pending action via the existing `AIPendingAction` store
(10-minute TTL, hashed token, owner-bound). Confirming through
`POST /api/v1/ai/actions/{token}/confirm` re-reads products, variants, stock and prices; if anything
changed it returns `PRICE_CHANGED`/`PREVIEW_CHANGED`, marks the action expired, and creates no order.
Otherwise it calls the existing `create_checkout_orders` service (server-authoritative inventory,
pricing, multi-seller split). Tokens are single-use, so retries return 409 and never double-order.
A token belonging to another user returns 404. Online payments remain in the existing pending-payment
flow; the assistant never claims payment success.

## Order management

- `POST /api/v1/ai/orders/cancel` checks ownership and real eligibility, then stages an
  `order_cancel` pending action; confirmation calls the existing `cancel_order_with_refund` and
  records an audit event.
- `POST /api/v1/ai/orders/reorder` re-adds past items at current prices/stock via the existing
  `reorder_order_items` (cart change only; checkout still requires a fresh confirmation).
- Order read/detail helpers are owner-scoped.

## Delivery intelligence

`GET /api/v1/ai/delivery/{order_number}` returns the real `delivery_status`, assigned rider display
name (only when authorized), latest tracking event (`carrier`, `reference`, `estimated_delivery_at`)
and timeline. No GPS, rider identity or ETA is invented when absent.

## Human support handoff

`POST /api/v1/ai/support/handoff` and `GET /api/v1/ai/support/status/{ticket_id}` create/reuse an
owner-scoped `SupportConversation` + `SupportMessage` and report honest statuses
(`TICKET_CREATED`, `WAITING_FOR_AGENT`, etc.). Live agent presence is **not** available in this
codebase, so `agent_available` is always `false` and the channel is labelled
`asynchronous_ticket`. No fake agent name or simulated live chat is produced.

## Navigation registry

`NAVIGATION_ROUTES` maps natural-language destinations to an allowlist of named Flask endpoints
(`url_for`), with auth/role checks. `POST /api/v1/ai/navigation` resolves a route key or text;
unknown destinations and arbitrary URLs return 404, auth-held pages return 401 with a login URL,
and role-restricted pages (for example seller dashboard for a customer) return 403.

## Voice and tools

Voice flows reuse the existing transcription endpoint; the resulting transcript feeds the same
engines. New read-only tools are registered with the customer scope so the model cannot bypass
authorization. Consequential actions always go through a pending-action token.

## Testing

`tests/test_autonomous_shopping.py` covers: Bangla/Banglish/English list parsing, real stock/partial/
out-of-stock/not-found handling, variant selection, ambiguity clarification, preview totals, confirm →
order creation, duplicate-confirm prevention, cross-user token rejection, price-change reconfirmation,
owner-scoped cancellation and confirmation, navigation allowlist/role checks, delivery tracking
isolation, and honest support handoff status/queue/dedup.

## Limitations / owner actions (B)

1. **Live human agent chat** is not implemented (no agent/websocket backend exists). Support is an
   asynchronous ticket queue with truthful status. A real-time agent channel requires an owner
   decision and infrastructure.
2. **Online payment** confirmation still depends on the existing SSLCOMMERZ gateway setup; tests use
   cash on delivery.
3. **Voice model/STT** verification depends on configured provider credentials.
4. Real multi-seller and PostgreSQL runtime verification should be run in staging with backup.
5. The `bulk_order_confirm` path relies on the existing 10-minute pending-action TTL; expired tokens
   return `EXPIRED` and require a fresh preview.
