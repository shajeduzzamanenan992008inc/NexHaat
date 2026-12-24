# PHASE 76 — GitHub Actions Failure Root-Cause Analysis

**Repository:** `shajeduzzamanenan992008inc/NexHaat`  
**Primary Branch:** `main`  
**Phase 76 Status:** **`LOCALLY VERIFIED` (static audit of 9 workflows)** / **`UNVERIFIABLE` (remote run logs inaccessible)**

---

## 1. Local Workflow Audit (9 Workflows Present)

| File | Workflow Name | Top-Level `permissions:` | `uses:` | Unpinned | `id-token: write` (OIDC) | Production `environment:` |
|---|---|---|---:|---:|---|---|
| `android-ci.yml` | Android CI | `True` | 15 | 0 | `False` | `False` |
| `android-emulator-e2e.yml` | Android Virtual Device E2E | `True` | 8 | 0 | `False` | `False` |
| `android-release.yml` | Android Signed Release Build | `True` | 11 | 0 | `True` | `False` |
| `ci.yml` | CI | `True` | 6 | 0 | `False` | `False` |
| `codeql.yml` | CodeQL Security Analysis | `True` | 3 | 0 | `False` | `False` |
| `config-validation.yml` | GitHub Configuration Validation | `True` | 1 | 0 | `False` | `False` |
| `dependency-review.yml` | Dependency Review | `True` | 2 | 0 | `False` | `False` |
| `main_nexhaat.yml` | Build and deploy Python app to Azure Web App - nexhaat | `True` | 6 | 0 | `True` | `True` |
| `sbom-provenance.yml` | NexHaat SBOM and Provenance | `True` | 5 | 0 | `True` | `False` |

All **9** local workflows use full 40-character commit SHAs (`unpinned=0`) and explicit least-privilege `permissions:` blocks. OIDC safeguards (`id-token: write`) and production environment protection on `main_nexhaat.yml` are intact.

---

## 2. Historical Run ID Accessibility

| Workflow | Run ID | Remote Log Status | Diagnosis |
|---|---|---|---|
| CI | `51526987149` | `UNVERIFIABLE` | No `.git`, no `gh` CLI, GitHub API HTTP 404 unauthenticated. Causes not invented. |
| Configuration Validation | `51526987106` | `UNVERIFIABLE` | Same auth blocker; Ruby validator also unavailable locally. |
| CodeQL | `51526987247` | `UNVERIFIABLE` | Same auth blocker; repo CodeQL enablement cannot be inspected. |
| Android QA & Release | `51526987191` | `UNVERIFIABLE` | Same auth blocker; `.github/workflows/android-qa-release.yml` absent locally. |

---

## 3. Locally Reproducible CI Risks (Non-Fabricated)

1. **`validate_repository_structure.py --fail-on-review` returns `EXIT_STRUCT=1`:** Sole failure is container-generated `bun.lock` (ignored by `.gitignore:61`). Must stay untracked in Git.
2. **Node engine mismatch in Node 22 environments:** 18 lockfile entries require Node `>=24.12.0`; workflows already pin `NODE_VERSION: "24"`.
3. **Ruby / Python / Android CI checks unrun locally:** Missing `ruby`, `pip`/`ensurepip`, `pytest`, `ruff`, `flask`, `java`, `gradle`, and Android SDK.
4. **Missing workflows:** `android-qa-release.yml` and `main_nexhut.yml` are absent from the local snapshot (zero references found outside `docs/`).

**No GitHub settings were changed and no workflows were triggered or modified.**
