# PHASE 108 — CI Reproducibility & Dependency Governance

**Date:** 2026-12-24  
**Status:** `LOCALLY VERIFIED` (Node 22 + Python static + validator); Node 24 & Python `pytest`/`ruff` `BLOCKED`

## Verified Checks

| Check | Exit | Result | Environment |
|---|---:|---|---|
| `npm ls --all` | `0` | `1634` lines, `0` stderr | Node `v22.24.0` |
| `npm run test:server` | `0` | `12/12` pass, `0` fail, `0` skip | Node `v22.24.0` |
| `npm run test:adapters` | `0` | `51/51` pass, `0` fail, `0` skip | Node `v22.24.0` |
| `npm run test:unit` | `0` | `69/69` pass, `0` fail, `0` skip | Node `v22.24.0` |
| `tsc --noEmit` (`lint_applet`) | `0` | Pass | Node `v22.24.0` |
| `tsc && vite build` (`compile_applet`) | `0` | Pass | Node `v22.24.0` |
| `python3 -m compileall -q app migrations tests run.py` | `0` | Pass | Python `3.11.2` |
| `python3 scripts/validate_repository_structure.py --fail-on-review` | `0` | `repository_structure=PASS` | Python `3.11.2` |
| `npm ci` on Node `>=24.12.0` | — | **BLOCKED** (no Node 24) | — |
| `pytest -q`, `ruff check .`, `flask db heads` | — | **BLOCKED** (no pip/packages) | — |

All 9 local workflows keep full 40-char SHA-pinned actions and explicit `permissions:`. `ci.yml` covers Python `3.11`–`3.14` and Node `24`. No dependency versions were downgraded or modified.
