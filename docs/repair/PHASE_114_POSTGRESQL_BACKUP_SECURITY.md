# PHASE 114 — Atomic PostgreSQL Backup Write & Security Verification

**Date:** 2026-12-24  
**Status:** `IMPLEMENTED_LOCAL_STDLIB_VERIFIED` (`pytest` & live `pg_dump` remain `BLOCKED`)

## 1. Change Summary (Minimal, Security-Hardened)

### `app/services/backup.py` (`8370B`, SHA-256 `5f9a403767b11cf4...d6cb0224`)
Upgraded `_pg_backup(destination)` to eliminate partial-file overwrite risk and race conditions on concurrent runs:
1. Ensures parent directory exists (`destination.parent.mkdir(parents=True, exist_ok=True)`).
2. Allocates a unique sibling temporary file with mode `0600` using `tempfile.mkstemp(prefix=f".{destination.name}.", suffix=".tmp", dir=str(destination.parent))` and immediately closes the fd (`os.close(fd)`).
3. Runs `pg_dump --no-owner --file <tmp_path> <conn_args>` with `env` carrying `PGPASSWORD` (never in argv).
4. Rejects non-zero exit codes **and** missing/empty output (`tmp_path.stat().st_size == 0`) with redacted `RuntimeError` messages.
5. Atomically commits the completed dump via `os.replace(tmp_path, destination)`.
6. Cleans up only its own `tmp_path` via `_unlink_quietly(tmp_path)` in `finally` when `not replaced`, never deleting a pre-existing valid backup.

### `tests/test_backup_security.py` (`12831B`, SHA-256 `f7effb0f2a70a0bc...3440ea43`)
Total pytest test functions: **13** (`9` original + `3` Phase 94 + `1` Phase 114):
- Updated `test_pg_backup_excludes_password_and_url_from_argv_and_preserves_ssl` to use `tmp_path`, write to `--file`, and assert `0o600` mode + destination presence.
- Updated the 3 Phase 94 tests to write to `--file` and assert zero leftover `.*.tmp` files.
- Added `test_pg_backup_atomic_replacement_and_empty_output_guard` verifying empty dump rejection preserves existing backup and valid dump atomically replaces it with zero leftover temp files.

## 2. Verification Executed (Explicitly NOT `pytest`)

| Check | Exit | Result | Notes |
|---|---:|---|---|
| `py_compile` on `app/services/backup.py` | `0` | `PASS` | Python `3.11.2` |
| `py_compile` on `tests/test_backup_security.py` | `0` | `PASS` | Python `3.11.2` |
| Isolated stdlib AST execution of `_unlink_quietly` + `_pg_backup` | `0` | `7/7 PASS` | **NOT `pytest`**; real `pg_dump` unavailable |

Covered stdlib AST scenarios:
1. `first_time_backup_0600_no_tmp` — PASS
2. `atomic_replacement_existing_backup` — PASS
3. `failed_pg_dump_preserves_existing_and_redacts` — PASS
4. `oserror_preserves_existing_and_redacts` — PASS
5. `empty_output_guard_preserves_existing` — PASS
6. `distinct_temp_filenames` — PASS
7. `missing_executable_clear_error` — PASS

## 3. Remaining Gap

- Execute `python -m pytest -q tests/test_backup_security.py` on a full Python environment (CI) and verify live `pg_dump`/`pg_restore` against a disposable PostgreSQL instance before claiming production verification.
