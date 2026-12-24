# PHASE 97 — Integration Readiness Inventory

**Date:** 2026-12-24  
**Note:** Variable names ONLY are recorded; no secret values inspected or disclosed.

| Integration | Source Files | Key Env Var Names | Classification |
|---|---|---|---|
| Firebase (Auth/Firestore) | `src/lib/firebase.ts`, `firestore.rules`, `firebase-blueprint.json` | `firebase-applet-config.json` (client config) | `SOURCE_PRESENT`, `STATICALLY_VERIFIED`, `CREDENTIALS_UNAVAILABLE` (rules undeployed; admin email `OWNER_CONFIRMATION_REQUIRED`) |
| PostgreSQL | `app/config.py`, `app/services/backup.py`, `migrations/versions/` | `DATABASE_URL`, `MAX_DATABASE_BYTES` | `SOURCE_PRESENT`, `STATICALLY_VERIFIED`, `CREDENTIALS_UNAVAILABLE` (`psql`/`pg_dump` missing) |
| S3 / Media | `app/services/catalog_media.py`, `app/config.py` | `CATALOG_MEDIA_BUCKET`, `CATALOG_MEDIA_ENDPOINT_URL`, `CATALOG_MEDIA_KEY_PREFIX`, `CATALOG_MEDIA_PUBLIC_BASE_URL`, `CATALOG_MEDIA_REGION` | `SOURCE_PRESENT`, `CREDENTIALS_UNAVAILABLE` |
| SSLCOMMERZ | `app/services/sslcommerz.py`, `app/services/payments.py` | `PAYMENT_SESSION_MINUTES`, `SSLCOMMERZ_SANDBOX`, `SSLCOMMERZ_STORE_ID`, `SSLCOMMERZ_STORE_PASSWORD`, `SSLCOMMERZ_TIMEOUT` | `SOURCE_PRESENT`, `CREDENTIALS_UNAVAILABLE`, `NOT_RUN` |
| Brevo (Email) | `app/services/mail.py` | `BREVO_API_KEY`, `MAIL_ATTEMPTS`, `MAIL_DEFAULT_SENDER`, `MAIL_TIMEOUT` | `SOURCE_PRESENT`, `CREDENTIALS_UNAVAILABLE`, `NOT_RUN` |
| SMS | `app/services/sms.py` | `SMS_API_KEY`, `SMS_API_SECRET`, `SMS_ENABLED`, `SMS_FALLBACK_API_KEY`, `SMS_FALLBACK_PROVIDER`, `SMS_MAX_ATTEMPTS`, `SMS_PROVIDER`, `SMS_SENDER_ID`, `SMS_TIMEOUT` | `SOURCE_PRESENT`, `CREDENTIALS_UNAVAILABLE`, `NOT_RUN` |
| Telegram | `app/services/telegram_alerts.py`, `app/telegram/` | `TELEGRAM_API_TIMEOUT`, `TELEGRAM_CUSTOMER_BOT_TOKEN`, `TELEGRAM_CUSTOMER_WEBHOOK_SECRET`, `TELEGRAM_RATE_LIMIT_PER_MINUTE`, `TELEGRAM_SECURITY_ADMIN_IDS`, `TELEGRAM_SECURITY_BOT_TOKEN`, `TELEGRAM_SECURITY_WEBHOOK_SECRET`, `TELEGRAM_SUPPORT_URL` | `SOURCE_PRESENT`, `CREDENTIALS_UNAVAILABLE`, `NOT_RUN` |
| Gemini AI | `server.ts`, `app/ai/` | `GEMINI_API_KEY` | `SOURCE_PRESENT`, `CREDENTIALS_UNAVAILABLE`, `NOT_RUN` |

No external provider was contacted and no credentials were fabricated.
