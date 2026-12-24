# NexHaat Phase 28 — AI, Telegram & Notification Certification

## Express AI Layer (`serverAI.ts`, `serverVisualSearch.ts`, `serverSecurity.ts`)
- **Prompt-Injection Defenses:** `serverAI.ts` restricts roles to `['shopping', 'chef', 'seller', 'qa']`, treats user text/history/web/map output as untrusted data, prohibits revealing hidden instructions/credentials/PII, and explicitly states no marketplace tools are available in chat.
- **Bounded Resource Limits:** `MAX_AI_CHAT_MESSAGES = 40`, `MAX_AI_CHAT_TEXT_LENGTH = 8_000`, `MAX_AI_CHAT_OUTPUT_TOKENS = 1_024`, route rate limits, and bounded provider concurrency with `response.once('close', release)` cleanup (`SEC-FIX-001`).
- **Visual Search Validation:** Rejects invalid MIME types and unsupported languages before analyzer invocation; returns only sanitized catalog queries; keeps provider failures safe.
- **Tests:** **PASS** (verified inside `67/67` Node test run).
- **Live Gemini API Calls:** **BLOCKED** (`GEMINI_API_KEY` not configured in container).

## Flask Notifications & Smart Alerts (`app/services/notifications.py`, `app/services/ai_notifications.py`)
- **Core `notify()` Contract:** Best-effort helper that commits/rolls back internally and logs/swallows exceptions.
  - **Fix Applied:** In `app/routes/support.py`, moved `notify()` after `db.session.commit()` so notification failures cannot roll back staff replies.
  - Verified post-commit ordering in `app/api/routes/support.py`, `app/api/routes/admin.py`, `app/api/routes/commerce.py`, and `app/services/payments.py`.
- **Smart Alerts Digest (`app/services/ai_notifications.py`):** Deterministic opt-in job (no LLM calls, no email sends, no chat transcript storage). Enforces atomic daily account-wide cap (`last_smart_notification_at`) and weekly per-kind cap (`last_cart_reminder_at` / `last_recommendation_notification_at`). Handles naive SQLite timestamps (`tzinfo is None`).

## Telegram Integration (`app/telegram/common.py`, `app/services/telegram_alerts.py`)
- Verified `hmac.compare_digest` webhook secret check, DB-backed update deduplication (`ProcessedTelegramUpdate`), and DB-backed HMAC-hashed rate limiting (`TelegramRateLimit`).
- **Live Telegram Bot / Webhook Verification:** **BLOCKED** (no bot tokens or webhook endpoint in container).
