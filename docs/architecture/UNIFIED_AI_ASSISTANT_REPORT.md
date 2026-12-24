# NexHaat — Unified AI ChatGPT-Style Assistant Architecture & Certification Report

**Date:** 2026-12-24  
**Repository:** `shajeduzzamanenan992008inc/NexHaat`  
**Core Principle:** **ONE AI ASSISTANT — ONE CHAT INTERFACE — ALL EXISTING FUNCTIONS**  
**Truthful Verdict:** **`B`** (Codebase implementation, unit/static/build/security checks pass with zero local defects; external/runtime checks requiring Flask+pytest, live provider credentials, PostgreSQL migration runtime, and ClamAV remain `BLOCKED` / `NOT RUN`.)

---

## 1. Existing AI Ecosystem Audit & Preservation Manifest

Every pre-existing AI surface, tool, endpoint, and studio tab was preserved intact:

| Surface | Preserved Files / Routes | Authority Role |
|---|---|---|
| Flask Core AI | `app/ai/core/{context,guardrails,logging,memory,permissions,prompts,provider,router,tools}.py` | Authoritative server-side scope & tool enforcement |
| Customer Marketplace AI | `app/ai/marketplace_tools.py` (13 tools + EN/BN/Banglish/HI deterministic fallback) | Authoritative catalog, cart, order, policy, support info |
| Seller AI | `app/ai/seller_tools.py`, `app/ai/seller.py` (7 draft/read-only tools) | Seller-scoped drafts & insights |
| Admin AI | `app/ai/admin_tools.py` (8 read-only aggregate tools) | Admin analytics & spam-risk hints |
| Security AI | `app/ai/security_tools.py` (5 read-only tools, numeric Telegram ID allowlist) | Restricted security summary |
| Legacy Web/SSR Routes | `/ai/`, `POST /ai/{chat,voice-search,image-search,cart/proposal,cart/confirm}`, `GET /ai/review-summary/<slug>`, `GET/POST /ai/preferences`, `/seller/ai/*`, `/admin/ai/*` | Preserved untouched (including stateless `POST /ai/chat`) |
| Telegram Bots | `/telegram/customer`, `/telegram/security` | Preserved untouched |
| Express Auxiliary Gemini | `server.ts`, `serverAI.ts`, `serverVisualSearch.ts` (`/api/gemini/{chat,search-grounding,maps-grounding,transcribe,visual-search,generate-image,edit-image,generate-video,animate-image,generate-music}`, `/api/science/*`, WS `/live`) | Auxiliary only — never authoritative for identity, prices, stock, orders, or payments |
| React Studio Tabs | `Live Voice (3.8-Live)`, `Transcribe (3.5)`, `Visual & Omni Video`, `Music (Lyria)`, `Bioscience Lab` | Preserved inside the single unified assistant drawer |

---

## 2. Unified Architecture Added

### Flask Authoritative Backend
- **Multilingual Intent Engine (`/app/ai/core/intents.py`):** Pure-stdlib intent classifier for English, বাংলা (`bn`), Banglish (`banglish`), and Hindi (`hi`), with numeric/Bengali-digit/`k`-suffix/phrase budget extraction, `NH-*` order reference extraction, prompt-injection detection, role-scoped intent routing (`customer_ai`, `seller_ai`, `rider_ai`, `admin_ai`, `security_ai`), `requires_confirmation` flags, and follow-up suggestions.
- **Role Scoping Expansion (`/app/ai/core/{permissions,prompts,router,provider}.py`):** Added isolated `AI_SCOPE_RIDER` (`rider_ai`) scope and mapped `super_admin` → `admin_ai`.
- **Additive Data Models (`/app/models/ai.py`, `/app/models/__init__.py`):** Added `AIConversation`, `AIConversationMessage`, `AIUserMemory`, and `AIPendingAction` without altering existing `AIRequestWindow` or `AIPreferences`.
- **Additive Alembic Migration (`/migrations/versions/20261105_01_unified_ai_assistant.py`):** Revises `20261104_01`. Creates the 4 new tables and indexes idempotently with documented manual rollback steps in `downgrade()`. Static AST confirms `36` unique revisions and single head `20261105_01`.
- **Unified Orchestrator (`/app/ai/core/orchestrator.py`):**
  - Centralized `list_registered_tools(scope)` metadata registry.
  - SHA-256 hashed single-use `AIPendingAction` tokens (10-minute TTL, owner-isolated) for cart mutations and deduplicated `SupportConversation`/`SupportMessage` (`NH-SUP-XXXX`, 60-second window) creation.
  - Secret-blocking `sanitize_memory_entry(key, value)` preventing passwords, tokens, API keys, OTPs, and card-number-shaped entries from entering `AIUserMemory`.
  - Bounded history windowing (12 recent messages + rolling summary after 20 messages).
  - SSE generator (`stream_unified_chat`) emitting `status`, `meta`, `tool_call`, `tool_result`, `delta`, `products`, `confirmation_required`, `follow_ups`, `done`, and safe `error` events.
  - Redacted event logging via existing `log_ai_event`.
- **Versioned API Blueprint (`/app/api/routes/ai.py`, registered in `/app/api/__init__.py`):**
  - `GET /api/v1/ai/capabilities`
  - `GET /api/v1/ai/tools`
  - `GET / POST /api/v1/ai/conversations`
  - `GET / PATCH / DELETE /api/v1/ai/conversations/<id>`
  - `POST /api/v1/ai/chat`
  - `POST /api/v1/ai/chat/stream` (`text/event-stream`, `Cache-Control: no-cache`, `X-Accel-Buffering: no`)
  - `POST /api/v1/ai/messages/<id>/feedback`
  - `POST /api/v1/ai/actions/<token>/{confirm,cancel}`
  - `GET / POST / DELETE /api/v1/ai/memory`, `PATCH / DELETE /api/v1/ai/memory/<id>`

### Express Auxiliary Service Bridge
- **`/serverAI.ts`:** Added `redactSensitiveText`, `sanitizeAssistantReply`, and non-secret `getExpressAICapabilities(hasGeminiKey)` marked `authorityBoundary: 'auxiliary_only'`.
- **`/server.ts`:** Added `GET /api/gemini/capabilities` and applied `sanitizeAssistantReply` on `/api/gemini/chat` responses (including fallback model responses). All pre-existing `/api/gemini/*`, `/api/science/*`, and WS `/live` contracts remain unchanged.

### Unified ChatGPT-Style React Frontend
- **`/src/lib/unifiedAiEngine.ts`:** Pure TS engine (zero DOM/fetch) with multilingual intent & budget parsing, prompt-injection detection, secret redaction, memory validation, safe Markdown AST parser (blocking raw HTML and `javascript:`/`data:`/`vbscript:` URLs), attachment validation (images ≤5 MB, docs ≤4 MB, audio ≤8 MB), conversation search/archive/date-grouping/windowing, and chunked SSE parsing.
- **`/src/lib/unifiedAiApi.ts`:** Keeps 100% of `/api/v1/ai/*` path literals strictly inside `src/lib/` (passing `scripts/validate_repository_structure.py`), uses `getCsrfToken()` + `credentials: 'include'`, supports `AbortSignal`, SSE streaming, and bridges to auxiliary `/api/gemini/*` endpoints.
- **`/src/components/SafeMarkdown.tsx`:** Pure React AST renderer (zero `dangerouslySetInnerHTML`), copyable code blocks, accessible tables with `tabular-nums`, full light/dark styling.
- **`/src/components/UnifiedAiChat.tsx`:** Collapsible sidebar (New chat, search, Active/Archived filter, Today / Last 7 days / Earlier groups, inline rename/archive/delete, opt-in history & Memory manager), progressive streaming timeline, tool activity disclosure, product cards with View & Add to Cart, human-confirmation action cards, Copy/Feedback/Retry/follow-up chips, multiline `Enter`/`Shift+Enter` composer, attachment previews, voice dictation via `webSpeech.ts`, Web/Maps grounding toggles, model/guide selectors, Send/Stop controls, and transparent preview-mode fallback notice when live providers are disconnected.
- **`/src/components/AIAssistantDrawer.tsx` & `/src/components/AICopilotFAB.tsx`:** Unified drawer shell with expand/full-width toggle, `Escape` close handler, full `dark:*` pairings, zero decorative pulsing status dots/`animate-ping` halos, while preserving all 5 auxiliary studio tabs.

---

## 3. Security & Privacy Controls Verified
- Zero `dangerouslySetInnerHTML` in Markdown rendering; unsafe URL schemes stripped to plain text.
- Server-side secret redaction in both Flask (`guardrails.py`, `logging.py`) and Express (`serverAI.ts`) covering `api_key`, `password`, `token`, `Bearer`, `AIza...`, `sk-...`, `ghp_...`, and JWTs.
- Client-side memory validation + server-side `sanitize_memory_entry` block secrets, OTPs, passwords, and payment-card-shaped numbers.
- Privilege escalation via `?scope=admin_ai` or body `scope` is rejected by `resolve_effective_scope` (server derives scope from session user).
- Security AI remains strictly inaccessible from web chat (allowlisted Telegram Security Bot only).
- `POST /ai/chat` remains stateless; unified conversation history and memory are strictly opt-in and owner-isolated by `user_id`.
- Single-use SHA-256 hashed confirmation tokens expire in 10 minutes and re-validate authoritative DB state before mutating carts or creating support tickets.
- Automated secret scan (`scripts/check_secrets.py --scan-dist`): `confirmed_findings=0`, `allowlisted_hits=3` (unchanged).

---

## 4. Verification Evidence (2026-12-24)

| Check | Result | Notes |
|---|---|---|
| `compile_applet` (`tsc && vite build`) | **PASS** | Clean production bundle |
| `lint_applet` (`tsc --noEmit`) | **PASS** | Zero TypeScript errors |
| `npm run test:server` | **PASS (19/19)** | Includes new `tests-node/server-ai.test.ts` |
| `npm run test:adapters` | **PASS (51/51)** | All existing adapters green |
| `npm run test:unit` | **PASS (82/82)** | Includes new `src/lib/unifiedAiEngine.test.ts` (13 tests) |
| `python3 -m unittest` | **PASS (16/16)** | `test_check_secrets`, `test_validate_repository_structure`, new `test_unified_ai_intents` |
| `python3 scripts/check_secrets.py --scan-dist` | **PASS** | `confirmed_findings=0`, `allowlisted_hits=3` |
| `python3 scripts/validate_repository_structure.py --fail-on-review` | **PASS** | `direct_marketplace_paths_outside_adapters=0`, `missing_relative_import_targets=0` |
| `python3 -m compileall -q app migrations tests run.py wsgi.py scripts` | **PASS** | Clean Python 3.11 bytecode syntax |
| `python3 tests/test_apk_validator.py` | **PASS (9/9)** | Unchanged baseline |
| Alembic static AST check | **PASS** | `36` unique revisions, single head `['20261105_01']`, 0 missing parents |
| `sha256sum LICENSE` | **PASS** | `094bc641b323af27a31f86c48c20a9d745c9dfddc9fc0a0977518eb284033ea2` |
| `pytest tests/test_unified_ai.py` | **BLOCKED / NOT RUN** | `pytest`, `flask`, `sqlalchemy` absent in local container |
| `ruff check .` | **BLOCKED / NOT RUN** | `ruff` absent in local container |
| PostgreSQL migration runtime (`20261105_01`) | **BLOCKED / NOT RUN** | `psql` / `alembic` absent locally |
| Live Gemini / OpenAI-compatible provider calls | **BLOCKED / NOT RUN** | `GEMINI_API_KEY` / `AI_API_KEY` unset |
| ClamAV upload scanning & live external webhooks | **BLOCKED / NOT RUN** | External infra not provisioned here |
| Git history / CI status | **UNVERIFIABLE** | `.git` directory and `gh` absent |

---

## 5. Git & Deployment State
- **No commit, push, merge, tag, release, deployment, secret rotation, live Firebase claim mutation, or Firestore Rules deployment was performed.**
