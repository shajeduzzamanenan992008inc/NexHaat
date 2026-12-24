# PHASE 74 — Clean Install & Lockfile Reproducibility

**Repository:** `shajeduzzamanenan992008inc/NexHaat`  
**Phase 74 Status:** **`LOCALLY VERIFIED` (disposable `npm ci` exit `0` under Node 22 with expected `EBADENGINE` warnings)** / **Node 24 `npm ci` `BLOCKED`**

---

## 1. Lockfile Metadata & Drift Audit

| Check | Result | Status |
|---|---|---|
| `lockfileVersion` | `3` | `LOCALLY VERIFIED` |
| Root `engines` match (`package.json` vs `package-lock.json`) | Both `{"node":">=24.12.0"}` | `LOCALLY VERIFIED` |
| Total lockfile packages | `735` | `LOCALLY VERIFIED` |
| Non-link entries missing `resolved` | `0` | `LOCALLY VERIFIED` |
| Non-link entries missing `integrity` | `0` | `LOCALLY VERIFIED` |
| Direct dependency drift (`dependencies` + `devDependencies`) | **`0`** (`total_drift: 0`) | `LOCALLY VERIFIED` |
| `bun.lock` status | Container-generated (`bun 1.4.5`), ignored in `.gitignore:61`; causes sole failure in `validate_repository_structure.py` | `EXPECTED ENV CONFLICT` |

---

## 2. Command Results (Exact Exit Codes)

| Command | Context | Exit Code | Notes |
|---|---|---:|---|
| `node --version` | Container | `0` | `v22.24.0` (below `>=24.12.0` engine requirement) |
| `npm --version` | Container | `0` | `10.9.9` |
| `npm --prefix /tmp/nh_ci_test ci --ignore-scripts --no-audit --no-fund` | Disposable `/tmp/nh_ci_test` (only `package.json` + `package-lock.json`) | **`0`** | `added 660 packages in 26s`; emitted `18` `EBADENGINE` warnings (`>=24.12.0` vs `v22.24.0`) + deprecation notices (`node-domexception@1.0.0`, `glob@11.1.0`). Temp directory removed cleanly afterward. |
| `npm ci --dry-run --ignore-scripts --no-audit --no-fund` | Workspace root | **`0`** | `added 99 packages, removed 8 packages, and changed 5 packages in 2s` (reflects difference between bun-installed `node_modules` and canonical npm lockfile) |
| `npm ls --all` | Workspace root | **`0`** | Only platform-specific/peer `UNMET OPTIONAL DEPENDENCY` entries; zero `ERR!`/`invalid`/`missing` |
| `npm test` | Workspace root | **`0`** | `test:server`: `12/12`, `test:adapters`: `51/51`, `test:unit`: `69/69` (**132 passed, 0 failed, 0 cancelled, 0 skipped**) |

---

## 3. Test Suite Completeness Check (`npm test`)

Comparing `find tests-node src -name '*.test.*'` against `package.json` scripts:
- **Repository test files found:** `20`
- **`test:server`:** `1` file (`tests-node/server-security.test.ts`)
- **`test:adapters`:** `5` files (`marketplace-api.test.mjs`, `portal-api-adapters.test.mjs`, `server-marketplace.test.ts`, `server-variant-validation.test.ts`, `variant-system.test.ts`)
- **`test:unit`:** `14` files (13 `src/lib/*.test.ts` + `src/services/apkDownloadService.test.ts`)
- **Total wired:** **`20/20`** — **0 duplicates, 0 omissions**.

**Lockfile was NOT regenerated or replaced during Phase 74.**
