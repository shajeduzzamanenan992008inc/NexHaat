# PHASE 94 — PostgreSQL Backup Failure Safety

**Date:** 2026-12-24  
**Status:** FIXED & verified via isolated stdlib AST execution (`5/5`); full `pytest` run `BLOCKED`

## Root Cause Confirmed

In `app/services/backup.py`, `_pg_backup(destination)` invoked `pg_dump --no-owner --file <destination>` without removing a newly created incomplete file if `pg_dump` raised `OSError` or exited non-zero.

## Minimal Safe Change Applied

1. **`/app/services/backup.py`**
   - Added `_unlink_quietly(path)` (`Path(path).unlink(missing_ok=True)` guarding `OSError`).
   - Recorded `existed_before = destination.exists()` before launching `pg_dump`.
   - On `OSError` or `result.returncode != 0`, removes `destination` **only if `not existed_before`** — pre-existing valid backups are never deleted.
   - Preserved password-free argv, restricted env allow-list, TLS parameter forwarding, redacted errors (`from None`), missing-binary error, and successful output retention.
   - Does not affect public contracts.
   - Follow-up note: atomic temp-file write + `os.replace` for in-place overwrites can be added once CI runs `pytest` to verify the updated mock contract.
2. **`/tests/test_backup_security.py`**
   - Added 3 pytest regression tests: `test_pg_backup_success_retains_output_file`, `test_pg_backup_failure_removes_own_partial_output`, `test_pg_backup_failure_does_not_delete_preexisting_backup`.

## Verification Evidence

- **`python3 -m compileall -q app migrations tests run.py`**: exit `0` (`LOCALLY VERIFIED`).
- **Isolated stdlib AST verification** of `_unlink_quietly` + `_pg_backup` (`5/5` scenarios passed: success retention, non-zero exit partial removal + redaction, `OSError` partial removal + redaction, pre-existing file preserved on failure, missing `pg_dump` clean error) — **explicitly NOT pytest**.
- **`pytest tests/test_backup_security.py`**: **`BLOCKED`** (missing `pytest`, `flask`, `sqlalchemy`).

No live production backup or restore was executed.
