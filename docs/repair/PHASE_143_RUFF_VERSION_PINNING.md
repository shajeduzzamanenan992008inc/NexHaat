# PHASE 143 — Ruff Version Pinning

**Date:** 2026-12-24  
**Repository:** `https://github.com/shajeduzzamanenan992008inc/NexHaat.git`  
**Branch Target:** `main`  
**Status:** `PASS_WITH_WARNINGS`

## Evidence & Findings

Confirmed exact gap: `ci.yml:60` runs `python -m pip install -r requirements-dev.txt ruff` (unpinned) and `requirements-dev.txt` omits `ruff`. Because neither `pip` nor `ruff` is available locally to test lint compatibility against the repo's `pyproject.toml` rule set (`E4,E7,E9,F,I,W,UP,B,C4,SIM,PIE,RET,PERF`), no untested version pin was blindly written. Recommended action: pin `ruff>=0.X,<0.(X+1)` in `requirements-dev.txt` matching the latest green CI run and drop bare `ruff` from `ci.yml:60`.

## Safety Compliance

- No features removed, disabled, downgraded, or bypassed.
- No Git commit, push, merge, tag, release, deployment, Firestore rules deploy, or secret exposure performed.
