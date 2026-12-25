# Offline-First Hybrid AI Report

- **Date:** 2026-12-24
- **Verdict:** **B — IMPLEMENTATION PRESENT, OWNER ACTION REQUIRED** for live-provider verification.

## Routing Architecture (as implemented in repo)

`User Input → intent detection → local database/FAQ/offline engine → confidence evaluation → online AI fallback only when allowed → validated tool/response`

| Layer | File | What it does |
|-------|------|--------------|
| Intent/language/budget | `app/ai/core/intents.py` | Deterministic EN/BN/Banglish/HI detection, budget extraction, prompt-injection flags |
| Hybrid routing/confidence | `app/ai/core/hybrid.py` | Configurable confidence score and escalation thresholds |
| Database knowledge | `app/ai/knowledge.py` | Live products, stock, shops, orders, policy from DB |
| Offline package | `app/ai/offline/*` | Local NLU, FAQ, translation, 56-language capability registry, CPU-only model registry |
| Provider/credit guard | `app/ai/core/provider.py`, `credit_guard.py` | Bounded escalation, token accounting, rate limits, cache, redaction helpers |

## Verification in This Pass

- `tests/test_hybrid_ai_integration.py` (3 passed after repairing test config/seed drift):
  - database-first product/shop/order/FAQ answers did not call the online provider
  - seller/customer ownership isolation verified
  - admin-only metrics RBAC verified (`token_source=provider_reported_only`, no fabricated savings)
- `tests/test_offline_ai_platform.py`, `tests/test_hybrid_ai_core.py`, `tests/test_ai_core.py`, `tests/test_unified_ai_intents.py` passed in batch (44 passed total with other files).
- `tests/test_ai_features.py` alone: 27 passed; 1 combined-suite failure due to shared in-process rate-limit state.

## Honest Limitations

- No real online provider call was made (no API key; not required for local tests).
- Confidence values are deterministic heuristics with configurable thresholds, not calibrated probabilities.
- Token accounting relies on provider-reported numbers; estimated credit savings are intentionally `null`.
- Offline speech models are not installed; the language matrix reports browser speech hints separately.
