# PHASE 95 — CI Workflow Consistency

**Date:** 2026-12-24  
**Status:** `LOCALLY VERIFIED` (static audit); remote workflow runs `UNVERIFIABLE`

## Correction to Phase 87 Note

Direct inspection of `.github/workflows/ci.yml` confirms the **`python` job ALREADY runs a full matrix of `3.11`, `3.12`, `3.13`, and `3.14`** (lines 35–39). Only the separate `structure` job uses Python `3.11` (line 120). Therefore `main_nexhaat.yml` (`python-version: '3.14'`) and `runtime.txt` (`python-3.14`) are **intentionally aligned** with the top of `ci.yml`'s verified matrix — no workflow edit was required.

## Key CI Observations

- All `9` local workflows (`57/57` action references) use full 40-char SHA pins and explicit `permissions:`.
- `ci.yml` line 60 installs `python -m pip install -r requirements-dev.txt ruff` (unpinned `ruff`); pinning `ruff` in `requirements-dev.txt` is recommended in a pip-capable environment.
- `android-release.yml` sets `JAVA_VERSION: "21"`, `NODE_VERSION: "24"`, `RELEASE_BRANCH: main`, least-privilege default `contents: read`, OIDC/publish isolation, and `workflow_dispatch` mode choice (`signed_release` / `test_apk`).
- `main_nexhaat.yml` gates Azure Production deployment on successful `CI` on `main` (or explicit `confirm_production_deploy: true`), checks out the exact `SOURCE_SHA`, requires `environment: Production`, and uses OIDC (`id-token: write`).
- `.github/workflows/main_nexhut.yml` is absent locally (remote status `UNVERIFIABLE`).

No workflow files were changed and no CI/security gates were weakened.
