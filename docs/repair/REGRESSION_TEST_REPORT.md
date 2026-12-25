# NexHaat — Regression Test Report

- **Last Updated:** `2026-12-23`
- **Phase:** `Phase 19–30` verification pass

## 1. Executed Checks (2026-12-23)

| Check | Command | Classification | Result / Evidence |
|---|---|---|---|
| Repository structure & lockfile contract | `python3 scripts/validate_repository_structure.py --fail-on-review` | **FAIL (env)** | Only failure: AI Studio auto-regenerated `bun.lock` (`required_docs=6/6`, `registry_paths_checked=196`, `node_lockfile_packages=735`, `node_lockfile_entries_without_resolved_integrity=0`, `source_deletions_for_review=0`) |
| Active workflow policy audit (Python mirror of `validate_github_config.rb`) | Inline Python check on `.github/workflows/*.yml`, `project-profile.json`, and 37 frontmatter files | **PASS** | `8/8` active workflows OK (top-level `permissions:`, no `@main`/`@master`/`@HEAD`, no `write-all`, no `pull_request_target`, all 40-char SHAs); `project-profile.json` schema OK; `37/37` frontmatter files present |
| `android-qa-release.yml` heredoc bash check | Extracted lines `182–195` (YAML 10-space strip) → `bash -n` | **PASS** | Exit code `0` (`CI-002` confirmed not a syntax defect) |
| APK validator regression suite | `python3 tests/test_apk_validator.py` | **PASS** | `9 passed, 0 failed` |
| Python bytecode compilation | `python3 -m compileall -q app migrations tests run.py wsgi.py scripts` | **PASS** | Exit code `0` |
| Alembic migration graph (static AST) | Python AST check on `/migrations/versions/*.py` | **PASS** | `35` migrations, `35` unique revisions, `1` head (`20261104_01`) |
| Merge-conflict marker scan | `grep -rnIE '^(<{7}|={7}|>{7})' ...` | **PASS** | `0` conflict markers found |
| Hardcoded secret / private key scan | `grep -rnIE ... app src server*.ts android/app/src` | **PASS** | `0` matches |
| Full Node test suite (incl. `server-security`, `marketplace-api`, `server-marketplace`, `variant-validation`, `variant-system`, `authValidation`, `priceAlerts`) | `node --import tsx --test tests-node/*.test.ts tests-node/*.test.mjs src/lib/authValidation.test.ts src/lib/priceAlerts.test.ts` | **PASS** | `67 passed, 0 failed` (`5345ms`) |
| npm dependency vulnerability audit | `npm audit --audit-level=moderate` | **FAIL (non-critical, dev-only)** | `4 moderate` transitive vulnerabilities (`glob`, `minimatch` via `vite-plugin-pwa`); `0` high/critical (`SEC-001`) |
| Lockfile generation (`package-lock.json`) | Isolated temp dir `npm install --package-lock-only --no-audit --no-fund --ignore-scripts` | **PASS (with engine warnings)** | `735` packages resolved with integrity hashes; `EBADENGINE` warnings for `@firebase/*` (`>=24.12.0` vs Node `22.24.0`, tracked as `CI-007`) |
| TypeScript & Vite build | `compile_applet` / `lint_applet` (`tsc --noEmit`) | **PASS** | Both succeeded cleanly with zero errors |

## 2. Checks `NOT RUN` / `BLOCKED`

| Check | Status | Reason |
|---|---|---|
| `python -m pytest -q` (`38` Python test files) | **BLOCKED / NOT RUN** | `pytest` not installed; `python` alias missing |
| `python -m ruff check .` | **BLOCKED / NOT RUN** | `ruff` not installed (`DB-001` expected to flag `F811`) |
| `flask --app run.py db heads` & disposable DB upgrade/downgrade | **BLOCKED / NOT RUN** | Flask/Alembic dependencies not installed |
| `ruby .github/scripts/validate_github_config.rb` | **BLOCKED / NOT RUN** | `ruby` not installed (also PyYAML absent for full YAML AST parse) |
| `npm ci` clean reinstall | **NOT RUN** | Avoided wiping healthy preview `node_modules/`; static lockfile validation passed |
| `android/: ./gradlew :app:testDebugUnitTest` & APK build | **BLOCKED / NOT RUN** | No JDK 17 / Android SDK / release keystore in container |
| `git status` / `git diff --check` | **BLOCKED / NOT RUN** | `.git` directory missing from container |
| CodeQL & GitHub Actions live execution | **NOT RUN** | GitHub-hosted only |
| Live external providers (SSLCOMMERZ, Brevo, SMS, S3, ClamAV, Telegram, Gemini) | **BLOCKED / NOT RUN** | No credentials or services in container |


---

## Phase 31–40 Regression Results (2026-12-23)
- `compile_applet`: **PASS**
- `lint_applet` (`tsc --noEmit`): **PASS**
- Node suite (`tests-node/*.test.ts tests-node/*.test.mjs src/lib/authValidation.test.ts src/lib/priceAlerts.test.ts`): **67 passed, 0 failed**
- `python3 tests/test_apk_validator.py`: **9 passed, 0 failed**
- `python3 -m compileall -q app migrations tests run.py wsgi.py scripts`: **PASS**
- `run_project_checks.py` profile schema validation: **PASS (9 checks)**
- Alembic AST check: **35 migrations, 35 unique revisions, single head `20261104_01`**
- `validate_repository_structure.py --fail-on-review`: **FAIL (platform `bun.lock` only)**
- `pytest`, `ruff`, `flask db heads`, `ruby`, Android Gradle, Firestore emulator, live GitHub logs, sandbox providers: **NOT RUN / BLOCKED**


---

## Phases 41–50 Regression Run (2026-12-23)

| Check | Exit Code | Result |
|---|---|---|
| `npm ci --dry-run` | `0` | PASS |
| `compile_applet` (`tsc && vite build`) | `0` | PASS |
| `lint_applet` (`tsc --noEmit`) | `0` | PASS |
| `node --import tsx --test tests-node/*.test.ts tests-node/*.test.mjs src/lib/*.test.ts` | `0` | **128 passed, 0 failed** (`13,852 ms`) |
| `python3 -m compileall -q app migrations tests run.py wsgi.py scripts` | `0` | PASS |
| `python3 tests/test_apk_validator.py` | `0` | **9 passed, 0 failed** |
| JSON validation (`8` files) | `0` | `8/8` PASS |
| `run_project_checks.py` schema check | `0` | PASS (`9` checks) |
| Python equivalent of `validate_github_config.rb` | `0` | `8/8` workflows (`0` issues), `37/37` frontmatter (`0` bad) |
| Alembic AST graph check | `0` | `35` revisions, single head `20261104_01`, `0` cycles |
| `tests/test_backup_security.py` URI round-trip (`urllib.parse`) | `0` | PASS |
| Conflict-marker scan & secret scan | `0` | `0` conflict markers; `0` leaked private secrets |
| `python3 scripts/validate_repository_structure.py --fail-on-review` | `1` | Sole failure: `/bun.lock` (`0` deletions, `0` integrity gaps) |

**Blocked (NOT RUN):** `pytest`, `ruff`, `flask db heads`, PostgreSQL `upgrade`/`pg_dump`/`psql`, `ruby validate_github_config.rb`, GitHub Actions remote logs, CodeQL, Firestore Emulator/deploy, Android Gradle/signing/emulator, live external providers.

## Phases 51–60 Reproducible Validation Summary (2026-12-23)

| Suite / Check | Exit | Result |
|---|---:|---|
| `npm run test:server` | `0` | **12 passed, 0 failed** (1 file) |
| `npm run test:adapters` | `0` | **51 passed, 0 failed** (5 files) |
| `npm run test:unit` (now incl. `apkDownloadService.test.ts`) | `0` | **69 passed, 0 failed** (14 files, 1 suite) |
| `npm test` (complete Node suite) | `0` | **132 passed, 0 failed** (20/20 files) |
| `tsc --noEmit` (`lint_applet`) | `0` | **PASS** |
| `tsc && vite build` (`compile_applet`) | `0` | **PASS** |
| `python3 -m compileall -q app migrations tests run.py` | `0` | **PASS** |
| `py_compile` (`tests/test_backup_security.py`) | `0` | **PASS** |
| `python3 tests/test_apk_validator.py` | `0` | **9 passed, 0 failed** |
| Migration AST graph | `0` | **35** files / **35** unique / **1** head (`20261104_01`) |
| Workflow SHA-pin & permissions scan | `0` | **8/8** present workflows clean (`ci.yml`, `main_nexhut.yml` absent) |
| Conflict-marker & secret regex scans | `0` | **0** conflict markers; **0** leaked private secrets |
| `python3 scripts/validate_repository_structure.py --fail-on-review` | `1` | Missing `package-lock.json`; platform-regenerated `bun.lock` present |

**Blocked / NOT RUN:** `npm ci`, `npm ls --all`, `pip check`, `pytest`, `ruff`, `flask db heads`, `ruby validate_github_config.rb`, PostgreSQL TLS backup/restore drill, Firestore Emulator/deploy, Android Gradle/signing, GitHub Actions remote logs, CodeQL, live external providers.


---

## Phase 61–70 Regression Verification Addendum

- `npm test`: `EXIT=0` — `test:server`: `12/12`, `test:adapters`: `51/51`, `test:unit`: `69/69` (1 suite, 14 files incl. `apkDownloadService.test.ts`). **Total: 132 passed, 0 failed, 0 cancelled, 0 skipped across 20/20 files.** (`LOCALLY VERIFIED`)
- `npx tsc --noEmit`: `EXIT=0` (`LOCALLY VERIFIED`)
- `npm run build`: `EXIT=0` (`built in 13.89s`, PWA v2.0.0 `generateSW`, `59` precache entries / `2781.42 KiB`, non-fatal chunk-size warning >500 kB) (`LOCALLY VERIFIED`)
- `npm ls --all --depth=0`: `EXIT=0` (`27` direct deps); `npm ls --all`: `EXIT=0` (optional platform deps only) (`LOCALLY VERIFIED`)
- `package-lock.json`: `lockfileVersion=3`, `735` packages, `0` missing `resolved`/`integrity`, root `engines={'node': '>=24.12.0'}` (`LOCALLY VERIFIED`)
- `python3 -m compileall -q app migrations tests run.py`: `EXIT=0` (`LOCALLY VERIFIED`)
- `python3 tests/test_apk_validator.py`: `9 passed, 0 failed` (`EXIT=0`) (`LOCALLY VERIFIED`)
- `python3 scripts/validate_repository_structure.py --fail-on-review`: `EXIT=1` — sole failure is container-generated `bun.lock` (`LOCALLY VERIFIED — EXPECTED ENV FAILURE`)
- Conflict-marker & secret regex scans: `0` matches (`LOCALLY VERIFIED`)
- Workflows scan: `9/9` local workflows, `0` unpinned actions, all have top-level `permissions:` (`LOCALLY VERIFIED`)
- `BLOCKED` / `NOT RUN` / `UNVERIFIABLE`: `npm ci` (mutating skipped; `--dry-run` passed prior turn), `pytest`, `ruff`, `flask db heads`, `pip check`, `ruby validate_github_config.rb`, PostgreSQL `pg_dump`/`psql` TLS drill, Firestore Emulator/deploy, Android Gradle/signing/build, remote GitHub Actions runs (`51526987149`, `51526987106`, `51526987247`, `51526987191`), CodeQL enablement, live external provider sandboxes.


---

## Phase 71–80 Regression Verification Addendum

- `npm --prefix /tmp/nh_ci_test ci --ignore-scripts --no-audit --no-fund`: `EXIT=0` (`added 660 packages in 26s`, `18` `EBADENGINE` warnings under Node `v22.24.0`, `2` deprecation warnings) (`LOCALLY VERIFIED`)
- `npm ci --dry-run --ignore-scripts --no-audit --no-fund`: `EXIT=0` (`added 99, removed 8, changed 5 in 2s`) (`LOCALLY VERIFIED`)
- `npm ls --all`: `EXIT=0` (optional/peer platform deps only; `0` errors) (`LOCALLY VERIFIED`)
- `npm test`: `EXIT=0` — `132/132` passed across `20/20` files (`test:server` `12/12`, `test:adapters` `51/51`, `test:unit` `69/69`, `0` duplicates/omissions) (`LOCALLY VERIFIED`)
- `npx tsc --noEmit`: `EXIT=0` (`LOCALLY VERIFIED`)
- `npm run build`: `EXIT=0` (`12.73s`, PWA v2.0.0 `generateSW`, `59` precache entries / `2781.42 KiB`, chunks >500 kB warning) (`LOCALLY VERIFIED`)
- `python3 -m compileall -q app migrations tests run.py`: `EXIT=0` (`LOCALLY VERIFIED`)
- `python3 tests/test_apk_validator.py`: `EXIT=0` (`9 passed, 0 failed`) (`LOCALLY VERIFIED`)
- `python3 scripts/validate_repository_structure.py --fail-on-review`: `EXIT=1` (sole failure: container-generated `bun.lock`) (`EXPECTED ENV FAILURE`)
- `BLOCKED` / `NOT RUN` / `UNVERIFIABLE`: Node 24 native `npm ci`/`npm test`, `pytest`, `ruff`, `flask db heads`, `pip check`, `ruby`, PG TLS drill, Firestore Emulator/deploy, Android Gradle/signing/build, remote CI logs (`51526987149`, `51526987106`, `51526987247`, `51526987191`), CodeQL enablement, live external provider sandboxes.


---

## Phase 81–90 Regression Test Report Addendum (2026-12-24)

| Suite / Command | Result | Status |
|---|---|---|
| `npm run test:server` | `12/12` pass, `0` fail, `0` skip | LOCALLY VERIFIED |
| `npm run test:adapters` | `51/51` pass, `0` fail, `0` skip | LOCALLY VERIFIED |
| `npm run test:unit` | `69/69` pass, `0` fail, `0` skip | LOCALLY VERIFIED |
| `npm ls --all` | exit `0` (`1634` lines, `0` stderr) | LOCALLY VERIFIED |
| `npm ci --no-audit --no-fund --dry-run` (isolated) | exit `0` (`735` pkgs, `19` `EBADENGINE`, `0` deprecations) | LOCALLY VERIFIED (Node 22) |
| `tsc --noEmit` | exit `0` | LOCALLY VERIFIED |
| `tsc && vite build` | exit `0` | LOCALLY VERIFIED |
| `python3 -m compileall -q app migrations tests run.py` | exit `0` | LOCALLY VERIFIED |
| `python3 tests/test_apk_validator.py` | `9/9` pass, `0` fail | LOCALLY VERIFIED |
| `python3 -m unittest -v tests/test_validate_repository_structure.py` | `5/5` pass, `0` fail | LOCALLY VERIFIED |
| `python3 scripts/validate_repository_structure.py --fail-on-review` | exit `0` (`repository_structure=PASS`) | LOCALLY VERIFIED |
| `pytest -q`, `ruff check .`, `flask db heads`, `pip check` | Unavailable in container | BLOCKED |


---

## Phase 91–100 Regression Test Report Addendum (2026-12-24)

| Command | Exit | Result | Environment |
|---|---:|---|---|
| `npm run test:server` | `0` | `12/12` pass, `0` fail, `0` skip | Node `v22.24.0` |
| `npm run test:adapters` | `0` | `51/51` pass, `0` fail, `0` skip | Node `v22.24.0` |
| `npm run test:unit` | `0` | `69/69` pass, `0` fail, `0` skip | Node `v22.24.0` |
| `npm ls --all` | `0` | `1634` lines, `0` stderr | Node `v22.24.0` |
| `tsc --noEmit` (`lint_applet`) | `0` | Pass | Node `v22.24.0` |
| `tsc && vite build` (`compile_applet`) | `0` | Pass | Node `v22.24.0` |
| `python3 -m compileall -q app migrations tests run.py` | `0` | Pass | Python `3.11.2` |
| `python3 tests/test_apk_validator.py` | `0` | `9 passed, 0 failed` | Python `3.11.2` |
| `python3 -m unittest -v tests/test_validate_repository_structure.py` | `0` | `5 passed, 0 failed` (`OK`) | Python `3.11.2` |
| `python3 scripts/validate_repository_structure.py --fail-on-review` | `0` | `repository_structure=PASS` | Python `3.11.2` |
| Isolated stdlib AST check (`_pg_backup` cleanup) | `0` | `5/5` scenarios passed (not pytest) | Python `3.11.2` |
| `pytest -q`, `ruff check .`, `flask db heads`, Firestore Emulator | — | `BLOCKED` | Missing tooling |


---

## Phase 101–110 Regression Test Report Addendum (2026-12-24)

| Command | Exit | Result | Environment |
|---|---:|---|---|
| `npm run test:server` | `0` | `12/12` pass, `0` fail, `0` skip | Node `v22.24.0` |
| `npm run test:adapters` | `0` | `51/51` pass, `0` fail, `0` skip | Node `v22.24.0` |
| `npm run test:unit` | `0` | `69/69` pass, `0` fail, `0` skip | Node `v22.24.0` |
| `npm ls --all` | `0` | `1634` lines, `0` stderr | Node `v22.24.0` |
| `tsc --noEmit` (`lint_applet`) | `0` | Pass | Node `v22.24.0` |
| `tsc && vite build` (`compile_applet`) | `0` | Pass | Node `v22.24.0` |
| `python3 -m compileall -q app migrations tests run.py` | `0` | Pass | Python `3.11.2` |
| `python3 tests/test_apk_validator.py` | `0` | `9 passed, 0 failed` | Python `3.11.2` |
| `python3 -m unittest -v tests/test_validate_repository_structure.py` | `0` | `5 passed, 0 failed` (`OK`) | Python `3.11.2` |
| `python3 scripts/validate_repository_structure.py --fail-on-review` | `0` | `repository_structure=PASS` | Python `3.11.2` |
| Android XML validation (`5` XML configs) | `0` | `5/5` OK (`src/main` HTTPS-only) | Python `3.11.2` |
| `pytest -q`, `ruff check .`, `flask db heads`, Firestore Emulator | — | `BLOCKED` | Missing tooling |


---

## Phase 111–120 Addendum (2026-12-24)

| Suite / Check | Command / Method | Runtime | Exit | Pass / Fail / Skip | Duration | Scope |
|---|---|---|---:|---|---|---|
| Server security | `npm run test:server` | Node `v22.24.0` | `0` | `12 / 0 / 0` | `771.59 ms` | Local (not Node 24) |
| API adapters | `npm run test:adapters` | Node `v22.24.0` | `0` | `51 / 0 / 0` | `6182.20 ms` | Local (not Node 24) |
| Frontend unit | `npm run test:unit` | Node `v22.24.0` | `0` | `69 / 0 / 0` | `1728.51 ms` | Local (not Node 24) |
| Dependencies | `npm ls --all --depth=0` | npm `10.9.9` | `0` | `27/27` direct OK | — | Local |
| Build | `compile_applet` (`npm run build`) | Node `v22.24.0` | `0` | `PASS` | — | Local |
| TypeScript lint | `lint_applet` (`tsc --noEmit`) | Node `v22.24.0` | `0` | `0` errors | — | Local |
| Python compile | `python3 -m compileall -q app scripts tests` | Python `3.11.2` | `0` | `PASS` | — | Local |
| Backup syntax | `py_compile` (`backup.py`, `test_backup_security.py`) | Python `3.11.2` | `0` | `PASS` | — | Local |
| Atomic backup AST | Isolated stdlib AST exec (**NOT pytest**) | Python `3.11.2` | `0` | `7 / 0 / 0` | — | Local |
| APK validator | `python3 tests/test_apk_validator.py` | Python `3.11.2` | `0` | `9 / 0 / 0` | — | Local |
| Structure tests | `python3 -m unittest tests/test_validate_repository_structure.py` | Python `3.11.2` | `0` | `5 / 0 / 0` | `0.132s` | Local |
| Structure gate | `python3 scripts/validate_repository_structure.py --fail-on-review` | Python `3.11.2` | `0` | `PASS` | — | Local |
| Android XML | `xml.etree.ElementTree.parse` (`5` files) | Python `3.11.2` | `0` | `5 / 0 / 0` | — | Local |
| Full `pytest` (`40` files) | Not runnable (`pip`/`pytest` missing) | — | — | `BLOCKED` | — | Needs CI |
| Node `24.12+` tests | Not runnable (no Node 24) | — | — | `BLOCKED` | — | Needs CI |
| Gradle / R8 / Emulator | Not runnable (no Java/SDK) | — | — | `BLOCKED` | — | Needs CI/SDK |
| Live/sandbox APIs | No credentials | — | — | `CREDENTIALS_UNAVAILABLE` | — | Needs sandbox |

*Note:* `python3 -m unittest tests/test_apk_validator.py` reports `0` tests because it is a standalone script; invoke `python3 tests/test_apk_validator.py` directly.


---

## Phase 121–170 Addendum (2026-12-24)

| Check | Command | Runtime | Exit | Result | Duration | Scope |
|---|---|---|---:|---|---|---|
| Structure gate | `python3 scripts/validate_repository_structure.py --fail-on-review` | Python `3.11.2` | `0` | `PASS` | — | Local |
| Structure unit tests | `python3 -m unittest tests/test_validate_repository_structure.py` | Python `3.11.2` | `0` | `5/5/0` | `0.115s` | Local |
| npm dry-run install | `npm ci --dry-run --ignore-scripts` | npm `10.9.9` | `0` | `PASS` (dry-run) | `~4s` | Local (not Node 24) |
| Server security tests | `npm run test:server` | Node `v22.24.0` | `0` | `12/0/0` | `1690.48 ms` | Local (not Node 24) |
| Adapter tests | `npm run test:adapters` | Node `v22.24.0` | `0` | `51/0/0` | `9991.72 ms` | Local (not Node 24) |
| Frontend unit tests | `npm run test:unit` | Node `v22.24.0` | `0` | `69/0/0` | `3202.92 ms` | Local (not Node 24) |
| TypeScript lint | `lint_applet` (`tsc --noEmit`) | Node `v22.24.0` | `0` | `0` errors | — | Local |
| Production build | `compile_applet` (`npm run build`) | Node `v22.24.0` | `0` | `PASS` | — | Local |
| npm security audit | `npm audit` | npm `10.9.9` | `0` | `4` moderate | — | Local |
| Python bytecode compile | `python3 -m compileall -q app scripts tests` | Python `3.11.2` | `0` | `PASS` | — | Local |
| Backup AST checks | Isolated stdlib AST exec (**NOT pytest**) | Python `3.11.2` | `0` | `7/0/0` | — | Local |
| APK validator | `python3 tests/test_apk_validator.py` | Python `3.11.2` | `0` | `9/0/0` | — | Local |
| Android XML parse | `xml.etree.ElementTree.parse` (5 XMLs) | Python `3.11.2` | `0` | `5/0/0` | — | Local |
| Node `24.12+` / `pytest` (`40` files) / Gradle / R8 / Emulator / Sandbox | — | Missing | — | `BLOCKED` / `NOT_RUN` | — | Needs CI/creds |


---

## Global Secret Centralization Addendum (2026-12-24)

| Check | Command | Runtime | Exit | Pass / Fail / Skip | Duration | Scope |
|---|---|---|---:|---|---|---|
| Build (`dist/`) | `compile_applet` | Node `v22.24.0` | `0` | `PASS` | — | Local |
| TypeScript lint | `lint_applet` | Node `v22.24.0` | `0` | `0` errors | — | Local |
| Server + env tests | `npm run test:server` | Node `v22.24.0` | `0` | `15 / 0 / 0` | `2228.84 ms` | Local (not Node 24) |
| Adapter tests | `npm run test:adapters` | Node `v22.24.0` | `0` | `51 / 0 / 0` | `10430.43 ms` | Local (not Node 24) |
| Unit tests | `npm run test:unit` | Node `v22.24.0` | `0` | `69 / 0 / 0` | `4861.50 ms` | Local (not Node 24) |
| Secret scanner tests | `python3 -m unittest tests/test_check_secrets.py` | Python `3.11.2` | `0` | `6 / 0 / 0` | `0.010s` | Local |
| Secret scan (`dist/`) | `python3 scripts/check_secrets.py --scan-dist` | Python `3.11.2` | `0` | `0` findings (`3` allowlisted) | — | Local |
| Structure unit tests | `python3 -m unittest tests/test_validate_repository_structure.py` | Python `3.11.2` | `0` | `5 / 0 / 0` | `0.300s` | Local |
| Structure gate | `python3 scripts/validate_repository_structure.py --fail-on-review` | Python `3.11.2` | `0` | `PASS` | — | Local |
| APK validator | `python3 tests/test_apk_validator.py` | Python `3.11.2` | `0` | `9 / 0 / 0` | — | Local |
| Python compile | `python3 -m compileall -q app scripts tests` | Python `3.11.2` | `0` | `PASS` | — | Local |
| Config & claim check | Isolated AST check (**NOT pytest**) | Python `3.11.2` | `0` | `PASS` | — | Local |
| `pytest` / `ruff` / Node 24 / Emulator / Gradle / Sandboxes | — | Missing | — | `BLOCKED` / `NOT_RUN` | — | Needs CI/creds |


---

## WP-01 to WP-50 Fresh Verification Run (2026-12-24)

| Command | Runtime | Exit | Passed / Failed / Skipped | Status |
|---|---|---:|---|---|
| `compile_applet` (`tsc && vite build`) | Node `v22.24.0` | `0` | Build OK | **PASS** |
| `lint_applet` (`tsc --noEmit`) | Node `v22.24.0` | `0` | `0` errors | **PASS** |
| `npm test` (`test:server` + `test:adapters` + `test:unit`) | Node `v22.24.0` | `0` | **135 / 0 / 0** (`15 + 51 + 69`) | **PASS** *(Node 24.12+ BLOCKED)* |
| `npm audit --audit-level=moderate` | npm `10.9.9` | `0` | `4` moderate dev-only | **PASS (with 4 moderate dev-only advisories)** |
| `python3 scripts/check_secrets.py --scan-dist` | Python `3.11.2` | `0` | `0` findings, `3` allowlisted | **PASS** *(history UNVERIFIABLE)* |
| `python3 -m unittest tests/test_check_secrets.py tests/test_validate_repository_structure.py` | Python `3.11.2` | `0` | **11 / 0 / 0** (`0.093s`) | **PASS** |
| `python3 tests/test_apk_validator.py` | Python `3.11.2` | `0` | **9 / 0 / 0** | **PASS** |
| `python3 scripts/validate_repository_structure.py --fail-on-review` | Python `3.11.2` | `0` | `repository_structure=PASS` | **PASS** |
| `python3 -m compileall -q app migrations tests run.py wsgi.py scripts` | Python `3.11.2` | `0` | OK | **PASS** |
| `scripts/set_firebase_admin_claim.py` (unset / invalid / dry-run) | Python `3.11.2` | `2 / 2 / 0` | Fail-closed confirmed | **PASS** |
| Alembic static AST check | Python `3.11.2` | `0` | `35` unique, head `20261104_01` | **PASS (static only — NOT `alembic`)** |
| Workflow policy scan (`9` `.yml` files) | Python `3.11.2` | `0` | `0` SHA/perm issues; `29` missing refs in `android-*.yml` | **FAIL (foreign workflow refs)** |
| `.env.example` / `.env.test.example` key uniqueness | Python `3.11.2` | `0` | `78/0 dups`, `28/0 dups` | **PASS** |
| `pytest`, `ruff==0.17.0`, Flask runtime, PostgreSQL `pg_dump`/`psql`, Ruby | — | — | — | **BLOCKED** |
| Firebase Emulator (`java` missing), live claim grant, Rules deploy | — | — | — | **BLOCKED** |
| Android Gradle / R8 / release signing | — | — | — | **BLOCKED** |
| SSLCOMMERZ, Brevo, SMS, Telegram, S3, ClamAV, Gemini sandboxes | — | — | — | **NOT RUN** |
| GitHub `main` reconciliation & Git history secret scan | — | — | — | **UNVERIFIABLE** |


---

## Addendum (2026-12-24) — Unified AI Regression Test Results (2026-12-24)
- `compile_applet` (`tsc && vite build`): **PASS**
- `lint_applet` (`tsc --noEmit`): **PASS**
- `npm test`: **152/152 PASS** (`test:server` `19/19`, `test:adapters` `51/51`, `test:unit` `82/82`)
- `python3 -m unittest tests/test_check_secrets.py tests/test_validate_repository_structure.py tests/test_unified_ai_intents.py`: **16/16 PASS**
- `python3 scripts/check_secrets.py --scan-dist`: **PASS** (`confirmed_findings=0`, `allowlisted_hits=3`)
- `python3 scripts/validate_repository_structure.py --fail-on-review`: **PASS** (`direct_marketplace_paths_outside_adapters=0`, `missing_relative_import_targets=0`)
- `python3 -m compileall -q app migrations tests run.py wsgi.py scripts`: **PASS**
- `python3 tests/test_apk_validator.py`: **9/9 PASS**
- Alembic static AST: **PASS** (`count=36`, single head `['20261105_01']`)
- `pytest tests/test_unified_ai.py`: **BLOCKED / NOT RUN** (missing `pytest`/`flask`).


## 2026-12-24 — Database-First Hybrid AI Regression Test Report

- `python3 -m py_compile` (12 Python files): **PASS**
- `python3 -m unittest tests/test_hybrid_ai_core.py -v`: **PASS** (15/15 passed)
- `npm test`: **PASS** (84/84 passed, 0 failed)
- `npm run lint` (`tsc --noEmit`): **PASS**
- `compile_applet` (`npm run build`): **PASS**
- `python3 scripts/validate_repository_structure.py --fail-on-review`: **PASS** (`direct_marketplace_paths_outside_adapters=0`)
- `python3 scripts/check_secrets.py`: **PASS** (see final run after dummy URI adjustment in `tests/test_hybrid_ai_core.py`)
- `python -m pytest tests/test_hybrid_ai_integration.py -q`: **NOT RUN (Blocked — pytest/flask/sqlalchemy absent)**
- `python -m ruff check .`: **NOT RUN (Blocked — ruff absent)**


## 2026-12-24 — Advanced Offline AI Regression Test Results

- `python3 -m py_compile app/ai/offline/*.py app/ai/core/orchestrator.py app/api/routes/ai.py tests/test_offline_ai_platform.py`: **PASS**
- `python3 -m unittest tests/test_hybrid_ai_core.py tests/test_offline_ai_platform.py -v`: **30/30 PASS** (15 hybrid core + 15 offline AI platform)
- `npm test` (including `src/lib/offlineLanguageRegistry.test.ts`): **88/88 PASS** (6 suites, 0 failures)
- `lint_applet` (`tsc --noEmit`): **PASS**
- `compile_applet` (`tsc && vite build`): **PASS**
- `python3 scripts/validate_repository_structure.py --fail-on-review`: **PASS** (`direct_marketplace_paths_outside_adapters=0`)
- `python3 scripts/check_secrets.py`: **PASS** (`confirmed_findings=0`)
- `pytest`, `ruff`, `flask`, PostgreSQL, optional Whisper/Piper/Tesseract/NLLB checks: **BLOCKED** (not installed in container)

---

## 2026-12-24 — Autonomous Marketplace AI + Smart Address (additive)

- Added saved-address book (`customer_saved_addresses`, migration `20261224_01`) with owner-scoped CRUD/API and natural-language parsing; Google Maps geocoding fails closed when unconfigured (status B: owner credentials required).
- Added autonomous shopping engines (list parsing, stock verification, order preview, one-YES confirmation via single-use `AIPendingAction`, order cancel/reorder, delivery tracking, navigation allowlist, honest asynchronous human-support handoff).
- Tests: `tests/test_addresses_api.py` + `tests/test_autonomous_shopping.py` (17 passed). Existing suites 53 passed (1 pre-existing conftest `login_admin` fixture error in `tests/test_orders.py`).
- Reports: `docs/architecture/AUTONOMOUS_MARKETPLACE_AI_REPORT.md`, `docs/architecture/SMART_ADDRESS_AI_LOCATION_REPORT.md`.

---

## 2026-12-24 — Ultimate 100-Feature Offline-First AI Slice (append-only)
| Suite | Result |
|-------|--------|
| `tests/test_marketplace_intelligence.py` | 8 passed |
| `tests/test_marketplace_intelligence.py` + `tests/test_hybrid_ai_integration.py` | 11 passed |
| intelligence + addresses + autonomous shopping + support | 32 passed |
| `tests/test_unified_ai.py` + `test_orders.py::test_admin_can_change_order_status` | 6 passed |
| offline/hybrid core/AI core/intent suites (batch) | 44 passed (plus hybrid integration 3 passed separately) |
| `tests/test_ai_features.py` alone | 27 passed |
| ruff changed files / compileall / alembic heads / diff check | passed / `20261224_01` / clean |
| Full repo suite, frontend build, Node tests, Android build, PostgreSQL runtime, browser E2E | not run this pass |


---

## 2026-12-25 — Offline AI Recovery Regression Results
- `python3 -m unittest tests/test_offline_ai_platform.py -v` -> **BLOCKED** (`ModuleNotFoundError: No module named 'click'` from `app/__init__.py:8`).
- `python3 -m unittest tests/test_offline_ai_recovery.py -v` -> **PASS (6/6, 0.005s)** (initially caught `_BUDGET_RE_LIST` bug on `"within my budget of 350"`, fixed and re-verified).
- `python3 -m py_compile` (8 modified `.py` files) -> **PASS (`PY_COMPILE_OK`)**.
- `npm test` (includes `tests-node/server-offline-ai.test.ts`) -> **PASS** (all server/adapter suites + 88/88 unit tests).
- `tsc --noEmit` & `npm run build` -> **PASS**.
- Live `curl` verification against `http://127.0.0.1:3000/api/v1/ai/*` -> **PASS (HTTP 200)**.
- Flask/PostgreSQL pytest & local LLM inference -> **NOT RUN** (dependencies/models not installed in container).


---

## Append-Only Update — 2026-12-25: Certification Regression Test Results

- `python3 -m unittest tests/test_offline_ai_recovery.py -v` — **8/8 PASS (0.007s)**
- `python3 -m py_compile` (6 modified `.py` files) — **PASS (exit 0)**
- `node --test tests-node/server-offline-ai.test.ts` — **5/5 PASS (425ms)** (includes mock Flask 500 -> Express 502 fail-closed check)
- `npm test` — **PASS (88/88 unit + server suites)**
- `compile_applet` — **PASS**
- `lint_applet` (`tsc --noEmit`) — **PASS (exit 0)**
- Live `curl` against `http://127.0.0.1:3000` — **PASS (HTTP 200)**
- Secret grep scan — **`NO_SECRETS_FOUND`**
- `tests/test_offline_ai_platform.py`, `pytest`, `ruff`, `flask db heads`, live PostgreSQL, local LLM inference — **BLOCKED / NOT RUN** (dependencies absent in container).
