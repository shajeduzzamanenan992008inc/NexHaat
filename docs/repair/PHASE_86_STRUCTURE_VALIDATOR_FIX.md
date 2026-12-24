# PHASE 86 — `bun.lock` & Structure Validator Root-Cause Fix

**Date:** 2026-12-24  
**Status:** LOCALLY VERIFIED (`repository_structure=PASS`, `5/5` regression tests passed)

## Root Cause

- `.gitignore` line 61 explicitly ignores `bun.lock`.
- `scripts/validate_repository_structure.py` previously failed unconditionally whenever `(ROOT / competing).exists()` returned `True`, without checking whether the file was untracked/ignored or tracked in Git.
- Because the hosted platform regenerates `bun.lock`, `python3 scripts/validate_repository_structure.py --fail-on-review` failed with exit `1`.

## Minimal Safe Fix Applied

Modified `/scripts/validate_repository_structure.py`:
- Added `_is_literally_gitignored(filename)`: checks root `.gitignore` for exact non-negated entries (`filename` or `/{filename}`), honoring later negations (`!{filename}` / `!/{filename}`).
- Added `_competing_lockfile_status(filename)`:
  - When `.git` exists: tracked competing lockfiles **always fail** (even if listed in `.gitignore`). Only untracked files ignored by `git check-ignore -q` are skipped; untracked unignored files still fail.
  - When `.git` is absent: never fabricates tracked/untracked status; skips only if literally ignored in `.gitignore` and prints `IGNORED_ARTIFACT: bun.lock (listed in .gitignore (.git unavailable; tracked status unverified))`.
- Kept `REQUIRED_CONFIG`, `package-lock.json` integrity/sync checks, deletion/rename/missing-file checks untouched.
- Added output fields `ignored_competing_lockfiles` and `git_metadata_available`.

## Regression Tests Added & Executed

Created `/tests/test_validate_repository_structure.py` (stdlib `unittest`, compatible with pytest):
- `test_untracked_gitignored_bun_lock_is_allowed_in_git_repo` — OK
- `test_tracked_bun_lock_still_fails_even_when_gitignored` — OK
- `test_unignored_competing_lockfile_still_fails_in_git_repo` — OK
- `test_without_git_literally_ignored_bun_lock_passes_with_unverified_note` — OK
- `test_without_git_negated_or_unlisted_lockfile_still_fails` — OK

Total: **`5/5` passed (`0.141s`)**.

## Validator Result After Fix

`python3 scripts/validate_repository_structure.py --fail-on-review` -> **exit `0` (`repository_structure=PASS`)**:
- `required_docs=6/6`
- `registry_paths_checked=196`
- `direct_marketplace_paths_outside_adapters=0`
- `express_ai_call_sites=2`
- `missing_relative_import_targets=0`
- `missing_required_config=0`
- `node_manifest_dependencies_declared=27`
- `node_lockfile_packages=735`
- `node_lockfile_entries_without_resolved_integrity=0`
- `ignored_competing_lockfiles=1`
- `git_metadata_available=false`
