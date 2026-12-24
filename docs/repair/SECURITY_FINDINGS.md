# NexHaat — Security Findings Report

- **Date:** `2026-12-23`
- **Phases Covered:** `Phase 03` (structured audit & safe Express hardening)
- **Status:** **IN PROGRESS** — No Critical/High hardcoded-secret or unsafe-sink defects found in inspected files; external/multi-instance/dev-dependency items documented honestly.

## 1. Verified Safeguards Checked

| Area | Files Inspected | Result |
|---|---|---|
| Hardcoded secrets / unsafe DOM & exec sinks | `app/`, `src/`, `server*.ts`, `android/app/src/` | **PASS (0 findings)** — grep found only benign password-clearing/validation strings |
| Firestore security rules | `/firestore.rules` | **PASS** — default-deny catch-all, owner/admin read guards, client writes to `/orders` and `/reviews` blocked |
| Flask auth & 2FA | `/app/api/routes/auth.py` (lines `1–250`) | **PASS** — `MAX_PASSWORD_LENGTH` bound, login throttling, timing-safe `hmac.compare_digest` for OTP verification, `session.clear()` before 2FA challenge issuance, audit trail |
| SSLCOMMERZ client | `/app/services/sslcommerz.py` (lines `1–140`) | **PASS** — HTTPS enforced in production, strict host allowlist (`sandbox.sslcommerz.com` vs `securepay.sslcommerz.com`), `allow_redirects=False`, configurable timeout, safe errors without secret leakage |
| Telegram webhook helper | `/app/telegram/common.py` (lines `1–120`) | **PASS** — `hmac.compare_digest` secret verification, DB-backed update idempotency (`ProcessedTelegramUpdate`), DB-backed rate limit (`TelegramRateLimit`) with HMAC-hashed user IDs |
| Express security middleware | `/serverSecurity.ts` | **PASS + HARDENED** — exact origin allowlist (`credentials: false`), JSON object enforcement, rate limit, concurrency limit, safe error logging (`12/12` + `58/58` Node tests passing). Fixed premature client disconnect slot leak (`response.once('close', release)`) |

## 2. Open Security & Hardening Findings

| Issue ID | Severity | Component | Finding & Recommended Action | Status |
|---|---|---|---|---|
| `SEC-001` | `P2` | Node dev-build dependencies (`package-lock.json`) | `npm audit --audit-level=moderate` reports **4 moderate** transitive vulnerabilities (`glob` `9.0.0–13.0.7`, `minimatch` `7.0.0–11.0.7`) via `vite-plugin-pwa` -> `workbox-build`. Fix suggestion is a breaking downgrade (`vite-plugin-pwa@1.1.0`). Do **not** blindly downgrade; evaluate upstream patched `vite-plugin-pwa` / `workbox-build` release. | OPEN (documented) |
| `SEC-002` | `P2` | `/serverSecurity.ts` (`createRateLimit`, line `55`) | Rate-limit buckets are stored in an in-memory `Map` (single-instance only). Acceptable for preview/single process; use a shared store (e.g., Redis) if Express runs horizontally scaled in production. | OPEN (architecture note) |
| `SEC-003` | `P1` | External / runtime verification | CodeQL (`codeql.yml`), GitHub Dependency Review (`dependency-review.yml`), ClamAV/S3 quarantine scanning, live SSLCOMMERZ IPN validation, Flask CSRF/session tests (`pytest`), and multi-role RBAC negative tests remain unexecuted in this container (`ENV-001`). | BLOCKED (`ENV-001`) |
| `SEC-004` | `P2` | `/src/lib/authValidation.ts` (line `187`) | Client-side validation message checks minimum password length of 6 characters; verify parity against Flask backend's authoritative `MIN_PASSWORD_LENGTH` policy in Phase 05. | OPEN (Phase 05 check) |

## 3. Fixed in Phase 03
- **`SEC-FIX-001` (`/serverSecurity.ts:112`):** Added `response.once('close', release);` inside `createConcurrencyLimit` so aborted/disconnected client connections release concurrency slots immediately instead of holding them until `maximumHoldMs` (`320_000` ms). Verified with `node --import tsx --test tests-node/*.test.ts tests-node/*.test.mjs` (`58/58` PASS).
