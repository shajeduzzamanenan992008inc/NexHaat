# PHASE 82 — Node.js 24 Runtime Recovery

**Date:** 2026-12-24  
**Status:** BLOCKED (container provides Node `v22.24.0` only; no Node 24 binary or version manager)

## Findings

- `node --version`: `v22.24.0` (`/usr/local/bin/node`)
- `npm --version`: `10.9.9`
- `NODE_VERSION` env var: `22.24.0`
- Version managers (`nvm`, `fnm`, `volta`, `asdf`, `mise`, `n`): all **MISSING**
- Container binary search (`find / -maxdepth 4 -name node -type f`): only `/usr/local/bin/node`
- `package.json` `engines.node`: `>=24.12.0`
- `package-lock.json` root `engines.node`: `>=24.12.0`
- Lockfile entries requiring `>=24.12.0`: **18** (`@firebase/ai`, `@firebase/app`, `@firebase/app-check`, `@firebase/app-check-compat`, `@firebase/app-compat`, `@firebase/auth-compat`, `@firebase/auth-compat/node_modules/@firebase/auth`, `@firebase/component`, `@firebase/database`, `@firebase/database-compat`, `@firebase/firestore`, `@firebase/firestore-compat`, `@firebase/functions`, `@firebase/functions-compat`, `@firebase/storage`, `@firebase/storage-compat`, `@firebase/util`, `firebase/node_modules/@firebase/auth`)
- Total lockfile entries referencing Node 22/23/24: **51**
- Local workflows declaring `NODE_VERSION: "24"`: 4 (`ci.yml`, `android-ci.yml`, `android-emulator-e2e.yml`, `android-release.yml`)

## Verification Executed Under Node `v22.24.0`

- `npm ls --all`: exit `0` (`1634` stdout lines, `0` stderr lines) — LOCALLY VERIFIED
- `npm test`: exit `0` (`132/132` passed, `0` failed, `0` skipped) — LOCALLY VERIFIED

## Engine Constraint Compliance

- Firebase packages were **NOT** downgraded.
- No Node 24 execution result was fabricated.
- **Required owner/platform action:** Run CI on GitHub Actions Node 24 runners (`NODE_VERSION: "24"`) or upgrade the hosted runtime image to Node `>=24.12.0`.
