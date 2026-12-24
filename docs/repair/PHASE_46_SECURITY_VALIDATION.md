# Phase 46 — Firestore & Security Rule Validation

**Date:** 2026-12-23
**Verdict:** `FIXED IN SOURCE / NOT DEPLOYED` (`SEC-005` verified statically in `/firestore.rules`; emulator & deployment `BLOCKED` / not authorized)

## 1. Scope
Perform a line-by-line static security audit of `/firestore.rules`, check Express security controls (`serverSecurity.ts`, `server.ts`), run a repository-wide secret/credential scan, and verify role/ownership/CORS/rate-limit/error-handling posture.

## 2. Files Inspected
- `/firestore.rules` (lines 1–57)
- `/serverSecurity.ts` (lines 1–192)
- `/server.ts` (security middleware, CORS, concurrency, APK fail-closed, Live WS origin check)
- `/firebase-applet-config.json` (public client config check)

## 3. Files Modified
None in Phase 46 (no Firestore rule deployment or cloud DB mutation performed).

## 4. Exact Changes
None.

## 5. Commands Executed
- Secret/credential regex scan (`BEGIN .* PRIVATE KEY`, `AKIA...`, `ghp_...`, `AIzaSy...`, `sk-...`, `xox...`) across workspace excluding `node_modules`, `dist`, `.git`, `package-lock.json`, `bun.lock`.
- `grep -nE 'cors|rateLimit|Concurrency|requireJsonObject|safeJsonErrorHandler|...|APK_NOT_AVAILABLE' server.ts`.

## 6. Actual Results
- **`/firestore.rules` static audit (`SEC-005`):**
  - Default-deny catch-all: `match /{document=**} { allow read, write: if false; }` (lines 5–7). **PASS**.
  - Admin claim check: `isAdmin()` requires `request.auth != null && request.auth.token.email_verified == true && request.auth.token.email == 'enan992008microsoft.mail@gmail.com'` (lines 17–21). **PASS (prevents unverified-email spoof)**.
  - Document ID check: `isValidId(id)` enforces string, `<= 128`, `^[a-zA-Z0-9_\-]+$` (lines 23–25). **PASS**.
  - `users/{userId}` create: requires owner, `userId == userId`, blocks self-assigned `role != 'customer'` and `isPrime != false` (lines 30–34). **PASS**.
  - `users/{userId}` update: owner or admin, preserves `userId`, blocks non-admin mutation of `['role', 'isPrime', 'createdAt', 'userId']` (lines 35–38). **PASS**.
  - `users/{userId}` delete: admin-only (line 39). **PASS**.
  - `orders/{orderId}` & `reviews/{reviewId}`: client `create, update, delete: if false` (Flask-authoritative); orders read restricted to owner or admin (lines 43–54). **PASS**.
  - **Defense-in-depth note (non-blocking):** `users/{userId}` does not restrict arbitrary extra keys via `hasOnly(...)` or enforce strict string length limits on optional profile fields; owner may tighten in a future schema-locked rules revision.
  - **Deployment state:** **NOT deployed** to Firestore (`ai-studio-nexhaat-2886ba34-0a41-4536-81cb-653aa6c3a2c5`).
- **Express security (`serverSecurity.ts` + `server.ts`):**
  - Exact origin allowlist via `getAllowedOrigins` (rejects invalid URLs, credentials, non-exact origins); `credentials: false` on Express auxiliary CORS.
  - In-memory rate limiter (`createRateLimit` with `Retry-After` and 10k bucket cap).
  - Concurrency limiter (`createConcurrencyLimit`) releases on both `finish` and `close` (no slot leak on aborted connections).
  - Strict `requireJsonObject` (`415`/`400`), `safeJsonErrorHandler` (`413`/`400`/`500` redacted error name only).
  - Live WebSocket checks `isAllowedLiveOrigin`.
  - APK download fails closed (`404 APK_NOT_AVAILABLE` / `unavailable`).
  - Express preview auth does **not** override Flask identity/session/authorization.
- **Secret scan:** **0** private keys, AWS keys, GitHub tokens, OpenAI keys, or Slack tokens found. Only match: `firebase-applet-config.json:4` (public Firebase browser `apiKey`, standard client configuration protected by Security Rules).

## 7. Test Counts / Exit Codes
- `tests-node/server-security.test.ts`: included in 128/128 PASS run (Phase 49).
- Secret scan: `0` leaked private credentials (`exit 0`).

## 8. Blocked Checks & Reasons
- Firestore Security Rules Emulator tests: **BLOCKED** (Firestore Emulator & Java absent).
- `@firebase/eslint-plugin-security-rules`: **BLOCKED** (package not installed).
- Firestore rules deployment: **NOT AUTHORIZED / NOT PERFORMED**.
- ClamAV upload scan & S3/private quarantine runtime verification: **BLOCKED** (`clamscan`/bucket unavailable).

## 9. Security Impact
Source rules close `SEC-005`, but **production exposure persists until the hardened `/firestore.rules` is deployed** by an authorized operator.

## 10. Feature-Preservation Confirmation
Customer profile sync, Flask-authoritative orders/reviews, and Express AI/science/media endpoints preserved without weakening any control.

## 11. Remaining Owner Actions
1. Test `/firestore.rules` against the Firebase Local Emulator Suite (Java + `firebase-tools`).
2. Explicitly authorize and deploy `/firestore.rules` to Firestore DB `ai-studio-nexhaat-2886ba34-0a41-4536-81cb-653aa6c3a2c5`.
3. Verify live CORS allowlists, ClamAV scanning, and private upload storage policies in staging.
