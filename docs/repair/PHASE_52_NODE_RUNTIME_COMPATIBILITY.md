# Phase 52 — Node.js Engine Compatibility Recovery

**Date:** 2026-12-23
**Status:** Verified Mismatch Documented (`OWNER ACTION REQUIRED` for lockfile/runtime alignment)

## 1. Observed Runtime & Tooling

- **Container Node.js:** `v22.24.0`
- **Container npm:** `10.9.9`
- **Container lockfile state:** `package-lock.json` absent; platform-generated `bun.lock` present.
- **`package.json` `engines`:** Not declared.
- **`package.json` `@types/node`:** `^22.13.4`

## 2. Installed Transitive `engines.node` Scan

Scanning `node_modules/**/package.json` found **17** `@firebase/*` packages declaring `engines.node: ">=24.12.0"`:

- `@firebase/ai@3.2.0`
- `@firebase/app@0.16.8`
- `@firebase/app-check@0.14.0`
- `@firebase/app-check-compat@0.5.0`
- `@firebase/app-compat@0.5.24`
- `@firebase/auth@1.13.13`
- `@firebase/auth-compat@0.6.18`
- `@firebase/component@0.7.6`
- `@firebase/database@1.1.8`
- `@firebase/database-compat@2.1.10`
- `@firebase/firestore@4.21.0`
- `@firebase/firestore-compat@0.4.19`
- `@firebase/functions@0.15.0`
- `@firebase/functions-compat@0.5.1`
- `@firebase/storage@0.14.7`
- `@firebase/storage-compat@0.4.7`
- `@firebase/util@1.15.4`

*(Note: Previous reports cited 18 packages; the current installed `node_modules` scan yielded 17 direct `@firebase/*` packages matching Node 23/24/25 engine ranges.)*

## 3. Workflow Node Version Declarations

| Workflow | `NODE_VERSION` / `node-version` |
|---|---|
| `.github/workflows/android-ci.yml` | `NODE_VERSION: "24"` (lines 30, 66, 117, 191) |
| `.github/workflows/android-emulator-e2e.yml` | `NODE_VERSION: "24"` (lines 28, 57) |
| `.github/workflows/android-release.yml` | `NODE_VERSION: "24"` (lines 34, 143) |
| `.github/workflows/ci.yml` | **ABSENT from this workspace snapshot** |

## 4. Compatibility Verification in Current Container (`v22.24.0`)

- `tsc --noEmit`: **PASS**
- `tsc && vite build`: **PASS**
- `npm test`: **132 passed, 0 failed** (Node 22.24.0)
- `npm ci` / `npm ls --all`: **NOT RUN** (`package-lock.json` is absent in this workspace snapshot).

## 5. Safe Resolution Recommendation

- Do **not** downgrade `firebase` to hide engine requirements and do **not** regenerate/replace the canonical `package-lock.json` inside this container.
- In a clean Git clone with `package-lock.json`: standardize CI (`ci.yml`), `package.json` `engines.node`, and `@types/node` on **Node `24.12+`** (matching the existing `NODE_VERSION: "24"` already configured in all 3 Android workflows), then verify `npm ci`, `npm ls --all`, `npm run lint`, `npm run build`, and `npm test` on Node 24.
