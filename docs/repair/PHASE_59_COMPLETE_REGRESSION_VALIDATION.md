# Phase 59 — Complete Reproducible Regression Validation

**Date:** 2026-12-23
**Environment:** Linux container, Node.js `v22.24.0`, npm `10.9.9`, Python `3.11.2` (no `pip`), no `.git`, no `ruby`, no PostgreSQL, no Android SDK, no Firebase Emulator.

## 1. Exact Command Results

| Command | Exit | Tests / Items | Passed | Failed | Skipped | Mode | Limitations |
|---|---:|---:|---:|---:|---:|---|---|
| `npm run test:server` | `0` | 12 | 12 | 0 | 0 | Real Node unit/HTTP | Local mock/in-memory |
| `npm run test:adapters` | `0` | 51 | 51 | 0 | 0 | Real Node unit | Mocked fetch/adapters |
| `npm run test:unit` (incl. `apkDownloadService.test.ts`) | `0` | 69 | 69 | 0 | 0 | Real Node unit | 1 suite, 14 files |
| `node --import tsx --test src/services/apkDownloadService.test.ts` | `0` | 4 | 4 | 0 | 0 | Real Node unit | Standalone check |
| `tsc --noEmit` (`lint_applet`) | `0` | — | PASS | 0 | — | Static type check | — |
| `tsc && vite build` (`compile_applet`) | `0` | — | PASS | 0 | — | Production build | Built on Node 22 |
| `python3 -m compileall -q app migrations tests run.py` | `0` | — | PASS | 0 | — | Syntax/bytecode | No runtime imports |
| `python3 -c "import py_compile; py_compile.compile('tests/test_backup_security.py', doraise=True)"` | `0` | 1 | PASS | 0 | — | Syntax check | `pytest` unavailable |
| `python3 tests/test_apk_validator.py` | `0` | 9 | 9 | 0 | 0 | Real Python script | Synthetic fixtures |
| Migration AST graph check (`migrations/versions/*.py`) | `0` | 35 | 35 unique / 1 head (`20261104_01`) | 0 | — | Static AST | Not executed against DB |
| JSON validation (strict `json.load`) | `0` | 8 | 7 | 1 (`tsconfig.json` JSONC comments) | — | Static check | Expected JSONC syntax |
| Conflict-marker scan | `0` | — | 0 markers | 0 | — | Static grep | `app/ src/ tests/ tests-node/ migrations/ .github/ docs/repair/` |
| Secret pattern scan | `0` | — | 0 hits | 0 | — | Static regex | AWS/GitHub/sk-/PEM keys |
| Workflow SHA-pin & permissions scan | `0` | 8 | 8 | 0 | — | Static Python | `ci.yml` & `main_nexhut.yml` absent |
| `python3 scripts/validate_repository_structure.py --fail-on-review` | `1` | 196 paths | — | 2 failures | — | Static check | Missing `package-lock.json` & present `bun.lock` |

*(Do not sum unrelated test suites; Node `npm test` subtotal = **132 passed, 0 failed** across 20 files; Python APK validator = **9 passed, 0 failed**.)*

## 2. Blocked / NOT RUN Checks

- `npm ci` / `npm ls --all` (`package-lock.json` absent in workspace snapshot)
- `python3 -m pip check` (`pip` not installed)
- `python3 -m pytest -q` (`pytest` not installed)
- `python3 -m ruff check .` (`ruff` not installed)
- `python3 -m flask --app run.py db heads` (Flask/Alembic not installed)
- `ruby .github/scripts/validate_github_config.rb` (`ruby` not installed)
- PostgreSQL `pg_dump`/`psql` TLS integration drill (no PostgreSQL instance/binaries)
- Firestore Emulator & rule deployment (not installed; deploy disabled)
- Android Gradle build/tests/signing (no JDK/SDK/keystore)
- Live GitHub Actions log inspection & CodeQL (no auth/`gh`)
- Live provider sandboxes (SSLCOMMERZ, Brevo, SMS, Telegram, Gemini, S3, ClamAV)

## 3. `bun.lock` Platform Regeneration Analysis

- **Observed behavior:** `bun.lock` was deleted during initial migration normalization, then regenerated (`Dec 24 07:12`) when `install_applet_dependencies` executed.
- **Cause:** AI Studio's hosted Node container dependency installer writes `bun.lock`.
- **`.gitignore` status:** Already ignored at `.gitignore` line 61 (`bun.lock`).
- **Action taken:** Left `bun.lock` untouched to avoid fighting the container runtime; preserved repository structure policy (`scripts/validate_repository_structure.py`) unmodified; flagged missing `package-lock.json` for reconciliation in a clean Git clone.
