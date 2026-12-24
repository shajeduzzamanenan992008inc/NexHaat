# Phase 55 — PostgreSQL Backup Security Closure

**Date:** 2026-12-23
**Status:** **HARDENED IN LOCAL SOURCE** (`pytest` runtime execution & disposable PG drill **BLOCKED**)

## 1. Source Inspection — `app/services/backup.py`

Confirmed `_pg_connection_args_and_env()`, `_pg_backup()`, and `_pg_restore()` in the local workspace already implement credential-safe execution:

- **URL parsing:** `sqlalchemy.engine.make_url(raw_url)` inside `try/except`, raising a generic `RuntimeError("PostgreSQL database URI could not be parsed.") from None` on failure (no password/URL leaked).
- **No password or URL in argv:** Passes only `--host`, `--port`, `--username`, `--dbname` to `pg_dump`/`psql`.
- **Restricted subprocess environment:** Copies only allowlisted OS keys (`PATH`, `HOME`, `TMPDIR`, `TEMP`, `TMP`, `LANG`, `LC_ALL`, `SYSTEMROOT`, `WINDIR`); unrelated app secrets are excluded.
- **Credential passing:** Sets `env["PGPASSWORD"] = str(parsed.password)` (never in argv, never written to a plaintext file needing cleanup).
- **TLS/SSL & options preserved:** Maps `sslmode`, `sslrootcert`, `sslcert`, `sslkey`, `sslcrl`, `connect_timeout`, `options`, `application_name` → `PGSSLMODE`, `PGSSLROOTCERT`, `PGSSLCERT`, `PGSSLKEY`, `PGSSLCRL`, `PGCONNECT_TIMEOUT`, `PGOPTIONS`, `PGAPPNAME`.
- **Error redaction:** Captures `stdout`/`stderr`, checks `returncode != 0`, and raises fixed redacted `RuntimeError` messages; wraps `OSError` with `from None`.
- **Missing executable check:** Uses `shutil.which("pg_dump")` / `shutil.which("psql")` and fails closed with clear errors.

*(Note: Because remote GitHub `main` could not be inspected in this container, the owner must confirm this local version of `app/services/backup.py` matches or is reconciled onto GitHub `main`.)*

## 2. Regression Tests Added — `tests/test_backup_security.py`

Preserved all 5 existing tests and added **4** new mocked unit test functions (total **9** test functions):

1. `test_pg_ipv6_host_and_options_are_preserved` — IPv6 host `[::1]`, special-char password, `PGOPTIONS`, `PGAPPNAME`, `PGSSLMODE`.
2. `test_pg_restore_failure_redacts_stderr_and_password` — non-zero `psql` exit redacts raw URI & password.
3. `test_pg_start_oserror_redacts_uri_and_password` — `OSError` starting `pg_dump` / `psql` redacts raw URI & password.
4. `test_pg_missing_executable_raises_clear_error` — missing `pg_dump` / `psql` fails cleanly.

## 3. Verification Status

- `py_compile.compile('tests/test_backup_security.py', doraise=True)`: **PASS**
- `python3 -m compileall -q app migrations tests run.py`: **PASS**
- `pytest tests/test_backup_security.py`: **BLOCKED** (`pytest` not installed in container).
- Disposable PostgreSQL `pg_dump`/`psql` TLS integration test: **BLOCKED** (no PostgreSQL instance or client binaries in container).
- Mocked unit tests do **not** prove a live PostgreSQL backup/restore succeeds.
