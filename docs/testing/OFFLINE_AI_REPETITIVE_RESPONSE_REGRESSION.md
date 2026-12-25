# Offline AI Repetitive Response Regression Report

**Date:** 2026-12-25  
**Test Bucket:** `repetitive_regression` (50 distinct prompts executed sequentially in a single session `eval_rep_session`)  
**Unit Checks:** `test_answer_quality_validator_prevents_repeated_fallback` (Python), `server-offline-ai.test.ts` (Express)

## 1. Root Cause of Prior Repetitive Responses

Before reconstruction, NexHaat collapsed every non-marketplace prompt into a single static `general_query` fallback string. Express had no session memory or reference corpus, and `AnswerQualityValidator` did not exist. Additionally, `UnifiedAiChat.tsx` called `runLocalCatalogFallback()` unconditionally if `serverEscalate` was set and online AI was unavailable, risking replacement of backend answers with one static offline message.

## 2. Safeguards Added

1. **Curated Bilingual Reference Corpus (`knowledge_base.py`, `OFFLINE_REFERENCE_DOCS`)**: Known geography, science, technology, math, history, and shopping-guidance questions return distinct, topic-grounded `local_reference` explanations.
2. **Non-Repetitive Honest Limitation Builder (`_build_limitation_reply`, `buildHonestLimitationReply`)**: References the user's extracted topic phrase and checks `recent_fallback_hashes` (last 6 fallback signatures). When a duplicate fallback signature is detected, a deterministic rewrite produces a distinct explanation.
3. **Frontend Stream Preservation (`UnifiedAiChat.tsx`)**: Tracks `serverHasContent` on streamed `delta` events and guards against cumulative replay chunks so valid streamed backend responses are never overwritten by `runLocalCatalogFallback()`.

## 3. Measured Regression Results (Real Execution)

- **Unique answers across 50 distinct sequential prompts:** **49 / 50** (`2.0%` duplicate rate)
- **Duplicate fallback responses:** **0 / 50** (`0.0%`)
- **Single observed duplicate (documented honestly):**
  - Prompt 20: `"Explain topic number 20: salt evaporation"`
  - Prompt 33: `"Explain topic number 33: dew condensation"`
  - Both legitimately resolved via `local_reference_rag` to the shared curated **`water_cycle`** document (*"Rain forms through the water cycle: sunlight heats water so it evaporates into vapor..."*).
- **Unknown specialist prompts (Python & Express tests):**
  - `"Explain quantum chromodynamics gluon lattice"`
  - `"Explain medieval feudal manor taxation law"`
  - `"Explain cretaceous sauropod femur histology"`
  - Result: **3 / 3 distinct answers** in both Python and Express.

## 4. Follow-Up Improvement Option

Adding dedicated micro-notes for industrial evaporation and dew-point condensation to `REFERENCE_DOCUMENTS` would bring `repetitive_regression` to `50/50` unique answers without relying on a local LLM.
