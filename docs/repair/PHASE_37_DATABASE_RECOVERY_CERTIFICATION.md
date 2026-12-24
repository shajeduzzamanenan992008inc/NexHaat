# Phase 37 — Database, Migration & Recovery Safety Certification

**Date:** 2026-12-23  
**Scope:** Alembic migration chain integrity, backup/restore credential hardening (`SEC-006`), SQLite/PostgreSQL safety, and recovery verification.

---

## 1. Migration Graph Integrity (Static AST Verification)
- Total migration files checked: **35** (exact count verified in Phase 39).
- Unique revision IDs: **35**.
- Single intended head: **`20261104_01`**.
- `flask --app run.py db heads`: **NOT RUN** (`flask`/`alembic` Python packages unavailable in this container).

---

## 2. Applied Migration Audit (`migrations/versions/20261031_01_banners.py`) — READ-ONLY
- **Finding `DB-001`:** Duplicate definition of `_check_column_type_legacy_sqlite` at lines `142–175` and `191–220`. Neither copy is called by `_check_column_type` (which delegates to `_type_compatible`). **Low runtime risk (dead shadowed helper)**; flagged by Ruff `F811` in static lint.
- **Finding `DB-002`:** Module docstring references `20261012_03` while `down_revision` is `"20261012_04"`.
- **Action taken:** **UNTOUCHED** pending explicit repository-owner approval (hard rule: never edit already-applied migrations without coordinated authorization).

---

## 3. Backup & Restore Security (`SEC-006` Fixed in Source)
- `/app/services/backup.py` no longer passes the PostgreSQL connection URI or password in `pg_dump` / `psql` CLI arguments.
- Connection parameters use explicit `--host`, `--port`, `--username`, `--dbname` flags with `PGPASSWORD` and SSL/TLS options (`PGSSLMODE`, `PGSSLROOTCERT`, `PGSSLCERT`, `PGSSLKEY`, `PGSSLCRL`, `PGCONNECT_TIMEOUT`, `PGOPTIONS`, `PGAPPNAME`) in a minimal restricted subprocess environment.
- SQLite online backup, restore, and `PRAGMA integrity_check` verification remain unchanged.
- `/tests/test_backup_security.py` added with 5 unit tests (executed once Python CI / `pytest` runs).

---

## 4. Runtime Verification Gaps
- PostgreSQL migration upgrade/downgrade test: **NOT RUN** (no PostgreSQL instance in container).
- Live `pg_dump` / `psql` backup-restore drill: **NOT RUN** (no PostgreSQL client/server in container).
- SQLite `pytest` round-trip (`tests/test_security_ops.py`): **NOT RUN** (`pytest`/`flask` unavailable in container).
