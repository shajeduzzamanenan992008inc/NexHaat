# Phase 32 — Security Remediation Report (`SEC-005`, `SEC-006`)

**Date:** 2026-12-23  
**Scope:** Firestore security rules hardening, PostgreSQL backup/restore credential hygiene, and verification status

---

## 1. Remediated Findings

### 1.1 `SEC-005` — Firestore `isAdmin()` Missing `email_verified` & Profile Self-Escalation Guard
- **File changed:** `/firestore.rules`
- **Root cause:**
  1. `isAdmin()` matched `request.auth.token.email == 'enan992008microsoft.mail@gmail.com'` without requiring `request.auth.token.email_verified == true`.
  2. `users/{userId}` `create` and `update` did not invoke `isValidId(userId)` and did not prevent non-admin clients from self-assigning `role` (e.g., `'admin'`) or `isPrime: true` or mutating `createdAt` / `userId`.
- **Fix applied:**
  - Updated `isAdmin()` to require `request.auth.token.email_verified == true && request.auth.token.email == 'enan992008microsoft.mail@gmail.com'`.
  - Applied `isValidId(userId)` on `users/{userId}` `create`, `update`, and `delete`.
  - Restricted `users/{userId}` `create` so `role` (if present) must equal `'customer'` and `isPrime` (if present) must equal `false`.
  - Restricted `users/{userId}` `update` so non-admins cannot alter `role`, `isPrime`, `createdAt`, or `userId` (checked via `affectedKeys().hasAny(...)`).
- **Client compatibility verified:** Checked `/src/context/AppContext.tsx:292-313` — new user docs write `role: 'customer'`, `isPrime: false`; existing user merge updates write `userId` (unchanged), `name`, `email`. Compatible.
- **Deployment status:** **Updated in source ONLY — NOT deployed to Firebase.** Live Firestore rules remain unchanged until an authorized operator deploys them.
- **Firestore rules emulator / ESLint plugin:** **NOT RUN** (Java/emulator and `@firebase/eslint-plugin-security-rules` are not installed in this container).

### 1.2 `SEC-006` — PostgreSQL Backup/Restore Passing DB URL & Password via CLI Arguments
- **Files changed:** `/app/services/backup.py`, `/tests/test_backup_security.py`
- **Root cause:** `_pg_backup()` and `_pg_restore()` passed `_database_url_for_tools()` (including the database password) directly as a command-line argument to `pg_dump` and `psql`, exposing credentials to local process listings (`/proc/<pid>/cmdline`, `ps`).
- **Fix applied:**
  - Replaced `_database_url_for_tools()` with `_pg_connection_args_and_env()` using `sqlalchemy.engine.make_url()`.
  - Passes `--host`, `--port`, `--username`, and `--dbname` via CLI flags — zero passwords and zero raw URLs in `argv`.
  - Passes `PGPASSWORD` via a **minimal restricted environment dictionary** (only safe baseline vars `PATH`, `HOME`, `TMPDIR`, `TEMP`, `TMP`, `LANG`, `LC_ALL`, `SYSTEMROOT`, `WINDIR` plus PostgreSQL libpq vars). Unrelated app secrets in `os.environ` are **not** inherited by `pg_dump` / `psql`.
  - Preserves TLS/SSL and connection options from URI query parameters: `sslmode`→`PGSSLMODE`, `sslrootcert`→`PGSSLROOTCERT`, `sslcert`→`PGSSLCERT`, `sslkey`→`PGSSLKEY`, `sslcrl`→`PGSSLCRL`, `connect_timeout`→`PGCONNECT_TIMEOUT`, `options`→`PGOPTIONS`, `application_name`→`PGAPPNAME`.
  - Supports Unix domain socket paths via `host` query parameter.
  - Wraps URL parsing and subprocess `OSError` failures with `from None` and returns static safe error messages that never contain the URI, password, host, or raw stderr.
  - SQLite backup/restore, `PRAGMA integrity_check`, and missing-tool `RuntimeError` messages remain unchanged.
- **Regression tests added:** `/tests/test_backup_security.py` (5 unit tests covering password/URL exclusion from argv, restricted env, SSL preservation, Unix sockets, failure redaction, and parse-error redaction).
- **Execution status:**
  - `python3 -m compileall -q app/services/backup.py tests/test_backup_security.py`: **run in Phase 39 verification**.
  - `pytest tests/test_backup_security.py`: **NOT RUN** (`pytest` and `sqlalchemy`/`flask` are not installed in this container).
  - Real `pg_dump`/`psql` execution: **NOT RUN** (no PostgreSQL runtime in this container).

---

## 2. Residual Security Notes

| ID | Area | Status | Notes |
|---|---|---|---|
| `SEC-005` | `firestore.rules` | **FIXED IN SOURCE / DEPLOY PENDING** | Requires authorized Firebase rules deployment and emulator verification. |
| `SEC-006` | `app/services/backup.py` | **FIXED IN SOURCE / RUNTIME PENDING** | Requires `pytest` run in Python CI and PostgreSQL `pg_dump`/`psql` verification against a staging DB. |
| `SEC-007` | Express / React dev deps | **OPEN (LOW-MODERATE)** | `npm audit --audit-level=moderate` previously reported 4 moderate dev-only transitive advisories via `vite-plugin-pwa` → `workbox-build`. |
| `SEC-008` | Node runtime alignment | **OPEN (ADVISORY)** | 18 `@firebase/*` packages declare `engines.node >=24.12.0` vs CI `node-version: "22"`. |
| `SEC-009` | Live provider secrets | **OWNER ACTION** | Verify rotation/configuration of `SECRET_KEY`, payment, email, SMS, Telegram, S3, and Gemini secrets outside Git. |

---

## 3. Additional Baseline Checks
- No hardcoded secrets, private keys, or API keys introduced.
- No Firestore deployment, rule push, or production action performed.
- Existing `orders` and `reviews` read-only client rules in `firestore.rules` preserved (Flask remains authoritative for writes).
