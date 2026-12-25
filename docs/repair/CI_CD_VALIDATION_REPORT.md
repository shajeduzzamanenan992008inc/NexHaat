# NexHaat — CI/CD Validation Report

- **Date:** `2026-12-23`
- **Phase:** `Phase 01` — GitHub Actions and CI/CD Repair
- **Status:** **CODE COMPLETE / LOCAL VALIDATION PASSED** (GitHub-hosted runs, Ruby validator, and upstream SHA API check pending on GitHub)

## 1. Summary of Changes Applied

| Issue ID | File(s) | Change Applied | Verification |
|---|---|---|---|
| `CI-001` | `/package-lock.json` (created), `/bun.lock` (deleted) | Generated clean `package-lock.json` via isolated temp dir (`npm install --package-lock-only --no-audit --no-fund --ignore-scripts`) so all `735` entries carry real npm registry `resolved` URLs and SHA-512 `integrity` hashes without modifying `node_modules/`. Removed competing `/bun.lock`. | `validate_repository_structure.py --fail-on-review` → **PASS** (`node_lockfile_packages=735`, `node_lockfile_entries_without_resolved_integrity=0`) |
| `CI-002` | `/.github/workflows/android-qa-release.yml` (lines `182–195`) | **No change required (revalidated false positive).** After YAML strips the 10-space block scalar indentation, bash sees `PY` at column 0 inside `if ... fi`. Also verified line `83` (`python3 tests/test_apk_validator.py`) runs directly and passes all 9 tests. | `bash -n` exit `0`; `python3 tests/test_apk_validator.py` → **9 passed, 0 failed** |
| `CI-003` | `/.github/workflows/main_nexhaat.yml`, `/.github/workflows/main_nexhut.yml` | Preserved both active Azure Web Apps (`nexhaat` and `nexhut`, `Production` slot, separate OIDC secrets). Converted triggers to `workflow_run` on `CI` (`completed`, `success`, `push`, `main`) plus `workflow_dispatch` restricted to `refs/heads/main` with explicit `confirm_production_deploy: true` boolean input. Checkout pinned to exact CI-tested `SOURCE_SHA` (`persist-credentials: false`). Added top-level `permissions: contents: read`, job-level least privilege, `concurrency` (`cancel-in-progress: false`), `timeout-minutes`, mandatory `environment: Production`, secret/dotenv excludes from artifact upload, and full 40-char SHA pinning on every action. | Python workflow policy audit → **OK** (both files) |
| `CI-004` | `/.github/workflows/dependency-review.yml`, `/.github/workflows/sbom-provenance.yml` | Pinned `actions/dependency-review-action` (`@a1d282b36b6f3519aa1f3fc636f609c47dddb294 # v5.0.0`), `actions/upload-artifact` (`@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2`), and `actions/download-artifact` (`@9000827ccba6bdab643e8b6fd33ac0654aef8333 # v8.0.2`). | Python workflow policy audit → **OK** (all 8 active workflows) |
| `CI-005` | `/.github/project-profile.json` (updated), `/.github/PRODUCT-SALES-PAGE.md` (deleted) | Populated `project-profile.json` with accurate NexHaat metadata, classification, deployment targets, and real CI commands (`noChecksPolicy: "fail"`). Deleted unreferenced generic kit sales sheet `PRODUCT-SALES-PAGE.md`. Kept kit files still referenced by `README-github.md`/`KIT-METADATA.json` untouched pending owner decision. | JSON schema check → **OK**; `grep` confirmed zero remaining references to `PRODUCT-SALES-PAGE.md` |

## 2. Active Workflow Policy Matrix (8/8 Active Workflows)

Python equivalent of `.github/scripts/validate_github_config.rb` rules (`@main/@master/@HEAD`, `permissions: write-all`, `pull_request_target`, top-level `permissions:`, 40-hex commit SHA pinning):

| Workflow | Status |
|---|---|
| `android-qa-release.yml` | **OK** |
| `ci.yml` | **OK** |
| `codeql.yml` | **OK** |
| `config-validation.yml` | **OK** |
| `dependency-review.yml` | **OK** |
| `main_nexhaat.yml` | **OK** |
| `main_nexhut.yml` | **OK** |
| `sbom-provenance.yml` | **OK** |

Copilot frontmatter presence check: **`37` files checked, `0` errors** (YAML syntax parse via PyYAML / Ruby `NOT RUN` because neither PyYAML nor Ruby is installed in this container).

## 3. Pinned Action SHAs Introduced in Phase 01

| Action | Version Comment | Full 40-char SHA | Verification Source |
|---|---|---|---|
| `actions/dependency-review-action` | `v5.0.0` | `a1d282b36b6f3519aa1f3fc636f609c47dddb294` | Grounded web search (GitHub/Apache workflow references) |
| `actions/upload-artifact` | `v7.0.2` | `cf430e030ddbb5b0abf93d22962f4752f3646cd9` | Grounded web search |
| `actions/download-artifact` | `v8.0.2` | `9000827ccba6bdab643e8b6fd33ac0654aef8333` | Grounded web search |
| `azure/login` | `v2.3.1` | `7184910d9eb2b1c5e48f7073824a90609bb9b6d6` | Grounded web search |
| `azure/webapps-deploy` | `v3.0.8` | `02a81bead70021f5284939794bcec79c271ab383` | Grounded web search |
| `actions/checkout` / `actions/setup-python` | `v7.0.1` / `v7.1.0` | Existing pins reused from `ci.yml` | Already pinned in repository |

> **Verification note:** Confirm these SHAs directly via GitHub API / first GitHub Actions run when pushing to GitHub, and verify `Production` GitHub Environment required reviewers are configured in GitHub Settings.

## 4. Remaining CI/CD Items & Environment Notes
- `ruby .github/scripts/validate_github_config.rb` → **NOT RUN** (Ruby unavailable here).
- `npm ci` full clean reinstall → **NOT RUN** (intentionally avoided wiping working preview `node_modules/`; lockfile integrity validated statically via `validate_repository_structure.py`).
- `@firebase/*` packages emit `EBADENGINE` warnings requiring `node >= 24.12.0` while `ci.yml` and container run Node `22` (`v22.24.0`). Tracked as `CI-007` (P2).
- `main_nexhaat.yml` / `main_nexhut.yml` remain on Python `3.14` matching `runtime.txt`; local container runs Python `3.11.2` (`CI-006`).
- Broader cleanup of remaining referenced generic kit docs (`KIT-METADATA.json`, `KIT-VALIDATION-REPORT.md`, `PRODUCT-LAUNCH-CHECKLIST.md`, `licensing/COMMERCIAL-LICENSE-TEMPLATE.md`, non-used language instruction docs) deferred pending explicit owner approval.

---

## 2026-12-24 — Autonomous Marketplace AI + Smart Address (additive)

- Added saved-address book (`customer_saved_addresses`, migration `20261224_01`) with owner-scoped CRUD/API and natural-language parsing; Google Maps geocoding fails closed when unconfigured (status B: owner credentials required).
- Added autonomous shopping engines (list parsing, stock verification, order preview, one-YES confirmation via single-use `AIPendingAction`, order cancel/reorder, delivery tracking, navigation allowlist, honest asynchronous human-support handoff).
- Tests: `tests/test_addresses_api.py` + `tests/test_autonomous_shopping.py` (17 passed). Existing suites 53 passed (1 pre-existing conftest `login_admin` fixture error in `tests/test_orders.py`).
- Reports: `docs/architecture/AUTONOMOUS_MARKETPLACE_AI_REPORT.md`, `docs/architecture/SMART_ADDRESS_AI_LOCATION_REPORT.md`.
