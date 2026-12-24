# Phase 64 — Node.js & Dependency Compatibility

**Date:** 2026-12-24
**Status:** `LOCALLY VERIFIED` (runtime mismatch documented; `npm ci` destructive install NOT RUN to preserve container state)

## 1. Runtime & Engine Requirements

- **Container Node.js:** `v22.24.0`
- **Container npm:** `10.9.9`
- **Declared `package.json` `engines`:** `{"node": ">=24.12.0"}`
- **Root `package-lock.json` `engines`:** `{"node": ">=24.12.0"}`
- **Transitive `@firebase/*` requirement:** **17** installed packages declare `engines.node >=24.12.0`.
- **Direct `@types/node`:** `^22.13.4` (installed `22.20.8`).
- **Workflow `NODE_VERSION` declarations:**
  - `ci.yml`: `"24"`
  - `android-ci.yml`: `"24"`
  - `android-emulator-e2e.yml`: `"24"`
  - `android-release.yml`: `"24"`

## 2. Lockfile & Tree Consistency

- `package-lock.json`: `lockfileVersion: 3`, **`735`** packages, **`0`** missing `resolved` or `integrity` fields.
- `npm ls --all --depth=0`: **`EXIT=0`** (all 27 direct dependencies satisfied).
- `npm ls --all`: **`EXIT=0`** (only platform-specific `UNMET OPTIONAL DEPENDENCY` entries such as win32 rollup binaries, fsevents, optional CSS preprocessors, ws native addons).
- `npm ci`: **NOT RUN** (avoid mutating container `node_modules`; `npm ci --dry-run` passed in prior remediation).

## 3. Test Script Discovery Verification

`package.json` `"test"` runs all **20/20** Node test files with zero duplicates and zero silent skips:
- `test:server` (1 file): `12 passed, 0 failed`
- `test:adapters` (5 files): `51 passed, 0 failed`
- `test:unit` (14 files, incl. `src/services/apkDownloadService.test.ts`): `69 passed, 0 failed, 1 suite`
- **Total `npm test`:** **`132 passed, 0 failed`** (`EXIT_NPM_TEST=0`).
- No broad dependency upgrades or downgrades were performed.
