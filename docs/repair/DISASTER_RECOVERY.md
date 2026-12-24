# NexHaat — Disaster Recovery Plan

- **Date:** `2026-12-23`
- **Scope:** PostgreSQL marketplace database, catalog media bucket, application configuration/secrets, and Azure Web Apps (`nexhaat`, `nexhut`)

## 1. Recovery Objectives (Proposed Baseline — Confirm with Owner)
- **RPO (Recovery Point Objective):** ≤ 24 hours with daily automated PostgreSQL backups; tighten via WAL/point-in-time recovery (PITR) for high transaction volume.
- **RTO (Recovery Time Objective):** ≤ 2 hours for full app + database restore from verified snapshot.
- **Current status:** **NOT YET DRILL-VERIFIED** (no production database/backup host accessible in this container).

## 2. Backup Scope & Safety Rules
1. **PostgreSQL database:** Automated encrypted snapshots + PITR enabled in managed PostgreSQL. Retain backups outside the primary compute host.
2. **Banner & critical tables:** Before any manual rollback of `20261031_01_banners.py`, export explicit dump (`pg_dump -t banners` / `COPY banners TO STDOUT`) and verify row counts.
3. **Catalog media (S3-compatible):** Enable bucket versioning and lifecycle policies; never make unscanned/quarantined uploads public.
4. **Configuration & secrets:** Document secret *names* only (never values) in version control; keep encrypted copies in managed secret storage (Azure Key Vault / GitHub Environments).
5. **Existing backup service:** Review and test `app/services/backup.py` in staging before relying on it for production restores. Move PostgreSQL credentials from CLI URL args to `PGPASSWORD` / `.pgpass` (`SEC-006`). See `PHASE_29_RECOVERY_VALIDATION.md`.

## 3. Incident & Restore Procedure
1. **Isolate:** Freeze further deployments (disable approvals in `Production` GitHub Environment); place app in maintenance mode if data corruption is suspected.
2. **Assess:** Capture error logs (redacting PII, tokens, payment payloads) and confirm last clean commit SHA and backup timestamp.
3. **Restore to disposable DB first:** Restore snapshot into a fresh PostgreSQL instance, verify `flask --app run.py db heads` and table counts (`users`, `orders`, `payments`, `products`, `reviews`, `banners`), and run read-only smoke queries.
4. **Cut over & verify:** Point staging/production `DATABASE_URL` (with `sslmode=require`) to verified restored DB, start Gunicorn (`Procfile`), verify `GET /api/v1/health`, auth/CSRF, catalog, and payment reconciliation ledger before reopening traffic.
5. **Post-incident:** Record timeline, root cause, data-loss window, and preventive fixes in `PHASE_EXECUTION_LOG.md`.


---

## Phase 32 Backup Credential Hygiene Update (2026-12-23)
- `app/services/backup.py` (`SEC-006` fix) no longer passes the PostgreSQL connection URI or password on `pg_dump`/`psql` command lines.
- Uses explicit `--host`, `--port`, `--username`, `--dbname` CLI flags with `PGPASSWORD` and SSL libpq environment variables (`PGSSLMODE`, `PGSSLROOTCERT`, `PGSSLCERT`, `PGSSLKEY`, `PGSSLCRL`, `PGCONNECT_TIMEOUT`, `PGOPTIONS`, `PGAPPNAME`) in a minimal restricted environment.
- Restore drills must be executed against a disposable staging PostgreSQL database once runtime access is available.
