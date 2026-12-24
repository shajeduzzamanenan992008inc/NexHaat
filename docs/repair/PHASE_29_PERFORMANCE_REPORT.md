# NexHaat Phase 29 — Performance & Scalability Report

## Verified Static Configuration
- **Gunicorn Process Model (`Procfile`):** `web: gunicorn --workers 2 --threads 4 --timeout 120 "run:app"` (`8` concurrent threads per container; timeout `120s`).
- **Database Pooling (`app/config.py:135-139`):**
  - PostgreSQL: `pool_pre_ping=True`, `pool_recycle=1800`, `pool_size=5`, `max_overflow=10` (up to `15` connections per worker × `2` workers = `30` connections per instance).
  - SQLite: `connect_args={"timeout": 30}`.
- **Bounded Queries & Pagination:**
  - `app/api/routes/support.py`: default `limit=20`, max `limit=100`, `selectinload(SupportConversation.messages)` (prevents N+1 message fetches).
  - `app/api/routes/admin.py`: `_paged()` with max `limit=100`.
  - `app/services/notifications.py`: `limit=50`.
  - `app/services/ai_notifications.py`: `limit=200` (capped at `1000`).
- **Express Concurrency & Limits:** `serverSecurity.ts` enforces body parser size limit (`413`), route rate limits, and active concurrency slot release on `close` (`SEC-FIX-001`).
- **Frontend Bundle & Build:** `compile_applet` (`npm run build`) succeeded cleanly.

## Scalability Risks & Recommendations
1. **In-Memory Express Rate Limiter (`SEC-002`):** `serverSecurity.ts:55` uses a single-process `Map`. Replace with Redis/shared store if running multiple Node instances.
2. **Thread-Based Email Dispatch (`app/services/mail.py`):** Background `Thread` workers can be lost during process recycle/crash; `OutboundEmail` table already tracks `"pending"` rows — schedule `retry_pending_emails()` via a reliable cron/worker job in production.
3. **PostgreSQL Connection Sizing:** Confirm target PostgreSQL plan supports `workers × (pool_size + max_overflow)` across all scaled Azure App Service instances.
4. **Load / Latency Benchmarking:** **NOT RUN / BLOCKED** (no staging load-test target, PostgreSQL, or synthetic traffic harness available in container).
