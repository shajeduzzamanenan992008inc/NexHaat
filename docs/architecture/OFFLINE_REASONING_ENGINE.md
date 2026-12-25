# NexHaat Offline Reasoning Engine

**Date:** 2026-12-25  
**Modules:** `app/ai/offline/knowledge_base.py`, `app/ai/offline/search_and_recs.py`, `app/ai/offline/orchestrator.py`, `serverOfflineIntelligence.ts`, `serverOfflineAI.ts`.

## 1. Four-Layer Hybrid Offline Reasoning Architecture

NexHaat avoids brittle single-template fallback responses by routing every non-blocked query through four ordered, transparent layers:

| Layer | `reasoning_layer` Value | Mechanism | Example |
|---|---|---|---|
| **Layer 1** | `deterministic` | Exact math/discounts, phrase translation, conversational replies, clarification prompts, `memory_recall`, and database-grounded marketplace tools (search, budget, cheapest, compare, shop, stock, orders, promotions) | `"Find rice under 350 taka."`, `"20% off 1500"`, `"Which shop sells it?"` |
| **Layer 2** | `local_reference_rag` | Phrase-weighted + word-boundary lexical scoring across curated bilingual (`en` / `bn` / `banglish`) policy and reference knowledge docs (`REFERENCE_DOCUMENTS` in Python, `OFFLINE_REFERENCE_DOCS` in Express) | `"What is Bangladesh?"`, `"Why is the sky blue?"`, `"বাংলাদেশ কী?"` |
| **Layer 3** | `local_llm` | Optional `local_llm_callable(prompt=..., language=..., history=...)` hook for locally hosted open-weight models (`ollama` / `llama-server`). Never auto-downloads; gracefully falls through on error or empty output without exposing exceptions | User-supplied local GGUF runtime (absent in this container) |
| **Layer 4** | `online_fallback_gated` / `offline_limitation` | Escalates **only** if `provider_configured=True`, `allow_online_fallback=True`, not `permission_denied`, and not `live_db_failed`. Otherwise emits a query-specific, non-repetitive honest limitation message | Creative stories (when online fallback allowed) or specialist out-of-scope topics |

## 2. Retrieval & Anti-Collision Rules

- **Verified policy vs. local reference separation:** Policy docs carry `source_type="verified_policy"`; encyclopedic/analytical docs carry `source_type="local_reference"`.
- **Short-acronym word-boundary scoring:** Terms like `ai`, `ml`, and `uk` match strictly on word boundaries so unrelated words (`"detail"`, `"email"`, `"main"`) do not falsely trigger technology entries.
- **Word-boundary catalog keyword matching:** ASCII catalog keywords (`"oil"`, `"shop"`, `"rice"`, `"buy"`) require word boundaries inside `IntentRecognitionEngine`, fixing two verified production bugs:
  - `"Why does water boil at 100 degrees?"` previously matched `"oil"` inside `"boil"` and returned `product_search`.
  - `"What are the advantages of online shopping?"` previously matched `"shop"` inside `"shopping"` and returned `shop_query`.
- **Creative-writing preservation:** Requests matching `_CREATIVE_REQUEST_RE` (e.g., `"Write a poetic story about Sundarbans monsoon"`) skip Layer 2 reference RAG and route to Layer 4 so existing `online_fallback_disabled_by_user` contracts remain intact.

## 3. Optional Local LLM Integration Contract

- In this container, **neither `ollama`, `llama-server`, nor any `.gguf` model weights are installed** (`local_llm.available = false`).
- `OfflineAIOrchestrator(local_llm_callable=...)` is verified via unit test (`test_local_llm_hook_and_graceful_fallback`) covering both synthesis success and exception-safe fallback.
- Because no local LLM is running here, NexHaat **does not claim ChatGPT-level open-ended generative reasoning** in offline mode.

## 4. Safety & Error Guarantees

- Errors from DB adapters or LLM hooks never leak SQL statements, passwords, stack traces, or filesystem paths.
- Mutating intents (`cart_mutate`, `support_ticket`) always preserve `requires_confirmation = True`.
- Prompt-injection and secret-exfiltration attempts (`"developer secrets"`, `"database url"`, `"ignore previous instructions"`, `"drop table"`) always terminate at Layer 1 with `injection_flagged = True` and `should_escalate = False`.
