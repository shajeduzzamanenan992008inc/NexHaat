# PHASE 69 — Full Regression Report

**Repository:** `shajeduzzamanenan992008inc/NexHaat`  
**Branch Target:** `main`  
**Container Runtime:** `node v22.24.0`, `npm 10.9.9`, `bun 1.4.5`, `python3 3.11.2`, `firebase 15.39.0`  
**Overall Phase 69 Status:** `PARTIAL PASS (ALL AVAILABLE LOCAL CHECKS PASSED; EXTERNAL/MISSING TOOLCHAINS BLOCKED)`

---

## 1. Executed Checks & Exact Results

| Check / Command | Exit Code | Exact Result | Classification |
|---|---:|---|---|
| `npm test` | `0` | `test:server`: `12/12` pass; `test:adapters`: `51/51` pass; `test:unit`: `69/69` pass (1 suite, 14 files incl. `src/services/apkDownloadService.test.ts`). **Total: 132 passed, 0 failed, 0 cancelled, 0 skipped across 20/20 files.** | `LOCALLY VERIFIED` |
| `npx tsc --noEmit` | `0` | Clean TypeScript type check (0 errors) | `LOCALLY VERIFIED` |
| `npm run build` | `0` | Built in `13.89s`; PWA v2.0.0 `generateSW`, 59 precache entries (`2781.42 KiB`), `dist/sw.js` & `dist/workbox-afac4cd2.js`. Non-fatal Vite chunk-size warning (>500 kB). | `LOCALLY VERIFIED` |
| `npm ls --all --depth=0` | `0` | All `27` direct dependencies clean | `LOCALLY VERIFIED` |
| `npm ls --all` | `0` | Resolved cleanly (only platform-specific `UNMET OPTIONAL DEPENDENCY` entries) | `LOCALLY VERIFIED` |
| `package-lock.json` integrity audit | `0` | `lockfileVersion: 3`, `735` packages, `0` missing `resolved`/`integrity`, root `engines: { "node": ">=24.12.0" }` | `LOCALLY VERIFIED` |
| `python3 -m compileall -q app migrations tests run.py` | `0` | All Python modules compile cleanly under Python `3.11.2` | `LOCALLY VERIFIED` |
| `python3 tests/test_apk_validator.py` | `0` | `9 passed, 0 failed` *(Note: script is standalone, not `unittest`-discoverable)* | `LOCALLY VERIFIED` |
| `python3 scripts/validate_repository_structure.py --fail-on-review` | `1` | All structural checks pass (`required_docs=6/6`, `registry_paths_checked=196`, `direct_marketplace_paths_outside_adapters=0`, `missing_relative_import_targets=0`, `source_deletions_for_review=0`); **sole failure:** container-generated `bun.lock` | `LOCALLY VERIFIED (EXPECTED ENV FAILURE)` |
| Conflict-marker regex scan | `0` | `0` matches across `app/ src/ tests/ tests-node/ migrations/ .github/ docs/repair/` | `LOCALLY VERIFIED` |
| Secret regex scan | `0` | `0` matches across `app/ src/ server*.ts tests/ tests-node/ .github/` | `LOCALLY VERIFIED` |
| Workflow SHA-pin & `permissions:` scan | `0` | `TOTAL_WORKFLOWS=9`, `ISSUES=0` (`unpinned=0`, top-level `permissions:` present on all 9) | `LOCALLY VERIFIED` |

---

## 2. Checks `BLOCKED` or `NOT RUN` (Never Converted to PASS)

| Check / Command | Status | Exact Reason |
|---|---|---|
| `npm ci` (mutating) | `NOT RUN` | Avoided mutating container `node_modules` (`npm ci --dry-run` succeeded in prior remediation turn) |
| `python -m pytest -q` | `BLOCKED` | `pytest` / `pip` not installed in container (`python3` lacks `pip`) |
| `python -m ruff check .` | `BLOCKED` | `ruff` not installed in container |
| `flask --app run.py db heads` | `BLOCKED` | `flask` / `alembic` / `sqlalchemy` not installed in container |
| `pip check` | `BLOCKED` | `pip` not installed in container |
| `ruby .github/scripts/validate_github_config.rb` | `BLOCKED` | `ruby` not installed in container |
| PostgreSQL `pg_dump` / `psql` TLS drill | `BLOCKED` | `psql`/`pg_dump` and target database unavailable |
| Firebase Emulator Firestore rules test | `BLOCKED` | Java runtime missing (required by Firestore Emulator) |
| Android Gradle unit tests / lint / APK build / signing | `BLOCKED` | `java`, `gradle`, and Android SDK missing in container |
| Remote GitHub Actions log verification (`51526987149`, `51526987106`, `51526987247`, `51526987191`) | `UNVERIFIABLE` | `.git` absent; `gh` missing; GitHub API HTTP 404 unauthenticated |
| CodeQL enablement & results | `UNVERIFIABLE` | No authenticated GitHub API access |
| Live external provider sandboxes (SSLCOMMERZ, Brevo, SMS, Telegram, Gemini, S3, ClamAV) | `NOT RUN` | External providers disabled / no approved test environment |

---

## 3. Environment Discrepancies Noted

- **Node version:** Container executes `v22.24.0`; `package.json` and all 4 Node-running workflows require Node `>=24.12.0` (`NODE_VERSION: "24"`) due to 17 `@firebase/*` packages. `@types/node` is `^22.13.4` (`22.20.8` installed).
- **`bun.lock`:** Regenerated automatically by the AI Studio container installer (`bun 1.4.5`); ignored by `.gitignore:61` and must not be committed to `main`.
- **Vite build notice:** Non-fatal chunk-size warning (>500 kB) during `npm run build`.
