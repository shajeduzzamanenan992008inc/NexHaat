# Phase 36 — Payment, Refund & External Provider Certification

**Date:** 2026-12-23  
**Scope:** Payment gateway, refund flows, email, SMS, object storage, malware scanning, AI, and Telegram bot integrations.

---

## 1. Provider Readiness Matrix

| Provider / Service | Repository Module | Code Design Verified | Live / Sandbox Verification | Certification Status |
|---|---|---|---|---|
| **SSLCOMMERZ** | `app/services/sslcommerz.py`, `app/services/payments.py` | **YES** — `begin_payment_attempt()`, `process_ipn()` validates callback against SSLCOMMERZ + exact `Decimal` amount match, idempotent repeated IPNs, risk-level admin hold (`risk_level`), `initiate_order_refund()`, `refresh_refund_status()` | **NOT RUN** (no sandbox credentials) | **CODE READY / SANDBOX BLOCKED** |
| **Cash on Delivery (COD)** | `app/services/checkout.py`, `app/api/routes/commerce.py` | **YES** — seller order visibility includes COD and paid/partially refunded online orders | **NOT RUN** in Flask runtime | **CODE READY / STAGING REQUIRED** |
| **bKash / Nagad / Rocket / Cards** | Processed through SSLCOMMERZ gateway on Flask (preview UI only in Express) | Gateway-mediated only; no direct standalone bKash/Nagad/Rocket server adapters in `app/services/` | **NOT RUN** | **GATEWAY-DEPENDENT** |
| **Brevo (Transactional Email)** | `app/services/mail.py` | **YES** — `queue_order_receipt`, `queue_order_status` | **NOT RUN** (no API key) | **CONFIG-DEPENDENT** |
| **SMS Adapters** | `app/services/sms.py`, `app/services/sms_adapters/` | Adapter pattern present | **NOT RUN** (no live creds) | **CONFIG-DEPENDENT** |
| **S3-Compatible Storage / Media** | `app/services/catalog_media.py` | Upload validation & media URL resolution present | **NOT RUN** (no bucket creds) | **CONFIG-DEPENDENT** |
| **ClamAV Malware Scanning** | Upload quarantine/scan pipeline | Fail-closed policy preserved in source | **NOT RUN** (ClamAV daemon absent) | **INFRASTRUCTURE BLOCKED** |
| **Gemini AI** | `server.ts`, `app/ai/` | Keys kept server-side; `.env.example` contains `GEMINI_API_KEY=` placeholder only | **NOT RUN** (no live key test authorized) | **CONFIG-DEPENDENT** |
| **Telegram Alerts** | `app/services/telegram_alerts.py` | Adapter module present | **NOT RUN** (no webhook/bot test authorized) | **CONFIG-DEPENDENT** |

---

## 2. Hard Boundaries Observed
- No live payments initiated, no emails/SMS/Telegram messages sent, no webhooks changed, no cloud buckets modified, and no secret values logged or embedded.
- Browser redirects are never treated as payment confirmation; `process_ipn()` requires server-side SSLCOMMERZ validation and exact `Decimal` amount verification.
