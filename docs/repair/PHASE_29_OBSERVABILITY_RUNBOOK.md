# NexHaat Phase 29 — Observability & Incident Runbook

## Health Checks & Monitoring Surfaces
- **Flask Health Blueprint:** `app/api/routes/health.py` (mounted under `/api/v1`).
- **Timing Flag:** `APP_TIMING_ENABLED` env flag (`app/config.py:146`, defaults `False`).
- **Audit Trail:** `app/services/audit.py` records actor, target type, target ID, and detail for account status, orders, cancellations, reviews, seller approvals, payment risk reviews, refunds, and payouts.
- **Database Size Monitoring:** `app/services/backup.py:assert_within_ceiling()` enforces `MAX_DATABASE_BYTES` (`400 MB` default).

## Safe Logging & Redaction Rules
- Never log raw passwords, OTP codes, session cookies, CSRF tokens, `BREVO_API_KEY`, `GEMINI_API_KEY`, `SSLCOMMERZ_STORE_PASSWORD`, or unredacted phone numbers (`redact_phone()` in `app/services/phone.py`).
- Email/SMS/payment/AI failures return generic client-safe messages and log only error classes or HTTP status codes.
- In production (`ENVIRONMENT == "production"`), missing `BREVO_API_KEY` logs a warning without printing email HTML/OTP previews.

## Operational Alert Checklist (Configure in Azure / Hosting Before Go-Live)
1. HTTP `5xx` spike on `/api/v1/checkout`, `/api/v1/payments/*`, `/api/v1/support/tickets`, and SSLCOMMERZ IPN callback.
2. `payment.duplicate_success`, `payment.risk_review`, and `payment.late_success` audit events requiring manual admin review.
3. `PaymentRefund` rows stuck in `"initiating"` (provider timeout — reconcile via provider query before retrying).
4. `OutboundEmail` rows remaining `"pending"` or reaching `MAX_EMAIL_ATTEMPTS` (`"failed"`).
5. Database size exceeding 80% of `MAX_DATABASE_BYTES` or connection pool exhaustion.
6. Telegram bot webhook errors / rate-limit spikes.

## Incident Triage Quick Steps
1. Verify health endpoint and recent Azure deployment SHA (`main_nexhaat.yml` / `main_nexhut.yml`).
2. Pause manual deploys if active regression; check audit logs and redacted app logs.
3. Reconcile any in-flight payments/refunds against SSLCOMMERZ dashboard before manual order edits.
4. Roll back only to a previously verified green artifact compatible with the current DB schema head.
