# Smart Address & AI Location System — Implementation Report

Date: 2026-12-24
Status: **B — Implemented, owner action required** for Google Maps credentials/billing.

## What was added (additive, no existing behavior removed)

| Area | File |
|---|---|
| Saved-address model | `app/models/user.py` (`CustomerSavedAddress`, new table `customer_saved_addresses`) |
| Migration | `migrations/versions/20261224_01_customer_saved_addresses.py` (revises `20261105_01`) |
| Address service | `app/services/addresses.py` |
| Address API | `app/api/routes/addresses.py` (registered in `app/api/__init__.py`) |
| AI address draft | `POST /api/v1/ai/address/draft` in `app/api/routes/ai.py` |
| Tests | `tests/test_addresses_api.py` |

The legacy single `addresses` profile row and `orders.address` snapshots are untouched, so
historical orders keep their original delivery address.

## API contract (all owner-scoped, session auth required)

- `GET /api/v1/addresses`
- `POST /api/v1/addresses`
- `GET /api/v1/addresses/{id}`
- `PATCH /api/v1/addresses/{id}`
- `DELETE /api/v1/addresses/{id}`
- `POST /api/v1/addresses/{id}/default`
- `POST /api/v1/addresses/validate`
- `POST /api/v1/addresses/geocode` (address or lat/lng)
- `POST /api/v1/addresses/parse` (natural-language extraction)

Every read/write filters by `user_id`; a cross-user request returns 404 without leaking existence.
Deleting the default address promotes the next address to default.

## Address parsing (Bangla / English / Banglish)

`parse_natural_address` extracts phone, label (Home/Work), division/district keywords and a
free-form address line. It never invents house numbers, roads, postal codes, or coordinates;
unknown components are returned as `None` and listed in `missing_fields`.

## AI + checkout integration

- `POST /api/v1/ai/address/draft` turns text/voice transcript into a validated draft. If required
  fields are missing it returns `requires_clarification` and does not save. When complete it creates
  a single-use `address_save` pending action that must be confirmed via
  `POST /api/v1/ai/actions/{token}/confirm`.
- `POST /api/v1/ai/shopping/preview` accepts `address_id` (saved address) and forwards the composed
  address into the authoritative checkout service on confirmation. With no address it returns
  `requires_address` instead of guessing a location.
- `POST /api/v1/addresses/validate` reports delivery eligibility from structured fields. It does not
  invent fees or ETAs; the marketplace's existing flat per-seller fee still applies at checkout.

## Google Maps configuration

- Server key env var: `GOOGLE_MAPS_SERVER_API_KEY` (never exposed to Vite/frontend).
- Geocoding/reverse-geocoding calls are bounded (`timeout=8`) and fail closed with
  `GEOCODING_UNAVAILABLE` (HTTP 503) when the key is missing or the provider errors, so manual entry
  always works.
- Frontend Maps JavaScript / Places widget is **not** wired in this slice; the server endpoints and
  manual/offline fallback are ready. An interactive map requires a restricted browser API key with
  HTTP-referrer and API restrictions (owner action).

## Privacy and security

- Ownership checks on every query; no public route exposes addresses.
- Coordinates are optional, validated in range, and must be paired.
- Geocode provider errors are generic; the API key is never logged or returned.
- Addresses are never sent to Online AI automatically; the AI path only returns the user their own
  draft and requires explicit confirmation before saving.

## Verification

- `tests/test_addresses_api.py` covers auth, CRUD, duplicate detection, label/coordinate/phone
  validation, cross-user isolation, default rotation, delivery-zone validation, Bangla/Banglish
  parsing, geocode fail-closed, and AI draft → clarification → confirm.
- Live Google Maps calls were **not** tested (no credentials provided).

## Owner actions required (B)

1. Provide a restricted server API key via `GOOGLE_MAPS_SERVER_API_KEY` to enable live geocoding.
2. Provide a restricted browser key (referrer + API restricted) to enable the interactive map/Places
   widget in the web UI.
3. Confirm Google Maps billing/quota is approved before enabling paid calls.
4. Run the migration on a disposable PostgreSQL database before production rollout
   (`flask --app run.py db upgrade`; single head expected `20261224_01`).

---

## 2026-12-24 — Ultimate 100-Feature Offline-First AI Slice (append-only)
### Addendum (2026-12-24) — Ultimate 100-Feature Integration

- Address API tests remain passing in the 32-test batch (`tests/test_addresses_api.py` with intelligence/autonomous/support).
- No changes to address schema or migration `20261224_01`.
- Google Maps picker/reverse geocoding/GPS remain unverified and blocked by owner credentials (`GEOCODING_UNAVAILABLE` fail-closed behavior preserved).
- Verdict for full prompt: **C — PARTIALLY COMPLETE** (address management/parsing/validation implemented and tested; Maps/GPS blocked).
