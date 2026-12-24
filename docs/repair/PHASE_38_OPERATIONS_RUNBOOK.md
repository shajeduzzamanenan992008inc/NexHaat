# Phase 38 — Production Operations Runbook

**Date:** 2026-12-23  
**Scope:** Day-2 operations, health checks, backups, rollback, secret rotation, and incident escalation for NexHaat.

---

## 1. Service Topology & Health Checks
- **Authoritative Backend:** Flask (`/api/v1`, Jinja portals `/admin`, `/seller/*`, `/rider/dashboard`) deployed via Azure Web App (`nexhaat` and `nexhut` workflows preserved).
- **Auxiliary Web/AI Service:** Express (`server.ts`, port `3000` in preview) serving React SPA, preview `/api/v1`, `/api/download/apk/info`, and server-side Gemini calls.
- **Native Client:** Android (`com.nexhaat.app`), fail-closed release signing pipeline.
- **Health endpoint:** Check Flask `/api/v1/health` (and DB connectivity) after every authorized deployment before switching traffic.

---

## 2. Database Backup & Restore Procedure (Updated for `SEC-006`)
1. Confirm `pg_dump` / `psql` are installed and DB credentials exist in secret storage only.
2. Invoke Flask CLI backup helper (`app.services.backup.backup_database`) — passes credentials exclusively via restricted `env` (`PGPASSWORD` + `PGSSLMODE`/`PGSSLROOTCERT`) with zero passwords in `argv`.
3. Verify backup file is non-empty, checksum it (`sha256sum`), and store encrypted off-host.
4. Perform quarterly restore drills against a **disposable staging database** — never test restores against production.

---

## 3. Rollback & Incident Escalation
- **Application rollback:** Redeploy the previous CI-verified commit artifact SHA (pinned in `main_nexhaat.yml` / `main_nexhut.yml`) via the `Production` environment approval gate.
- **Migration safety:** Use additive expand-migrate-contract changes. Never drop/truncate production tables without an approved recovery plan and verified backup.
- **Payment discrepancy / stuck refund:** Hold shipment, inspect `Payment.attempts` and `PaymentRefund` records in Flask `/admin` (never trust browser redirects), and use `POST /api/v1/admin/refunds/<id>/refresh` after SSLCOMMERZ reconciliation.
- **Credential exposure:** Revoke and rotate affected keys immediately (owner-authorized only), invalidate active Flask sessions (`auth_version` bump), and audit `AuditEvent` records.
- **Firestore rules deployment:** Deploy hardened `/firestore.rules` (Phase 32 `SEC-005`) only through an authorized Firebase deployment window after emulator verification.
