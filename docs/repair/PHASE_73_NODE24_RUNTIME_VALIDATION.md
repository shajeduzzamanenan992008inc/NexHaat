# PHASE 73 — Node 24 Runtime Validation

**Project:** `nexhaat-marketplace` (`1.0.0`)  
**Phase 73 Status:** **`BLOCKED` (Node 24.12+ unavailable in container)** / **`LOCALLY VERIFIED` (manifest & workflow alignment)**

---

## 1. Installed Runtime Discovery

| Binary / Tool | Path / Version | Meets `>=24.12.0`? |
|---|---|---|
| Primary `node` | `/usr/local/bin/node` → `v22.24.0` | **NO** |
| Secondary `node` | `/usr/local/nodejs/bin/node` → `v22.23.5` | **NO** |
| `npm` | `/usr/local/bin/npm` → `10.9.9` | N/A |
| `bun` | `/usr/local/bin/bun` → `1.4.5` | N/A (container installer only) |
| Node version managers (`nvm`, `fnm`, `volta`, `asdf`, `mise`) | **ALL MISSING** | — |
| `NODE_VERSION` env var | Present (value not printed) | Container pinned to Node 22 runtime |

---

## 2. Package Engine Requirements (Verified Directly From Lockfile)

- `package.json` `engines`: `{"node":">=24.12.0"}`
- `package-lock.json` root `packages[""].engines`: `{"node":">=24.12.0"}`
- **Correction to prior historical reports:** Prior reports cited `17` `@firebase/*` packages; direct lockfile inspection confirms **`18` lockfile entries** declaring `engines.node >=24.12.0` (`17` `@firebase/*` entries including nested `auth-compat/node_modules/@firebase/auth`, plus `firebase/node_modules/@firebase/auth`):
  - `@firebase/ai`, `@firebase/app`, `@firebase/app-check`, `@firebase/app-check-compat`, `@firebase/app-compat`, `@firebase/auth-compat`, `@firebase/auth-compat/node_modules/@firebase/auth`, `@firebase/component`, `@firebase/database`, `@firebase/database-compat`, `@firebase/firestore`, `@firebase/firestore-compat`, `@firebase/functions`, `@firebase/functions-compat`, `@firebase/storage`, `@firebase/storage-compat`, `@firebase/util`, `firebase/node_modules/@firebase/auth`.

---

## 3. Workflow Node Version Audit

| Workflow | `NODE_VERSION` | `setup-node` Action | Status |
|---|---|---|---|
| `.github/workflows/ci.yml` | `"24"` | SHA-pinned `8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce` (`v7.2.0`) | `LOCALLY VERIFIED` |
| `.github/workflows/android-ci.yml` | `"24"` | SHA-pinned `8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce` (3 jobs) | `LOCALLY VERIFIED` |
| `.github/workflows/android-emulator-e2e.yml` | `"24"` | SHA-pinned `8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce` | `LOCALLY VERIFIED` |
| `.github/workflows/android-release.yml` | `"24"` | SHA-pinned `8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce` | `LOCALLY VERIFIED` |

---

## 4. Runtime Recovery Decision & Blocker

- **Firebase packages were NOT downgraded** and no broad dependency upgrades were performed.
- No Node `24.12.0+` binary or version manager exists in this hosted container.
- **Supported remediation outside this container:** Execute CI and local development on Node `24.12.0+` (via `actions/setup-node` `"24"` in GitHub Actions, or `nvm install 24 && nvm use 24` / official Node 24 LTS installer locally).
- **Compatibility note:** Native Node 24 execution test remains **`BLOCKED`** until run in a Node 24 environment.
