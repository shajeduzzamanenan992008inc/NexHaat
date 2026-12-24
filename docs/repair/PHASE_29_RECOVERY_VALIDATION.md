# NexHaat Phase 29 — Backup & Recovery Validation

## Backup / Restore Implementation Verified (Static Review)
- **File:** `app/services/backup.py`
- **SQLite Support:** Uses online `sqlite3.Connection.backup()`, followed by `_verify_sqlite_file()` checking `PRAGMA integrity_check == "ok"` and verifying `users` table existence. Restore guards against overwriting the active DB from itself and disposes SQLAlchemy engine connections first.
- **PostgreSQL Support:** Wraps `pg_dump --no-owner` and `psql -v ON_ERROR_STOP=1` with clear `RuntimeError` messages on missing tools or non-zero exit codes.

## Known Operational Risks & Gaps
- **`SEC-006` (P2):** `_pg_backup()` and `_pg_restore()` pass `_database_url_for_tools()` directly as a CLI argument (which exposes DB credentials in `/proc/<pid>/cmdline` on shared hosts). Recommended fix before production automation: pass credentials via `PGPASSWORD` env var or `.pgpass` with restricted file permissions (`0600`).
- **Live Restore Drill:** **BLOCKED** (`pg_dump`, `psql`, and staging PostgreSQL are unavailable in this container).
- **RPO / RTO Certification:** **NOT CERTIFIED** until a scheduled backup + clean-database restore drill (verifying row counts, Alembic revision `20261104_01`, and login/order read smoke tests) is executed and timed on staging PostgreSQL.

## Recovery Drill Checklist (Run on Staging Before Production)
1. Take encrypted snapshot / `pg_dump` to private off-host storage.
2. Restore into a fresh disposable PostgreSQL database.
3. Run `flask --app run.py db current` and verify single head `20261104_01`.
4. Verify key table counts (`users`, `products`, `orders`, `payments`, `support_conversations`).
5. Confirm `retry_pending_emails()` and payment reconciliation jobs do not duplicate completed actions.
6. Record measured restore duration (RTO) and snapshot age (RPO).
