# PHASE 112 — Node.js 24.12+ Execution Verification

**Date:** 2026-12-24  
**Status:** `BLOCKED` (local runtime is Node `v22.24.0`; required `>=24.12.0`)

## 1. Runtime & Lockfile Inspection

| Metric | Observed | Required |
|---|---|---|
| `node --version` | `v22.24.0` | `>=24.12.0` |
| `npm --version` | `10.9.9` | Compatible with Node 24 |
| Runtime managers (`nvm`, `fnm`, `volta`, `asdf`, `mise`, `n`) | Absent | — |
| `package.json` `engines.node` | `>=24.12.0` | `>=24.12.0` |
| `package-lock.json` entries mentioning Node 24 in `engines.node` | `19` (`1` root package + `18` non-root `@firebase/*` entries) | — |
| `.github/workflows/ci.yml` `NODE_VERSION` | `"24"` | `"24"` |

## 2. Executed Commands (Local Node `v22.24.0` — NOT Node 24 Parity)

| Command | Exit | Result | Duration | Environment |
|---|---:|---|---|---|
| `npm run test:server` | `0` | `12` pass / `0` fail / `0` skip | `771.59 ms` | Local (`v22.24.0`) |
| `npm run test:adapters` | `0` | `51` pass / `0` fail / `0` skip | `6182.20 ms` | Local (`v22.24.0`) |
| `npm run test:unit` | `0` | `69` pass / `0` fail / `0` skip | `1728.51 ms` | Local (`v22.24.0`) |
| `npm ls --all --depth=0` | `0` | `27` declared direct deps resolved | — | Local (`v22.24.0`) |
| `compile_applet` (`npm run build`) | `0` | Build succeeded | — | Local (`v22.24.0`) |
| `lint_applet` (`tsc --noEmit`) | `0` | `0` TypeScript errors | — | Local (`v22.24.0`) |

**Aggregate Node test results:** `132/132` passed locally across `20` test files (`14` in `src/`, `6` in `tests-node/`).

## 3. Blockers & Remediation Boundary

- No Node `24.12+` binary exists in this container, so Node 24 runtime parity remains **BLOCKED** locally.
- Dependencies were **NOT** downgraded and `package.json` / `package-lock.json` were **NOT** modified.
- CI (`.github/workflows/ci.yml`) already specifies `NODE_VERSION: "24"`; execute `npm ci && npm test && npm run build && npm run lint` on Node `24.12+` in CI to close this blocker.
