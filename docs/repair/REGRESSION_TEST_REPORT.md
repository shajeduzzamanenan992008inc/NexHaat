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
