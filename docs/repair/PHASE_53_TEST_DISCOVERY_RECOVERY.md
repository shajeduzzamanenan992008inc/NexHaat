# Phase 53 — CI Test Discovery and Test Execution Recovery

**Date:** 2026-12-23
**Status:** **FIXED** (all 20 Node test files now execute under `npm test` with zero duplicates)

## 1. Exact Discovered Node Test Files (20 total)

### `test:server` (1 file — 12 tests)
- `tests-node/server-security.test.ts`

### `test:adapters` (5 files — 51 tests)
- `tests-node/marketplace-api.test.mjs`
- `tests-node/portal-api-adapters.test.mjs`
- `tests-node/server-marketplace.test.ts`
- `tests-node/server-variant-validation.test.ts`
- `tests-node/variant-system.test.ts`

### `test:unit` (14 files — 69 tests)
- `src/lib/amazonFeatures.test.ts`
- `src/lib/authValidation.test.ts`
- `src/lib/currency.test.ts`
- `src/lib/i18n.test.ts`
- `src/lib/motionTokens.test.ts`
- `src/lib/orderFilters.test.ts`
- `src/lib/orderTracking.test.ts`
- `src/lib/priceAlerts.test.ts`
- `src/lib/priceIntelligence.test.ts`
- `src/lib/priceTrend.test.ts`
- `src/lib/searchAnalytics.test.ts`
- `src/lib/voiceSearchHistory.test.ts`
- `src/lib/webSpeech.test.ts`
- **`src/services/apkDownloadService.test.ts`** *(added in Phase 53 — previously omitted from `npm test`)*

## 2. Root Cause Fixed

Previously, `package.json` `"test:unit"` listed the 13 files in `src/lib/*.test.ts` and omitted `src/services/apkDownloadService.test.ts` (4 tests, 1 suite). As a result, `npm test` ran 19/20 files (128 tests) rather than all 20/20 files (132 tests).

## 3. Exact Change

Updated `package.json` line 15 (`scripts.test:unit`) to include `src/services/apkDownloadService.test.ts`. No test files were renamed, disabled, skipped, or duplicated.

## 4. Verification Results

- `node --import tsx --test src/services/apkDownloadService.test.ts`: **4 passed, 0 failed, 1 suite** (exit `0`)
- `npm run test:server`: **12 passed, 0 failed**
- `npm run test:adapters`: **51 passed, 0 failed**
- `npm run test:unit`: **69 passed, 0 failed, 1 suite**
- **Combined `npm test` total:** **132 passed, 0 failed, 0 skipped, 0 cancelled** across **20/20** Node test files.
- `npm run lint` (`tsc --noEmit`): **PASS**
- `npm run build` (`tsc && vite build`): **PASS**
