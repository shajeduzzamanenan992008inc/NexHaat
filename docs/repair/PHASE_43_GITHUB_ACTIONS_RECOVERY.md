# Phase 43 — GitHub Actions Failure Investigation

**Date:** 2026-12-23
**Verdict:** `BLOCKED` (remote logs unavailable; static workflow policy verified `0` issues)

## 1. Scope
Re-verify status of remote workflow run IDs `51526987149` (CI), `51526987106` (Config Validation), `51526987247` (CodeQL), and `51526987191` (Android QA & APK Release), audit all 8 active workflows under `/.github/workflows/`, and apply a Python equivalent of `.github/scripts/validate_github_config.rb` since Ruby is unavailable.

## 2. Files Inspected
- `/.github/workflows/ci.yml`
- `/.github/workflows/config-validation.yml`
- `/.github/workflows/codeql.yml`
- `/.github/workflows/android-qa-release.yml`
- `/.github/workflows/dependency-review.yml`
- `/.github/workflows/main_nexhaat.yml`
- `/.github/workflows/main_nexhut.yml`
- `/.github/workflows/sbom-provenance.yml`
- `/.github/scripts/validate_github_config.rb`
- `/.github/project-profile.json`
- `/docs/architecture/PHASE39_SBOM_AND_CODEQL_BLOCKERS_REPORT.md`

## 3. Files Modified
None.

## 4. Exact Changes
None (all 8 workflows already satisfy SHA-pinning, least-privilege permissions, and safety policies).

## 5. Commands Executed
- Python static policy validator mirroring `validate_github_config.rb` rules across all 8 active workflows and 37 Copilot frontmatter files.
- `run_project_checks.load_profile()` + `validate_checks(profile["ci"]["checks"])`.

## 6. Actual Results
| Run ID / Workflow | Classification | Evidence / Detail |
|---|---|---|
| `51526987149` — CI (`ci.yml`) | **BLOCKED** (remote logs unavailable) / **STATIC VERIFIED PASS** | `gh` CLI and GitHub API auth absent. Locally verified `ci.yml` SHA pinning & permissions OK, `.github/project-profile.json` fixed to 9 structured checks (`PASS`). Note Node `22` vs `@firebase/* >=24.12.0` tension (Phase 42). |
| `51526987106` — Config Validation (`config-validation.yml`) | **BLOCKED** (remote logs unavailable) / **OWNER ACTION / VERIFIED STATIC** | `ruby` is absent locally, so `validate_github_config.rb` could not execute. Equivalent Python check verified `8/8` workflows (`0` issues) and `37/37` Copilot frontmatter files matching the Ruby globs (`0` bad). (6 `*.prompt.md` files lack frontmatter, which `validate_github_config.rb` intentionally does not require.) |
| `51526987247` — CodeQL (`codeql.yml`) | **OWNER ACTION REQUIRED** / **BLOCKED** | `codeql.yml` is clean (`security-extended`, 3 languages, SHA-pinned, least-privilege). Prior documented error (`PHASE39_SBOM_AND_CODEQL_BLOCKERS_REPORT.md`): `Code scanning is not enabled for this repository.` Remote setting cannot be inspected/changed here. |
| `51526987191` — Android QA & APK Release (`android-qa-release.yml`) | **BLOCKED** | Release job intentionally fails closed when `NEXHAAT_KEYSTORE_*`, `NEXHAAT_RELEASE_BASE_URL`, and `NEXHAAT_MEDIA_BASE_URL` secrets/vars are absent. Quality-gate job also runs `validate_repository_structure.py --fail-on-review` (which flags `/bun.lock` if present in a branch). |
| `sbom-provenance.yml` | **VERIFIED STATIC** | Tar archive writes to `${RUNNER_TEMP}` and excludes `sbom.spdx.json` (fixes documented `tar: .: file changed as we read it` bug). Remote rerun not yet verified. |
| `main_nexhaat.yml` & `main_nexhut.yml` | **VERIFIED STATIC** | Both Azure workflows preserved, SHA-pinned, OIDC-authenticated, gated on `CI` success + `Production` environment. |
| `dependency-review.yml` | **VERIFIED STATIC** | SHA-pinned, read-only permissions, `fail-on-severity: moderate`. |

## 7. Test Counts / Exit Codes
- Workflow static policy audit: `8` workflows, `0` issues (`exit 0`).
- Copilot frontmatter check (exact Ruby globs): `37/37` valid, `0` bad (`exit 0`).
- `run_project_checks.py` schema check: `PASS (9 checks)`.

## 8. Blocked Checks & Reasons
- Direct log retrieval for runs `51526987149`, `51526987106`, `51526987247`, `51526987191`: **BLOCKED** (`gh` missing, no authenticated API access, `.git` absent).
- Native Ruby execution of `.github/scripts/validate_github_config.rb`: **BLOCKED** (`ruby` not installed).
- Live CodeQL/SBOM/Azure/Android workflow reruns: **BLOCKED** (no push/dispatch authorization).

## 9. Security Impact
No workflow permissions widened, no action pins downgraded, no `pull_request_target` introduced.

## 10. Feature-Preservation Confirmation
Both `main_nexhaat.yml` and `main_nexhut.yml` Azure deployment workflows preserved intact.

## 11. Remaining Owner Actions
1. Retrieve actual logs for runs `51526987149`, `51526987106`, `51526987247`, and `51526987191` in GitHub Actions UI.
2. Enable **GitHub Code Scanning** under **Settings → Security → Code security and analysis** so `codeql.yml` can upload SARIF results.
3. Configure Android release signing secrets/vars before expecting `android-qa-release.yml` release job to pass.
4. Trigger authorized runs on `main` after resolving Node 22/24 and ensuring `bun.lock` is excluded.
