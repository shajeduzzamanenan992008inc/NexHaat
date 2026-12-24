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
