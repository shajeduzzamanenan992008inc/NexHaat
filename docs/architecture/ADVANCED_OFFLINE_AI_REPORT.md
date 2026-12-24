# NexHaat — Omega-Class Advanced Offline AI Report

**Date:** 2026-12-24  
**Verdict:** **B — IMPLEMENTED, OWNER ACTION REQUIRED**  
**Scope:** Additive upgrade extending the existing unified NexHaat Database-First Hybrid AI Assistant. Preserves all existing Flask `/api/v1` authority, database schema/migrations, Telegram bots, Android contracts, five auxiliary studio tabs, NexHaat brand palette, frosted glass UI, and continuous phase animations.

---

## 1. Architecture Summary

The offline intelligence layer lives in the pure-stdlib package `app/ai/offline/` and is wired additively into `app/ai/core/orchestrator.py` and `app/api/routes/ai.py`, mirrored on the web client by `src/lib/offlineLanguageRegistry.ts`, `src/lib/offlineVoice.ts`, `src/lib/unifiedAiApi.ts`, and `src/components/UnifiedAiChat.tsx`.

- **Zero-credit primary path:** Supported tasks (language/RTL detection, Banglish normalization, prompt-injection blocking, safe arithmetic/discount calculations, verified local commerce FAQ retrieval, EN↔BN/Banglish commerce phrase translation, bounded TXT/CSV/JSON analysis, and browser-native STT/TTS) execute locally with zero paid AI API calls.
- **Authoritative live data:** Product, stock, shop, seller, and order intelligence delegate lazily to `app.ai.knowledge` and enforce existing Flask RBAC/ownership checks.
- **Optional automatic online escalation:** Complex general questions or unsupported language packs escalate to configured online AI only when `provider_configured=True`. Permission denials, prompt injections, and failed live DB lookups never escalate.

---

## 2. All 17 Modular Intelligence Services

| Service | Module | Responsibility |
|---|---|---|
| `OfflineAIOrchestrator` | `app/ai/offline/orchestrator.py` | Coordinates all offline services and session turn handling |
| `IntentRecognitionEngine` | `app/ai/offline/nlu.py` | Multilingual customer/seller/admin/rider voice & text intents |
| `NaturalLanguageUnderstandingEngine` | `app/ai/offline/nlu.py` | Normalization, synonym expansion, budget/order extraction, injection flagging |
| `ConversationContextEngine` | `app/ai/offline/orchestrator.py` | Per-user isolated turns, language persistence, secret-blocked preferences |
| `DatabaseIntelligenceEngine` | `app/ai/offline/orchestrator.py` | Lazy read-only adapter over `app.ai.knowledge` |
| `ProductIntelligenceEngine` | `app/ai/offline/search_and_recs.py` | Typo-tolerant Levenshtein fuzzy ranking & product comparison |
| `InventoryIntelligenceEngine` | `app/ai/offline/orchestrator.py` | Low-stock/out-of-stock summarization & anomaly counts |
| `ShopIntelligenceEngine` | `app/ai/offline/orchestrator.py` | Approved shop discovery & comparison |
| `SellerIntelligenceEngine` | `app/ai/offline/orchestrator.py` | Approved-seller authorization boundary |
| `OrderIntelligenceEngine` | `app/ai/offline/orchestrator.py` | Ownership-scoped order tracking helper |
| `RecommendationEngine` | `app/ai/offline/search_and_recs.py` | Privacy-safe deterministic recommendations |
| `LocalKnowledgeEngine` | `app/ai/offline/search_and_recs.py` | Versioned (`2026-12-24.1`) EN/BN/Banglish FAQ; blocks untrusted policy overwrites |
| `SpeechIntelligenceEngine` | `app/ai/offline/capabilities.py` | Honest STT/TTS capability reporting + transcript normalization |
| `TranslationEngine` | `app/ai/offline/languages.py` | 56-language registry, script/RTL detection, BN/Banglish normalization, local phrasebook |
| `DocumentIntelligenceEngine` | `app/ai/offline/capabilities.py` | Bounded offline TXT/CSV/JSON analysis (512 KB, 500 CSV rows) |
| `WorkflowAutomationEngine` | `app/ai/offline/capabilities.py` | RBAC-checked workflow planner with SHA-256 idempotency keys (`uses_raw_sql=False`) |
| `HybridEscalationEngine` | `app/ai/offline/orchestrator.py` | Deterministic offline-vs-online escalation policy |

Supporting classes: `ReasoningEngine` (safe AST arithmetic/discount evaluator, zero `eval`), `LocalModelRegistry` (CPU-only metadata, zero auto-download, no filesystem paths), and `ResourceManager` (bounded concurrency semaphore).

---

## 3. Honest 56-Language Capability Matrix

All 56 requested priority languages are registered in both `app/ai/offline/languages.py` and `src/lib/offlineLanguageRegistry.ts`:

- **`verified_rules` (3 languages):** `bn` (Bengali + Banglish Latin normalization), `en` (English), `hi` (Hindi). Tested detection, normalization, intent rules, and marketplace responses.
- **`script_and_normalization` (24 languages):** `ur`, `ar`, `fa`, `he`, `ps` (all RTL-flagged), plus `zh`, `ja`, `ko`, `ru`, `th`, `ne`, `ta`, `te`, `mr`, `gu`, `pa`, `si`, `my`, `km`, `lo`, `am`, `el`, `uk`, `bg`, `sr`, `kk`. Verified Unicode script detection & RTL direction; native-quality generation requires optional local translation/LLM packs.
- **`registry_only` (29 languages):** `es`, `fr`, `de`, `pt`, `id`, `ms`, `tr`, `it`, `nl`, `vi`, `fil`, `sw`, `pl`, `ro`, `hu`, `cs`, `sk`, `hr`, `sv`, `no`, `da`, `fi`, `ga`, `ha`, `yo`, `uz`, `az` (metadata registered; disambiguation and native generation require optional local packs).

*No claim of native-quality fluency is made for untested languages.*

---

## 4. Speech, Document & Optional Model Reality

| Component | Status in Container | Runtime / License | Notes |
|---|---|---|---|
| Deterministic Offline Core | `built_in` | Python stdlib CPU (~32 MB) | Active with zero external deps |
| Browser Web Speech STT | `browser_native` | Browser Platform API | Dictation with transcript cleanup; falls back to text/voice tab |
| Browser SpeechSynthesis TTS | `browser_native` | Browser Platform API | Read-aloud, stop, repeat, auto-read, speed, 56-lang selector, barge-in stop |
| True full-duplex neural voice | `not_supported` | Requires optional local/server neural stack | Honestly reported as `true_full_duplex_supported: false` |
| `faster-whisper` / `whisper.cpp` (small, int8) | `optional_not_installed` | CPU int8 (~1 GB RAM), MIT | Manual owner provisioning required |
| Piper TTS (ONNX CPU voices) | `optional_not_installed` | ONNX CPU (~256 MB RAM), MIT | Manual owner provisioning required |
| Tesseract OCR (`ben+eng`) | `optional_not_installed` | CPU native (~256 MB RAM), Apache-2.0 | Manual owner provisioning required |
| Argos / NLLB-200 distilled | `optional_not_installed` | CPU int8 (~1.5 GB RAM), MIT / CC-BY-NC-4.0 | Verify NLLB license before commercial use |
| PDF / DOCX / image OCR / QR | `unsupported_offline` | Requires `pypdf`/`python-docx`/Tesseract | Honestly rejected with clear explanation |

Zero GPU requirement. Zero automatic model downloads.

---

## 5. Added / Enriched REST APIs

- `GET /api/v1/ai/capabilities` — additively enriched with `offline_ai`, `offline_languages_total`, `offline_models_registered`, `voice_first`, and `offline_capabilities`.
- `GET /api/v1/ai/offline/languages` — safe public metadata for all 56 languages.
- `GET /api/v1/ai/offline/models` — safe public metadata for registered local/browser/optional models (no local paths).
- `POST /api/v1/ai/offline/translate` — bounded JSON (`<=1000` chars) local EN/BN/Banglish translation with graceful fallback.
- `POST /api/v1/ai/offline/analyze-text` — bounded offline TXT/CSV/JSON analysis (`<=512 KB`, `<=500` CSV rows; rejects unsupported binary formats).
- `POST /api/v1/ai/conversations` — now accepts any valid code in `LANGUAGE_REGISTRY` plus `banglish`.
- `POST /api/v1/ai/chat` & `POST /api/v1/ai/chat/stream` — additive `rtl`, `language_tier`, `is_banglish`, `plan_steps`, `calculation`, `translation`, and `knowledge_docs` metadata.
- `GET /api/v1/ai/metrics` — remains strictly admin-only (`401`/`403`).

---

## 6. Security & Safety Controls

- No `eval()` or `new Function()` anywhere: Python uses safe AST arithmetic (`app/ai/offline/nlu.py`) with `Decimal`; TypeScript uses a recursive-descent parser (`src/lib/offlineLanguageRegistry.ts`).
- Prompt-injection patterns are blocked immediately offline without database or online AI escalation.
- Memory/preference stores reject credential-shaped keys (`password`, `secret`, `token`, `api_key`, `otp`, `pin`, `cvv`, `card`, `nid`, `bank`).
- `LocalKnowledgeEngine.add_untrusted_note` refuses to overwrite trusted system policies.
- `WorkflowAutomationEngine` enforces role allowlists, requires confirmation for writes, generates deterministic idempotency keys, and never emits raw SQL.
- `ResourceManager` enforces bounded concurrency and clean release.
- Client `/api/v1/ai/*` calls remain strictly inside `src/lib/unifiedAiApi.ts` (`direct_marketplace_paths_outside_adapters=0`).

---

## 7. Verification Evidence (2026-12-24)

| Check | Status | Result |
|---|---|---|
| `python3 -m py_compile` (offline pkg + orchestrator + routes + tests) | PASS | Exit 0 |
| `python3 -m unittest tests/test_hybrid_ai_core.py tests/test_offline_ai_platform.py -v` | PASS | 30/30 passed |
| `npm test` (incl. `src/lib/offlineLanguageRegistry.test.ts`) | PASS | 88/88 passed (6 suites) |
| `lint_applet` (`tsc --noEmit`) | PASS | Exit 0 |
| `compile_applet` (`tsc && vite build`) | PASS | Build succeeded |
| `python3 scripts/validate_repository_structure.py --fail-on-review` | PASS | `direct_marketplace_paths_outside_adapters=0` |
| `python3 scripts/check_secrets.py` | PASS | `confirmed_findings=0` |
| `pytest` / `flask` / `sqlalchemy` / `ruff` / PostgreSQL | BLOCKED | Not installed in container |
| Optional Whisper / Piper / Tesseract / NLLB weights | BLOCKED | Not installed in container |
| `.git` history scan | BLOCKED | `.git` absent |

---

## 8. Remaining Owner Actions

1. Run full Flask/PostgreSQL `pytest`, `ruff`, and live SSE integration tests in an environment with Python dependencies installed.
2. Optionally provision CPU-only `faster-whisper`, Piper TTS, Tesseract (`ben+eng`), or Argos/NLLB packs if server-side offline audio/OCR/50+-language neural translation is required (verify commercial licensing before deploying NLLB-200).
3. Test browser-native Web Speech dictation and `SpeechSynthesis` read-aloud across target browsers (Chrome/Edge/Safari/Android WebView) and RTL layouts (`ar`, `ur`, `fa`, `he`, `ps`).
