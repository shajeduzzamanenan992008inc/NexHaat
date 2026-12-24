# PHASE 85 — Python Security & Backend Regression

**Date:** 2026-12-24  
**Status:** LOCALLY VERIFIED (static audit + stdlib tests); pytest runtime BLOCKED

## `app/services/backup.py` Security Audit (Static)

| Protection | Status | Evidence |
|---|---|---|
| Passwords excluded from argv | VERIFIED (static) | Uses `--host`, `--port`, `--username`, `--dbname`; `PGPASSWORD` passed via restricted `env` |
| Minimal env allow-list | VERIFIED (static) | Copies only `PATH`, `HOME`, `TMPDIR`, `TEMP`, `TMP`, `LANG`, `LC_ALL`, `SYSTEMROOT`, `WINDIR` |
| TLS parameters preserved | VERIFIED (static) | Maps `sslmode`, `sslrootcert`, `sslcert`, `sslkey`, `sslcrl`, `connect_timeout`, `options`, `application_name` |
| Error redaction | VERIFIED (static) | Redacts stderr, parse errors, and `OSError` using `from None` |
| Missing binary handling | VERIFIED (static) | Raises clear `RuntimeError` when `pg_dump`/`psql` missing |
| Partial-file cleanup on `pg_dump` failure | OBSERVATION | `_pg_backup` raises without removing any partially created `destination` file; left unchanged because pytest runtime is unavailable here |

## `tests/test_backup_security.py`

- Present (`218` lines, `7757B`) with `9` pytest test functions covering argv hygiene, TLS mapping, stderr/parse/`OSError` redaction, IPv6/Unix socket URIs, and missing executables.
- Runtime execution via `pytest`: **BLOCKED** (missing `pytest`, `flask`, `sqlalchemy`).

## `firestore.rules` & `firebase-blueprint.json`

- Default-deny catch-all (`allow read, write: if false`).
- Strict field allow-lists and immutable role/privilege escalation guards on `/users/{userId}`.
- Flask remains authoritative for `/orders/{orderId}` and `/reviews/{reviewId}` writes (`allow create, update, delete: if false`).
- **OWNER ACTION REQUIRED:** `isAdmin()` hardcodes `'enan992008microsoft.mail@gmail.com'` while session metadata shows `shajeduzzamanenan992008@gmail.com`. Confirm canonical admin email before deploying rules.
- Firestore rules deployment: **NOT PERFORMED** (strict safety boundary).

## Additional Verified Python Security Tests (Stdlib)

- `tests/test_apk_validator.py`: **`9/9` passed**
- `tests/test_validate_repository_structure.py`: **`5/5` passed** (new in Phase 86)
