# Phase 62 — Canonical GitHub Main Recovery

**Date:** 2026-12-24
**Canonical Remote `main` HEAD SHA:** `UNVERIFIABLE` (no `.git` / no authenticated GitHub access; unauthenticated API returns HTTP 404 — private repo auth failure vs missing resource cannot be distinguished).

## 1. Local Workspace SHA-256 Snapshot & Classification

Because canonical remote `main` cannot be fetched without credentials, every file is classified **`UNVERIFIABLE`** against remote `main` (local presence recorded accurately below).

| Path | Local Presence | Local SHA-256 | Remote Comparison |
|---|---|---|---|
| `.github/workflows/ci.yml` | Present (created locally in prior remediation) | `162f4799...23b9` | `UNVERIFIABLE` |
| `.github/workflows/android-qa-release.yml` | **MISSING** | — | `UNVERIFIABLE` |
| `.github/workflows/main_nexhaat.yml` | Present | `92d9836e...de97` | `UNVERIFIABLE` |
| `.github/workflows/main_nexhut.yml` | **MISSING** | — | `UNVERIFIABLE` |
| `.github/workflows/codeql.yml` | Present | `1d911680...f9a6` | `UNVERIFIABLE` |
| `.github/workflows/config-validation.yml` | Present | `bf251b3b...8f4d` | `UNVERIFIABLE` |
| `.github/workflows/dependency-review.yml` | Present | `df0b3192...1db7` | `UNVERIFIABLE` |
| `.github/workflows/sbom-provenance.yml` | Present | `68b7e4c6...0396` | `UNVERIFIABLE` |
| `.github/dependabot.yml` | Present (pruned to 4 ecosystems) | `dfe59fb4...d4d2` | `UNVERIFIABLE` |
| `package.json` | Present | `9d300257...cf33` | `UNVERIFIABLE` |
| `package-lock.json` | Present (resolved from npm registry in prior turn) | `41a4e57c...213d` | `UNVERIFIABLE` |
| `bun.lock` | Present (platform-regenerated; in `.gitignore:61`) | `0c7594de...d7d7` | `UNVERIFIABLE` |
| `runtime.txt` | Present (`python-3.14`) | `343848b3...5b19` | `UNVERIFIABLE` |
| `pyproject.toml` | Present | `f4ecd21c...f08e` | `UNVERIFIABLE` |
| `app/services/backup.py` | Present | `256bdea3...f38d` | `UNVERIFIABLE` |
| `firestore.rules` | Present | `e58a1c9d...f427` | `UNVERIFIABLE` |
| `firebase-blueprint.json` | Present | `4bc7da3a...7c80` | `UNVERIFIABLE` |
| `tests/test_backup_security.py` | Present (9 tests) | `7483b5f7...3ce2` | `UNVERIFIABLE` |
| `tests-node/portal-api-adapters.test.mjs` | Present | `26bc5a24...820` | `UNVERIFIABLE` |
| `src/services/apkDownloadService.test.ts` | Present | `52b3b147...6f1d` | `UNVERIFIABLE` |
| `public/downloads/metadata.json` | Present (`verified: false`) | `bcd304dd...5af` | `UNVERIFIABLE` |
| `android/` | Present | (directory) | `UNVERIFIABLE` |
| `APK/` | **MISSING** | — | `UNVERIFIABLE` |

## 2. Preservation & Safety

- No local files were overwritten.
- No fake Git repository or commit history was initialized.
- Remote reconciliation must be performed by the owner inside an authenticated clone of `shajeduzzamanenan992008inc/NexHaat`.
