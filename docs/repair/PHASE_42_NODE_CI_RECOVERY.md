# Phase 42 — Node.js & CI Compatibility Recovery

**Date:** 2026-12-23
**Verdict:** `OWNER ACTION REQUIRED` (Node 22 vs `@firebase/* >=24.12.0` engine drift documented; no blind unverified CI bump performed)

## 1. Scope
Verify exact `engines.node` declarations across `package-lock.json`, locate all Node version declarations across workflows/scripts/configs, validate `npm ci` reproducibility, review `package.json` test scripts, and evaluate whether updating CI Node version is justified by local evidence.

## 2. Files Inspected
- `/package.json`, `/package-lock.json`
- `/.github/workflows/ci.yml`, `/.github/workflows/android-qa-release.yml`
- `/.github/project-profile.json`, `/.github/scripts/run_project_checks.py`
- `/.github/templates/workflows/node.yml.example`, `/scripts/nexhaat_qa_release_orchestrator.py`
- `/tests-node/` (5 files), `/src/lib/*.test.ts` (13 files)

## 3. Files Modified
- `/tests-node/portal-api-adapters.test.mjs` (added in Phase 47 to extend adapter coverage; verified under Node `v22.24.0`).

## 4. Exact Changes
- Did **not** blindly bump `ci.yml` / `android-qa-release.yml` to Node `24` because Node `24` is not installed in this container and cannot be runtime-tested locally, and `@types/node` is `^22.13.4` with no root `engines.node` field or `.npmrc` (`engine-strict` is unset).
- Kept `npm` + `package-lock.json` canonical; did not commit or alter `bun.lock`.

## 5. Commands Executed
- Python scan of all `engines.node` entries in `package-lock.json`.
- `grep -rnIE 'node-version|NODE_VERSION|"node"\s*:' .github package.json scripts Procfile runtime.txt`
- `npm ci --dry-run`
- `ls -la .npmrc .nvmrc .node-version .python-version`
- `run_project_checks.load_profile()` + `run_project_checks.validate_checks(profile["ci"]["checks"])`

## 6. Actual Results
- **Confirmed `engines.node` drift:** **18 `@firebase/*` packages** in `package-lock.json` declare `"engines": { "node": ">=24.12.0" }`:
  - `@firebase/ai@3.2.0`, `@firebase/app@0.16.8`, `@firebase/app-check@0.14.0`, `@firebase/app-check-compat@0.5.0`, `@firebase/app-compat@0.5.24`, `@firebase/auth-compat@0.6.18`, `@firebase/auth-compat/node_modules/@firebase/auth@1.13.13`, `@firebase/component@0.7.6`, `@firebase/database@1.1.8`, `@firebase/database-compat@2.1.10`, `@firebase/firestore@4.21.0`, `@firebase/firestore-compat@0.4.19`, `@firebase/functions@0.15.0`, `@firebase/functions-compat@0.5.1`, `@firebase/storage@0.14.7`, `@firebase/storage-compat@0.4.7`, `@firebase/util@1.15.4`, `firebase/node_modules/@firebase/auth@1.13.13`.
- **25 `@opentelemetry/*` packages** declare `>=22.15.0`.
- **CI Node declarations:**
  - `.github/workflows/ci.yml:100`: `node-version: "22"`
  - `.github/workflows/android-qa-release.yml:56,104`: `node-version: '22'`
- **No `.npmrc`, `.nvmrc`, `.node-version`, or `.python-version` files exist.**
- **Reproducibility:** `npm ci --dry-run` completed cleanly (`exit 0`, zero lockfile conflict errors; simulated cross-platform optional `@esbuild/*` binaries).
- **Test-script gap identified:** `package.json` `"test"` runs only `tests-node/server-security.test.ts` (so `ci.yml`'s `npm run test --if-present` skips `server-marketplace.test.ts`, `server-variant-validation.test.ts`, `variant-system.test.ts`, `marketplace-api.test.mjs`, `portal-api-adapters.test.mjs`, and all 13 `src/lib/*.test.ts` files).
- **Profile schema:** `PROJECT_PROFILE_SCHEMA=PASS (9 checks validated)`.

## 7. Test Counts / Exit Codes
- `npm ci --dry-run`: `exit 0`.
- `run_project_checks.py` schema validation: `PASS (9 checks)`.

## 8. Blocked Checks & Reasons
- Node 24.12+ runtime verification: **BLOCKED** (only Node `v22.24.0` installed).
- Full destructive `npm ci` wipe-and-reinstall: intentionally avoided to preserve the active preview container runtime (`npm ci --dry-run` used instead).

## 9. Security Impact
No security checks weakened. Keeping `package-lock.json` canonical preserves integrity verification (`node_lockfile_entries_without_resolved_integrity=0`). Prior `npm audit` note of 4 moderate dev-only transitive findings (`vite-plugin-pwa` → `workbox-build`) remains tracked in `KNOWN_ISSUES.md`.

## 10. Feature-Preservation Confirmation
Preserved `package.json`, `package-lock.json`, `ci.yml`, `android-qa-release.yml`, and `.github/project-profile.json` without breaking preview or CI behavior.

## 11. Remaining Owner Actions
1. **Decide Node baseline intentionally:** Either upgrade `ci.yml` + `android-qa-release.yml` to Node `24` (with `@types/node` `^24` and a real remote CI run), OR pin `firebase` to a Node 22-compatible version and regenerate `package-lock.json`.
2. Consider expanding `package.json` `"test"` script (or adding a CI step) to execute all `tests-node/*` and `src/lib/*.test.ts` suites automatically.
3. Add `bun.lock` to `.gitignore` if this workspace continues to be opened in AI Studio, or exclude it cleanly on Git import.
