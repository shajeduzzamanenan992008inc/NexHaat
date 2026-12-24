# NexHaat Phase 23 — Payment & Logistics Certification

## Payment Integration (`app/services/sslcommerz.py`, `app/services/payments.py`)
- **Gateway Transport Security:** Enforces HTTPS `PUBLIC_BASE_URL` in production, restricts gateway redirect URLs to strict host allowlists (`sandbox.sslcommerz.com` vs `securepay.sslcommerz.com`), sets `allow_redirects=False`, enforces request timeout, and returns safe `SSLCOMMERZError` messages without leaking credentials or raw payloads.
- **IPN & Callback Verification:** `process_ipn()` validates `val_id` server-to-server against SSLCOMMERZ, checks `status`, `tran_id`, exact `Decimal` amount, `currency`, and non-empty `bank_tran_id`. Never trusts browser redirects.
- **Idempotency & Fraud/Risk Handling:**
  - Repeated IPNs with matching `bank_tran_id` return `"paid"` idempotently.
  - A second distinct valid transaction marks the attempt `"duplicate_paid"` and logs an audit record without overwriting the original transaction.
  - `risk_level == 1`, late success after expiry/cancellation, or malformed risk values hold the payment in `"review_required"` pending manual admin review (`approve_payment_review`).
- **Refunds & Timeouts:** `initiate_order_refund()` and `issue_order_return_refund()` persist `"initiating"` state before calling the provider. Network timeouts preserve `"initiating"` rather than blindly retrying, preventing double refunds.
- **Seller Settlement Ledger:** `_new_ledger_entry()` uses deterministic `idempotency_key` values. Return windows are snapshotted per order (`return_window_days_snapshot`). Payouts lock eligible entries with `.with_for_update()` and exclude orders with open returns.
- **Live / Sandbox Payment Verification:** **BLOCKED** (no `SSLCOMMERZ_STORE_ID`, `SSLCOMMERZ_STORE_PASSWORD`, or public callback tunnel in container).

## Logistics, Notifications & Messaging
- **Order Timeline:** `app/services/order_timeline.py` records actor-attributed, deduplicated status and tracking events; customer API enforces order owner scoping.
- **Email (`app/services/mail.py`):** Brevo HTTPS API with PDF invoice attachments, background retry queue (`OutboundEmail`), attempt cap (`MAX_EMAIL_ATTEMPTS`), and credential-safe logging. Live send **BLOCKED** (no `BREVO_API_KEY`).
- **SMS (`app/services/sms.py`):** Disabled by default (`SMS_ENABLED=False`), Bangladesh phone normalization & redaction, `with_for_update()` locking, 60s resend cooldown, 5-attempt lockout, 10m TTL, `hmac.compare_digest` OTP check. Live send **BLOCKED** (no Alpha SMS credentials).
- **Rider Portal:** React `RiderPortalPage.tsx` remains partial local preview (`INT-001`). Production delivery updates remain Flask-authoritative.
