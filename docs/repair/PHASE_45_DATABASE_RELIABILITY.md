# Phase 45 — Database & Migration Reliability

**Date:** 2026-12-23
**Verdict:** `CONDITIONAL / BLOCKED` (PostgreSQL runtime backup/restore & `alembic upgrade` blocked; real test bug in `tests/test_backup_security.py` **FIXED**)

## 1. Scope
Recalculate the Alembic revision graph via static AST analysis, inspect applied migration `migrations/versions/20261031_01_banners.py` **read-only**, verify `app/services/backup.py` (`SEC-006`) and its unit tests in `tests/test_backup_security.py`, and record PostgreSQL runtime verification limits honestly.

## 2. Files Inspected
- `/migrations/versions/*.py` (35 files via AST)
- `/migrations/versions/20261031_01_banners.py` (read-only)
- `/app/services/backup.py` (lines 1–221)
- `/tests/test_backup_security.py` (lines 1–127)

## 3. Files Modified
- `/tests/test_backup_security.py` — **FIXED real test bug** discovered during line-by-line review.

## 4. Exact Changes
- In `/tests/test_backup_security.py`, `PG_SECRET = "s3cr3t!P@ss%2026"` was interpolated **unencoded** into `PG_URI`. Because it contained an unencoded `@` and a literal `%20`, SQLAlchemy's `make_url()` would either fail to parse or decode `%20` into a space (`' '`), breaking `assert captured["env"]["PGPASSWORD"] == PG_SECRET` in CI `pytest`.
- Imported `quote` from `urllib.parse` and encoded `PG_SECRET` with `quote(PG_SECRET, safe='')` when constructing `PG_URI`. Verified round-trip via `urllib.parse.urlsplit` + `unquote` (`PASS`).

## 5. Commands Executed
- Python AST migration graph audit (revision uniqueness, roots, heads, missing parents, DFS cycle check).
- Python AST duplicate function-definition check on `migrations/versions/20261031_01_banners.py`.
- Python `urllib.parse` round-trip check on the fixed `PG_URI`.
- `python3 -m compileall -q app migrations tests run.py wsgi.py scripts`.

## 6. Actual Results
- **Alembic AST graph:** `MIGRATIONS=35`, `UNIQUE=35`, `DUPS=[]`, `ROOTS=['20260928_01']`, `HEADS=['20261104_01']`, `MISSING_PARENTS=[]`, `CYCLES=[]`. Single linear head confirmed statically.
- **`migrations/versions/20261031_01_banners.py` (READ-ONLY — NOT EDITED):**
  - Confirmed duplicate definition `DUPLICATE_DEF: _check_column_type_legacy_sqlite at lines [142, 191]`.
  - Lines `118` and `120` DO call `_check_column_type_legacy_sqlite(...)`, which executes the second definition (lines `191–220`), shadowing the first definition (lines `142–175`) — Ruff `F811` will flag this redefinition.
  - Line `4` docstring states `Revises: 20261012_03`, whereas line `28` sets `down_revision = "20261012_04"`.
  - Left untouched per policy (never edit already-applied migrations without explicit authorization and deployment-history verification).
- **`app/services/backup.py` (`SEC-006`):**
  - Uses `sqlalchemy.engine.make_url` + password-free CLI flags (`--host`, `--port`, `--username`, `--dbname`).
  - Minimal allowlisted `env` (`PATH`, `HOME`, `TMPDIR`, `TEMP`, `TMP`, `LANG`, `LC_ALL`, `SYSTEMROOT`, `WINDIR`, `PGPASSWORD`, plus SSL/connection env vars mapped from URI query params).
  - Supports Unix socket `host` query param.
  - Suppresses raw URIs/stderr via `from None` redacted `RuntimeError` messages.
  - SQLite backup/restore uses `sqlite3.Connection.backup()` + `PRAGMA integrity_check` + `users` table presence check.
- **`tests/test_backup_security.py`:** URI encoding bug fixed; round-trip verified (`BACKUP_TEST_URI_ROUNDTRIP=PASS`).

## 7. Test Counts / Exit Codes
- Alembic AST check: `exit 0` (`35` revisions, `1` head).
- Backup URI round-trip check: `exit 0` (`PASS`).
- `compileall`: `exit 0`.
- `pytest tests/test_backup_security.py`: **NOT RUN** (`pytest`/`sqlalchemy` unavailable).

## 8. Blocked Checks & Reasons
- `flask --app run.py db heads` and disposable SQLite/PostgreSQL `upgrade` execution: **BLOCKED** (`flask`, `alembic`, `sqlalchemy`, PostgreSQL absent).
- Disposable PostgreSQL `pg_dump` / `psql` backup-and-restore verification: **BLOCKED** (`pg_dump`/`psql`/PG server absent).

## 9. Security Impact
Preventing raw credentials from entering process `argv` and unrelated app secrets from leaking into subprocess environments closes `SEC-006`. Fixing `test_backup_security.py` ensures the regression test actually verifies percent-encoded special characters cleanly when CI runs `pytest`.

## 10. Feature-Preservation Confirmation
All 35 migrations preserved untouched; SQLite backup/restore flow unchanged.

## 11. Remaining Owner Actions
1. Run `pytest tests/test_backup_security.py` and `flask --app run.py db heads` in Python CI.
2. Execute a disposable PostgreSQL `upgrade` + `backup_database()` + `restore_database()` drill with TLS (`sslmode=verify-full`) before production go-live.
3. Explicitly approve (or leave frozen) whether to clean up the dead shadowed function/docstring in `20261031_01_banners.py` after checking production `alembic_version` history.
