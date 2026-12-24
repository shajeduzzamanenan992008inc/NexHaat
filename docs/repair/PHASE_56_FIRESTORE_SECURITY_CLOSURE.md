# Phase 56 — Firestore Security Rules Closure

**Date:** 2026-12-23
**Status:** **HARDENED IN LOCAL SOURCE — NOT DEPLOYED** (Emulator test & deployment pending owner action)

## 1. Frontend & Schema Audit

- Inspected all Firestore call sites in `src/`:
  - `src/lib/firebase.ts:61` — startup `getDocFromServer(doc(db, 'test', 'connection'))` (hits default-deny catch-all; expected).
  - `src/context/AppContext.tsx:292-313` — reads `users/{user.uid}`, creates `{ userId, name, email, role: 'customer', isPrime: false, createdAt }`, and merge-updates `{ userId, name, email }`.
- Compared `firestore.rules` against `firebase-blueprint.json`:
  - Blueprint `User` requires `['userId', 'name', 'email', 'role']` and allows optional `isPrime`, `createdAt`.
  - `firestore.rules` already enforces `hasOnly(['userId', 'name', 'email', 'role', 'isPrime', 'createdAt'])` and string/bool length/type bounds.

## 2. Security Controls Verified in `firestore.rules`

- **Default-deny catch-all:** `match /{document=**} { allow read, write: if false; }`.
- **Verified admin identity:** `isAdmin()` requires `request.auth.token.email_verified == true` AND email match.
- **Profile ownership & escalation protection:** Only owner or admin may read `users/{userId}`; create forces `role == 'customer'` and `isPrime == false`; non-admin update cannot mutate `['role', 'isPrime', 'createdAt', 'userId']`; delete is admin-only.
- **Orders:** Read restricted to owner (`resource.data.userId == request.auth.uid`) or admin; create/update/delete denied (`false` — Flask is authoritative).
- **Reviews:** Public read; create/update/delete denied (`false` — Flask checks delivered purchases and moderates).

## 3. Hardening Applied (Local Only — NOT Deployed)

Added `request.resource.data.keys().hasAll(['userId', 'name', 'email', 'role'])` to `allow create` on `/users/{userId}` in `firestore.rules` so newly created profiles cannot omit blueprint-required fields, while keeping `allow update` compatible with any legacy documents.

## 4. Open Items & Owner Actions

- **Admin email verification (`OWNER ACTION REQUIRED`):** `firestore.rules:20` checks `'enan992008microsoft.mail@gmail.com'`. Do not alter without explicit owner confirmation of the canonical admin account.
- **Schema bound alignment (informational):** `firestore.rules` bounds `name <= 160`, `email <= 255`, and allows roles `super_admin` / `support` beyond blueprint `name <= 100`, `email <= 120`, and 4 roles; tighten only after confirming existing records.
- **Emulator testing:** **BLOCKED** (Firebase Emulator Suite not installed in this container).
- **Deployment:** **NOT PERFORMED** (rules deployment is disabled per Phase 51–60 protocol).
