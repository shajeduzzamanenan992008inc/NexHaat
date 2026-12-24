# PHASE 83 — Clean Install & CI Reproducibility

**Date:** 2026-12-24  
**Status:** LOCALLY VERIFIED on Node `v22.24.0` (Node 24 clean install BLOCKED)

## Lockfile Integrity

- Canonical lockfile: `package-lock.json` (`lockfileVersion: 3`, `383607B`, SHA-256 `41a4e57c...`).
- Validator stats: `node_manifest_dependencies_declared=27`, `node_lockfile_packages=735`, `node_lockfile_entries_without_resolved_integrity=0`.
- `package-lock.json` was **NOT** overwritten or regenerated.

## Isolated Clean-Install Simulation

Executed in a temporary directory (`/tmp/nexhaat_ci_*`, removed immediately after):

- Command: `npm ci --no-audit --no-fund --dry-run`
- Exit code: `0`
- Planned package installs: `735`
- `EBADENGINE` warnings: **`19`** (root `nexhaat-marketplace@1.0.0` + `18` `@firebase/*` entries requiring Node `>=24.12.0` vs container `v22.24.0`)
- Deprecation warnings: **`0`**

## Project Test & Build Suites

| Command | Result | Classification |
|---|---|---|
| `npm ls --all` | exit `0` (`1634` lines, `0` stderr) | LOCALLY VERIFIED |
| `npm run test:server` | `12/12` pass, `0` fail, `0` skip (1 file) | LOCALLY VERIFIED |
| `npm run test:adapters` | `51/51` pass, `0` fail, `0` skip (5 files) | LOCALLY VERIFIED |
| `npm run test:unit` | `69/69` pass, `0` fail, `0` skip (14 files) | LOCALLY VERIFIED |
| `tsc --noEmit` (`lint_applet`) | exit `0` | LOCALLY VERIFIED |
| `tsc && vite build` (`compile_applet`) | exit `0` | LOCALLY VERIFIED |

## Total Node Test Coverage

- `20` test files (`6` under `tests-node/`, `14` under `src/`)
- **`132` tests passed, `0` failed, `0` skipped**
- Full `npm ci` execution under Node 24: **BLOCKED** (no Node 24 in container).
