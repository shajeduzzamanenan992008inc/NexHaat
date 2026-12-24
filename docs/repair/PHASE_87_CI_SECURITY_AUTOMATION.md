# PHASE 87 — GitHub Actions & Security Automation

**Date:** 2026-12-24  
**Status:** LOCALLY VERIFIED (static workflow audit); remote CI execution UNVERIFIABLE (no GitHub auth)

## Workflow Security Audit (All 9 Local Workflows)

| Workflow | Action Uses | Unpinned | `permissions:` | `environment:` | OIDC (`id-token`) | Node | Python |
|---|---|---|---|---|---|---|---|
| `android-ci.yml` | 15 | 0 | Yes | No | No | `24` | — |
| `android-emulator-e2e.yml` | 8 | 0 | Yes | No | No | `24` | — |
| `android-release.yml` | 11 | 0 | Yes | Yes | Yes | `24` | — |
| `ci.yml` | 6 | 0 | Yes | No | No | `24` | `3.11` |
| `codeql.yml` | 3 | 0 | Yes | No | No | — | — |
| `config-validation.yml` | 1 | 0 | Yes | No | No | — | — |
| `dependency-review.yml` | 2 | 0 | Yes | No | No | — | — |
| `main_nexhaat.yml` | 6 | 0 | Yes | Yes | Yes | — | `3.14` |
| `sbom-provenance.yml` | 5 | 0 | Yes | No | Yes | — | — |

## Findings

- All **57** action references across all **9** workflows use full 40-char SHA pins (**0** unpinned).
- Every workflow declares explicit top-level `permissions:`.
- `.github/dependabot.yml` covers `github-actions`, `npm`, `pip`, and `gradle`.
- **Alignment note:** `ci.yml` tests Python `3.11`, while `main_nexhaat.yml` and `runtime.txt` target Python `3.14` (both valid within `pyproject.toml` `>=3.11,<4.0`, though matrix testing `3.14` in `ci.yml` is recommended on remote).
- **Missing local file note:** `main_nexhut.yml` is absent locally (`main_nexhaat.yml` is present). Remote existence is UNVERIFIABLE without GitHub auth.
- No workflow files were modified; no permissions or security gates were weakened.
