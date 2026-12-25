# AI Backend Authority Boundary — Flask vs. Express

**Date:** 2026-12-25

## 1. Canonical Authority Rules

| Runtime Surface | Authority Label | Production Authority | Allowed Role |
|---|---|---|---|
| **Flask / Python + PostgreSQL** (`/api/v1/ai/*`) | `flask_authoritative` | **YES** (`authoritative_for_production: true`) | Authoritative source of truth for identity, RBAC, catalog, pricing (`Decimal`), stock, orders, payments, returns, settlements, promotions, and audit logs. |
| **Express + `serverOfflineAI.ts` (proxy mode)** | `flask_authoritative_proxy` | **Proxy only** (delegates to Flask) | Triggered when `FLASK_BACKEND_URL` is configured. Forwards allowlisted AI routes with cookies + optional `X-NexHaat-Service-Token`, timeout (`8000ms`), `redirect: 'error'`. |
| **Express + `serverOfflineAI.ts` (proxy error)** | `flask_proxy_failed` | **Fail-closed (502/504)** | **NEVER** silently substitutes local Express in-memory data when Flask fails or times out. Returns safe structured error ID (`err_proxy_*`). |
| **Express + `serverOfflineAI.ts` (local dev preview)** | `express_local_in_memory` | **NO** (`authoritative_for_production: false`) | Development/preview fallback ONLY when `FLASK_BACKEND_URL` is unset. Explicitly labeled non-authoritative in diagnostics, capabilities, chat JSON, and SSE `meta`. |
| **Gemini Auxiliary AI** (server-side proxy) | `online_ai` | **NO** | Only called for non-marketplace / complex / explicitly permitted queries beyond offline deterministic coverage. |

## 2. Proxy Security Safeguards

- `normalizeFlaskOrigin()` accepts only valid `http:` or `https:` origins with no embedded credentials.
- Fixed allowlist of forwarded paths: `/api/v1/ai/capabilities`, `/api/v1/ai/offline/capabilities`, `/api/v1/ai/offline/diagnostics`, `/api/v1/ai/chat`, `/api/v1/ai/chat/stream`.
- No arbitrary URL forwarding; `redirect: 'error'` prevents redirect-based SSRF/host switching.
- Optional server-to-server `X-NexHaat-Service-Token` read solely from `process.env.FLASK_SERVICE_TOKEN` (never exposed to browser or `VITE_*`).
- Verified by automated test in `tests-node/server-offline-ai.test.ts`: when mock Flask returns HTTP 500, Express returns HTTP **502** with `data_source_authority: "flask_proxy_failed"` and `data: undefined`.

## 3. Environment Configuration

- `FLASK_BACKEND_URL` (server-side only): Base origin of the authoritative Flask backend (e.g. `https://api.example.com` or `http://127.0.0.1:5000`).
- `FLASK_SERVICE_TOKEN` (server-side only, optional): Shared internal service token sent as `X-NexHaat-Service-Token`.
