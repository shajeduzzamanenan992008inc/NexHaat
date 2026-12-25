# Universal AI Brain Architecture — NexHaat

**Date:** 2026-12-25  
**Certification Verdict:** **B — Partially Verified** (Pure-stdlib Python Offline AI, Express Local Marketplace API, Frontend Offline-First Guards, and Fail-Closed Flask Proxy verified; full Flask + PostgreSQL + Local LLM runtime **BLOCKED** in current container).

## 1. Unified Offline-First Execution Pipeline

```text
User Input (Web / Mobile / Telegram / Voice)
  -> Session Auth & Role Scope Resolution (Flask authoritative; Express labeled non-authoritative)
  -> Prompt-Injection & Secret Guardrail (blocks override, exfiltration, raw SQL patterns)
  -> Multilingual NLU (EN / BN / Banglish / HI, Unicode/Bengali digits, budget, synonyms)
  -> Offline Capability Registry & RBAC Gate
  -> Deterministic Execution (Math/AST, Phrasebook, FAQ/Policy, Read-Only DB Adapter)
  -> Optional Fail-Closed Flask Authority Proxy (when FLASK_BACKEND_URL configured)
  -> Confidence & Freshness Tagging (live_database | local_store | verified_policy | unavailable)
  -> Optional Online AI Escalation (ONLY when allowed by user AND configured AND beyond offline)
  -> Unified Response Envelope + SSE Stream
```

## 2. 28-Domain Universal AI Brain Integration Matrix

| # | Domain | Existing Files / Entry Points | Authoritative Source | Auth / Permission | Offline / Deterministic | Local LLM | Online AI | Tests | Missing / Blocker | Verification Status |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Customer | `app/ai/offline/orchestrator.py`, `app/api/routes/ai.py`, `src/components/UnifiedAiChat.tsx` | Flask `/api/v1/ai` | Public / Customer | Ready (unit) | Unavailable | Optional | Python 8/8, Node 5/5 | Flask + PG E2E | PARTIALLY_VERIFIED |
| 2 | Product | `app/ai/knowledge.py`, `app/ai/offline/search_and_recs.py`, `serverOfflineAI.ts` | Flask PostgreSQL (`Product`, `ProductVariant`) | Public approved | Ready (adapter/local) | Unavailable | No (blocked) | Python + Node | Live PG query | PARTIALLY_VERIFIED |
| 3 | Search | `app/ai/offline/nlu.py`, `app/ai/offline/orchestrator.py`, `src/lib/unifiedAiEngine.ts` | Flask catalog | Public | Ready (EN/BN/Banglish) | Unavailable | No | Python + Node | Live PG full-text | VERIFIED_LOCAL |
| 4 | Recommendation | `app/ai/offline/search_and_recs.py` (`RecommendationEngine`) | Flask catalog + budget | Public / User | Ready (rules) | Unavailable | Optional | Unit partial | Live behavioral data | PARTIALLY_VERIFIED |
| 5 | Shopping | `app/api/routes/ai.py` (`/ai/shopping/preview`), `app/services/autonomous_shopping.py` | Flask backend | Authenticated customer | Confirmation gated | Unavailable | Optional | Backend-only | Flask runtime | BLOCKED_RUNTIME |
| 6 | Checkout | Flask checkout services, `app/api/routes/ai.py` | Flask PostgreSQL (`Decimal`) | Authenticated customer | Human confirmation req | No | No | Existing pytest | Not run (no pytest) | BLOCKED_RUNTIME |
| 7 | Seller | `app/ai/seller.py`, `app/ai/seller_tools.py`, `app/ai/offline/orchestrator.py` | Flask PostgreSQL | Approved seller only | RBAC verified (unit) | Unavailable | Optional | Python RBAC | Flask + PG E2E | PARTIALLY_VERIFIED |
| 8 | Inventory | `app/ai/marketplace_tools.py`, `app/ai/offline/orchestrator.py`, `serverOfflineAI.ts` | Flask PostgreSQL | Public avail / RBAC report | Ready (unit/local) | Unavailable | No | Python + Node | Live PG stock | PARTIALLY_VERIFIED |
| 9 | Pricing | `app/ai/offline/nlu.py` (`ReasoningEngine`), `app/ai/knowledge.py` | Flask PostgreSQL (`Decimal`) | Public read | Safe AST math/discount | No | No | Unit verified | Live PG discounts | PARTIALLY_VERIFIED |
| 10 | Promotion | `app/ai/knowledge.py`, `serverOfflineAI.ts` (`INITIAL_PROMOTIONS`) | Flask `PromotionCode` | Public active | Ready (adapter/local) | Unavailable | No | Python + Node | Express uses mock promo list | PARTIALLY_VERIFIED |
| 11 | Marketing | `app/ai/core/intelligence/` | Flask backend | Seller / Admin | Code present | Unavailable | Optional | Not verified | Runtime audit needed | NOT_VERIFIED |
| 12 | Review | `app/ai/knowledge.py`, `app/ai/core/intelligence/` | Flask PostgreSQL (`Review`) | Public read / Auth write | Code present | Unavailable | Optional | Not run | Flask + PG | BLOCKED_RUNTIME |
| 13 | Order | `app/ai/knowledge.py`, `app/api/routes/ai.py`, `serverOfflineAI.ts` | Flask PostgreSQL (`Order`, `OrderEvent`) | Owner / Admin only | Ownership verified (unit) | Unavailable | No | Python + Node | Live PG orders | PARTIALLY_VERIFIED |
| 14 | Delivery | `app/api/routes/ai.py` (`/ai/delivery/<order_number>`), `app/services/autonomous_shopping.py` | Flask PostgreSQL | Owner / Rider / Admin | Route present | Unavailable | No | Not run | Flask + PG | BLOCKED_RUNTIME |
| 15 | Rider | `app/ai/offline/nlu.py` (`rider_ai`), `src/lib/unifiedAiEngine.ts` | Flask backend | Rider / Admin | Guidance intent only | Unavailable | Optional | Client test | Assigned-delivery API | PARTIALLY_VERIFIED |
| 16 | Support | `app/api/routes/ai.py` (`/ai/support/handoff`, `/status/<id>`) | Flask PostgreSQL | Customer owner | Confirmation gated | Unavailable | Optional | Not run | Flask + PG | BLOCKED_RUNTIME |
| 17 | Admin | `app/ai/admin_tools.py`, `app/api/routes/ai.py` (`/ai/metrics`) | Flask PostgreSQL | Admin / Super Admin | RBAC verified (unit) | Unavailable | Optional | Python RBAC | Flask + PG | PARTIALLY_VERIFIED |
| 18 | Finance | Flask commerce & payout services | Flask PostgreSQL (`Decimal`) | Admin / Seller own | Read-only guard | No | No | Not run | Flask + PG | BLOCKED_RUNTIME |
| 19 | Fraud Detection | `app/ai/core/intelligence/` | Flask backend | Admin / Security | Code present | Unavailable | Optional | Not run | Flask + PG | NOT_VERIFIED |
| 20 | Payment Monitoring | `app/ai/security_tools.py`, Flask SSLCOMMERZ services | Flask PostgreSQL | Admin only | Never trusts redirects | No | No | Not run | Live provider | BLOCKED_EXTERNAL |
| 21 | Address | `app/api/routes/ai.py` (`/ai/address/draft`), `app/services/addresses.py` | Flask PostgreSQL | Authenticated owner | Confirmable draft | Unavailable | No | Not run | Flask + PG | BLOCKED_RUNTIME |
| 22 | Voice | `app/ai/offline/capabilities.py` (`SpeechIntelligenceEngine`), `src/components/UnifiedAiChat.tsx` | Browser Web Speech | Public client | Browser native STT/TTS | No Whisper/Piper | No | Client unit | Server offline STT/TTS | PARTIALLY_VERIFIED |
| 23 | Translation | `app/ai/offline/languages.py`, `src/lib/offlineLanguageRegistry.ts` | Local phrasebook | Public | Verified EN/BN/HI | No NLLB/Argos | Optional | Node + Python | 53+ non-core languages | PARTIALLY_VERIFIED |
| 24 | Notification | Flask notification/Telegram services | Flask backend | Owner | Existing service | No | No | Not run | External SMTP/Telegram | BLOCKED_EXTERNAL |
| 25 | Security | `app/ai/security_tools.py`, `app/ai/offline/nlu.py`, `app/ai/core/local_llm.py` | Flask + Express guards | Default-deny | Injection + secret redaction | No | Blocked on flag | Python + Node | Live pen-test | VERIFIED_LOCAL |
| 26 | Analytics | `app/api/routes/ai.py` (`/ai/metrics`), `app/ai/core/credit_guard.py` | Flask backend | Admin only | In-process counters | No | No | Not run | Flask runtime | PARTIALLY_VERIFIED |
| 27 | Automation | `app/ai/offline/capabilities.py` (`WorkflowAutomationEngine`) | Flask backend | Role-scoped | Idempotency + confirmation | Unavailable | No | Code present | E2E workflow tests | PARTIALLY_VERIFIED |
| 28 | Knowledge | `app/ai/offline/search_and_recs.py` (`LocalKnowledgeEngine`), `app/ai/knowledge.py` | Local KB + Flask DB | Public | Ready (EN/BN/Banglish) | Unavailable | No | Python + Node | Live PG `AppSetting` | PARTIALLY_VERIFIED |

## 3. Non-Negotiable Architecture Preservations

- Zero existing routes, Telegram bots (`app/telegram/`), AI Studio tabs, migrations (40 entries in `migrations/versions/`), or `LICENSE` files modified or deleted.
- Zero auto-downloading of GGUF/Whisper/Piper/NLLB models.
- Zero hardcoded credentials or `VITE_*` private secrets.
