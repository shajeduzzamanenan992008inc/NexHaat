# Archived Full Repository Audit Reports

Archived from `docs/architecture` during file consolidation.
Every original file is preserved below, unchanged, under its own heading.


---

## `FULL_REPOSITORY_AUDIT_REPORT.md`

# Full Repository Audit Report

**Date:** 2026-11-02
**Status:** PARTIAL

## Baseline and coverage

- Repository: `shajeduzzamanenan992008inc/NexHaat`
- Branch / HEAD: `main` / `326af005a2a5503ef6639e36a8ad9f0f10ddca14`
- Initial worktree: clean. The baseline read-only remote comparison observed the same `main` commit; no fetch or synchronization was performed.
- Tracked files: 8,689. Of these, 8,079 are under `node_modules/`; 23 are under `android/.gradle/`, 28 under `.playwright-mcp/`, and `android/local.properties` is tracked. The local properties value is intentionally not reproduced here.
- Syntax check: 162 tracked Python files parsed without syntax errors.
- Inspected areas include Flask/API and commerce paths, database/migration metadata, React/TypeScript and Express integration points, Firebase rules/client usage, Android configuration and API adapters, GitHub Actions, dependencies, project instructions, and operational documentation.
- A deduplicated count of individually reviewed source files was not recorded. Generated/vendor trees were not reviewed file by file. This is not a complete audit of every tracked file or every runtime path.
- The focused client/AI review also inspected `server.ts`, `serverSecurity.ts`, `src/components/AIAssistantDrawer.tsx`, `src/context/AppContext.tsx`, `src/lib/firebase.ts`, and `firestore.rules`.
- The template inventory found 69 Jinja templates. Six high-impact auth, checkout, payment-status, rider, seller-order, and admin-order templates were directly reviewed; the remaining templates were not individually inspected.

## Findings

| ID | Severity | Status | Evidence and impact | Root cause / disposition |
|---|---|---|---|---|
| AUD-API-001 | Low | PASS | Non-object JSON sent to API routes was not rejected centrally while routes read mapping fields. Regression coverage at `tests/test_api_foundation.py:72-77` sends arrays and scalar values to `/api/v1/auth/login` and expects the standard 422 envelope. | Fixed with the blueprint-level JSON-object guard at `app/api/__init__.py:30-39`; one regression test function added. |
| AUD-SEC-001 | High | PARTIAL | `.github/workflows/main_nexhaat.yml` allows `workflow_dispatch` and the deployment job obtains OIDC credentials and targets Production without a workflow-declared protected environment or source-level ref gate. An unreviewed-ref deployment depends on external OIDC trust and repository controls, which were not verified. | Requires owner/admin review of GitHub protections and Azure federated trust before a narrowly scoped workflow change. Not changed. |
| AUD-SEC-002 | Medium | PARTIAL | Delivery proof images are saved under the configured static upload directory (`app/config.py:200`, `app/routes/portals.py:148-181`, `app/security.py:411-412`). Flask's default static route is public; stored proof can include private delivery/location details. | Confirmed source-level exposure. A safe correction requires private storage, authorized retrieval, and treatment of existing files; not changed during this low-risk remediation. |
| AUD-SEC-003 | Medium | PARTIAL | `firestore.rules:51-54` allows unauthenticated reads and writes under `/test/{docId}`; the client reads `test/connection` (`src/lib/firebase.ts:59-63`). Deployed rules/data were not verified. | Test namespace is permissive in source. No rule change without emulator tests and deployed-rule verification. |
| AUD-SEC-004 | Medium | PARTIAL | `firestore.rules:35-40` permits an authenticated owner to create/update order documents without field/state limits; the client writes order amount/status/payment method (`src/context/AppContext.tsx:901-908`). | Risk is limited to the Firebase client data path unless it is treated as authoritative; no Firebase-to-Flask authority bridge was verified. |
| AUD-SEC-005 | Medium | PARTIAL | `src/lib/firebase.ts:37-53` logs user ID, email, provider details, document path, and error text to the browser console. | Excessive client-side diagnostic detail; deployed logging/collection behavior was not verified. |
| AUD-SEC-006 | High | PARTIAL | `server.ts:27-45` and AI route handlers at `157,255,297,369,409,476,553,602,667,774` have no visible caller authentication; in-memory IP rate/concurrency limits are in `serverSecurity.ts:55-83`. | High only if the service is internet-accessible. Ingress/deployment topology was not verified; provider cost abuse is a possible impact. |
| AUD-AI-001 | Medium | PARTIAL | `src/components/AIAssistantDrawer.tsx:150-163` handles the failure path but does not add successful response text to the chat; a separate simulated response exists at `src/context/AppContext.tsx:1110-1152`. | User-facing AI result flow appears disconnected; no UI/provider integration test was run and no change was made. |
| AUD-SUPPLY-001 | Informational | PARTIAL | `.github/workflows/main_nexhaat.yml:40-42` selects the repository root for artifact upload and excludes only `antenv/`; tracked generated/developer-specific paths include `node_modules/`, `android/.gradle/`, `.playwright-mcp/`, and `android/local.properties`. Exact deployed artifact contents were not inspected. | Prepare a reviewed untracking/artifact-scope plan; no tracked files or deployment workflow were altered. |

**Finding counts:** 0 Critical, 2 High, 5 Medium, 1 Low, and 1 Informational. High/Medium findings include source-confirmed risks whose deployed reachability or authority remains unverified. **Confirmed fixes:** 1. **Regression tests added:** 1 test function with 5 payload variants.

### Finding reproduction and disposition details

- **AUD-AI-001:** Source-level reproduction is to submit a prompt through `AIAssistantDrawer` and follow the success path at `src/components/AIAssistantDrawer.tsx:150-163`; the result is not appended there. The separate simulated response is at `src/context/AppContext.tsx:1110-1152`. No live provider request was made. Root cause is a missing UI success-state connection; impact is that the user may not see the returned answer. Not fixed because a mock-provider UI regression test and fallback compatibility review are needed.
- **AUD-SUPPLY-001:** Reproduction/evidence is the tracked-file inventory and root artifact path at `.github/workflows/main_nexhaat.yml:40-42`. The exact artifact contents were not inspected. Root cause is broad packaging scope and already-tracked generated/local files. Potential impact is oversized or unintended deployment contents. Not fixed; no artifact was generated or deployment configuration changed.

## Verification and limitations

The full Python suite passed before the API guard was added (305 tests) and after it (306 tests). The targeted API regression suite and changed-file lint also passed after the change. Repository structure validation and `git diff --check` passed after the code change.

Authenticated GitHub/Azure run logs and deployed configuration were unavailable. Android tests, YAML/actionlint validation, current online dependency advisories, and live provider configuration were not verified. See `FULL_REPOSITORY_BLOCKED_ITEMS.md`.

No commit, push, merge, deployment, restart, GitHub/Azure setting change, or production data mutation occurred.


---

## `FULL_REPOSITORY_BLOCKED_ITEMS.md`

# Full Repository Audit — Blocked Items

**Date:** 2026-11-02
**Status:** PARTIAL

| ID | Status | Missing access/evidence | Safe next action |
|---|---|---|---|
| BLK-001 | BLOCKED | Authenticated GitHub Actions logs, current CodeQL upload result, repository Code Scanning availability, and GitHub environment/branch protection settings were unavailable. | Repository administrator supplies sanitized run logs and confirms security/environment settings; do not change production workflow before review. |
| BLK-002 | BLOCKED | Azure Activity Log, App Service/SCM/OneDeploy records, federated credential details, and deployed artifact identity were not accessible. | Azure administrator supplies sanitized, time-correlated evidence. No restart/retry/deployment was performed. |
| BLK-003 | BLOCKED | Deployed Firebase rules and data were not verified; Firebase emulator/rules test tooling was unavailable. | Confirm the deployed rules and use an authorized test/emulator environment before changing the test namespace. |
| BLK-004 | NOT TESTED | Android unit tests/build were not run because isolated Gradle/cache/build outputs were not established and local Gradle state is tracked. | Establish a disposable output/cache location that preserves the developer's local SDK configuration, then run Android checks. |
| BLK-005 | NOT TESTED | YAML/actionlint validation was unavailable; no parser was installed. | Run an already-approved CI YAML validation job or use an available local validator; do not install tools solely for this audit. |
| BLK-006 | PARTIAL | `npm audit` used offline advisory data; no current online Python/npm vulnerability scan was performed. | Run approved dependency scanners in authorized CI with current advisory feeds. |
| BLK-007 | PARTIAL | The audit did not review all 8,689 tracked files individually; 8,079 are in `node_modules/`, and generated/vendor trees remain outside file-by-file review. Of 69 Jinja templates, 6 high-impact templates were inspected; the other 63 were not. Exact deduplicated source-file inspection count was not recorded. | Continue bounded subsystem batches if a complete per-file audit is required; review the remaining templates and source modules in separate batches, and retain source manifests and generated-file inventories as separate categories. |
| BLK-008 | BLOCKED | Delivery proof objects, public routing behavior in the deployed environment, and historical upload migration needs were not inspected. | Product/security owner approves a private-media migration design and test plan before any change. |
| BLK-009 | BLOCKED | Express service public ingress, upstream authentication, and provider billing/rate controls were not verified. | Confirm authorized ingress and authentication configuration before deciding whether route-level auth is required. |
| BLK-010 | NOT TESTED | Firebase rules, owner order-field restrictions, and client logging behavior were not exercised in an emulator/browser integration test. | Add authorized rules and client error-path tests before changing Firebase rules or diagnostic behavior. |
| BLK-011 | NOT TESTED | React AI assistant success-response rendering was not covered by a UI/provider test. | Verify the expected success behavior in a safe mock-provider test before modifying the component flow. |
| BLK-012 | PARTIAL | The database specialist review did not return a final report during this audit; only migration-head and selected schema/source checks are recorded. | Complete a bounded database/migration review before making schema or data changes. |
| BLK-013 | NOT TESTED | Android screen-by-screen/API parity review was not completed; Android build/unit tests were not run. | Complete Android source/API contract review and tests in an isolated build-output environment. |

No blocked item authorizes a production operation, secret access, workflow modification, file deletion/untracking, or Git history change.


---

## `FULL_REPOSITORY_REMEDIATION_LOG.md`

# Full Repository Remediation Log

**Date:** 2026-11-02
**Status:** PARTIAL

## Applied

### REM-001 — Reject non-object JSON at the API boundary

- **Finding:** `AUD-API-001` / `SEC-007`, Low severity.
- **Files:** `app/api/__init__.py`, `tests/test_api_foundation.py`.
- **Change:** Added a parent API blueprint `before_request` guard. If a JSON request decodes to a non-null value other than an object, the existing `ApiError` handling returns a controlled 422 validation envelope. Form-based requests remain unaffected.
- **Regression coverage:** One test function exercises empty and non-empty arrays, string, number, and boolean payloads through `/api/v1/auth/login`.
- **Verification:** Targeted API tests: 17 passed. Full Python suite: 306 passed in 731.80 seconds. Ruff on changed files: passed. Repository structure validation and `git diff --check`: passed; see `FULL_REPOSITORY_TEST_RESULTS.md`.

## Deferred / not changed

- **SEC-001:** Production deployment ref/environment restrictions require GitHub and Azure administrator evidence. No workflow or remote settings were changed.
- **SEC-002:** Delivery proof privacy remediation requires private storage, an authorization-checked retrieval contract, and an existing-file migration plan. No files or storage settings were changed.
- **SEC-003:** Firebase test-collection permissions were left unchanged pending deployed-rule evidence and emulator tests.
- **SEC-004 / SEC-005:** Firebase order-field rules and client diagnostic logging were left unchanged pending deployed-rule and logging-flow verification.
- **SEC-006:** Express AI route authentication was left unchanged pending verification of public ingress and upstream controls.
- **AUD-AI-001:** The React AI success-response path was left unchanged pending a mock-provider UI regression test and confirmation of intended fallback behavior.
- **AUD-SUPPLY-001:** Tracked vendor/generated/developer-local files and deployment artifact scope need a reviewed untracking and packaging plan. No files were removed or untracked.
- Dependency upgrades, Android changes, production changes, and workflow changes were not made.

## Git and production state

No files were staged. No commit, push, merge, deployment, restart, production data change, GitHub/Azure configuration change, or secret access occurred.


---

## `FULL_REPOSITORY_SECURITY_REPORT.md`

# Full Repository Security Report

**Date:** 2026-11-02
**Status:** PARTIAL

This report distinguishes source-confirmed issues from external configuration that could not be inspected. It is not a certification or a claim that every tracked file was security-reviewed.

## Findings

### SEC-001 — Production deployment ref/environment guard

- **Severity:** High
- **Confidence:** 8/10
- **Status:** PARTIAL; source configuration confirmed, effective remote exploitability not verified.
- **File / lines:** `.github/workflows/main_nexhaat.yml:11,50-75`
- **Evidence:** The workflow includes `workflow_dispatch`; the deployment job requests `id-token: write`, performs Azure OIDC login, and deploys to the Production slot. The job does not declare a protected GitHub environment or an explicit source-ref condition.
- **Reproduction steps:** Select a non-approved ref in the manual-dispatch UI and inspect whether the deployment job can authenticate and run. This was not attempted; effective behavior depends on external OIDC trust and repository controls.
- **Root cause:** Production deployment authorization is not visibly constrained in the workflow itself. Azure federated identity trust, repository rules, and environment settings could add controls but were not inspected.
- **Impact:** If external trust permits a manually selected non-approved ref, a workflow user with dispatch permission could cause unreviewed source to reach Production.
- **Fix:** None. Require repository/Azure administrators to verify current branch/ref restrictions, environment reviewers, and exact OIDC subject trust before authorizing a workflow change.
- **Regression test / verification:** No workflow change was made. GitHub run logs, repository environment configuration, and Azure federated credentials were unavailable. YAML validation was not run because no validator was installed.

### SEC-002 — Delivery proof images served from public static storage

- **Severity:** Medium
- **Confidence:** 9/10
- **Status:** PARTIAL; source exposure confirmed, live deployment behavior not independently exercised.
- **Files / lines:** `app/config.py:200`; `app/routes/portals.py:148-181`; `app/security.py:411-412`; Flask static setup in `app/__init__.py:22`.
- **Evidence:** Rider delivery proof images are written beneath the configured static upload directory and their names include the order identifier. The default Flask static route does not require the order owner or rider authorization.
- **Reproduction steps:** Source-level trace: upload a delivery proof through the rider flow, observe the stored filename/path, then request the corresponding static URL without an authenticated session. This trace was reviewed in source; no live upload or production URL was requested.
- **Root cause:** Sensitive proof-of-delivery media shares publicly served static storage instead of a private, authorization-checked delivery path.
- **Impact:** A person who can determine or guess an image URL may access proof that contains a recipient, home, or delivery details.
- **Fix:** None. A safe remediation requires private storage and an authenticated, order-authorized retrieval path, plus a migration/review plan for existing uploads. This is not a low-risk file-path-only change.
- **Regression test / verification:** No upload/storage behavior was changed. No live deployment or media object was accessed.

### SEC-003 — Public Firebase test collection

- **Severity:** Medium
- **Confidence:** 7/10
- **Status:** PARTIAL observation, not classified as a confirmed application vulnerability.
- **File / lines:** `firestore.rules:51-54`
- **Evidence:** The rules allow unauthenticated read/write under `/test/{docId}`. The reviewed React client reads a connection-probe document; no business-data consumer was found.
- **Reproduction steps:** In an authorized Firebase Emulator/rules test, attempt unauthenticated read and write operations beneath `/test/{docId}`. No emulator or deployed rules test was run.
- **Root cause / impact:** The rule is permissive for that test namespace. Impact depends on whether deployed rules match the source and whether the collection contains anything beyond the probe.
- **Fix:** None. Deployed Firebase rules and data were unavailable; changing rules without emulator/rules-test coverage could break an existing capability.
- **Regression test / verification:** Firebase emulator/rules tests were unavailable and not run.

### SEC-004 — Firebase order document integrity

- **Severity:** Medium
- **Confidence:** 8/10
- **Status:** PARTIAL; source rules and client writes confirmed, deployed authority not verified.
- **Files / lines:** `firestore.rules:35-40`; `src/context/AppContext.tsx:901-908`.
- **Evidence:** An authenticated owner can create/update their order document without field or state-transition restrictions; the client writes amount, status, and payment method.
- **Reproduction steps:** In an authorized Firebase Emulator/rules test, authenticate as the document owner and attempt to change protected financial/state fields. No emulator or deployed rules test was run.
- **Root cause:** Firestore owner-write rules do not constrain protected order fields or transitions.
- **Impact:** A client can tamper with its own Firebase order representation. The repository identifies Flask as the authoritative commerce backend; no evidence showed these writes can mutate Flask orders or payment status.
- **Fix:** None. Verify whether the deployed Firebase path is used for authoritative display or operations, then add a rules test and least-privilege field restrictions if compatible.
- **Regression test / verification:** Firebase emulator/rules tests and deployed integration checks were unavailable.

### SEC-005 — Client console contains user identifiers and provider diagnostics

- **Severity:** Medium
- **Confidence:** 8/10
- **Status:** PARTIAL; source confirmed, downstream collection not verified.
- **File / lines:** `src/lib/firebase.ts:37-53`.
- **Evidence:** Browser console error details include user ID, email, provider details, document path, and error text.
- **Reproduction steps:** Trigger a Firebase operation failure in an authorized local test and inspect browser console output. No live Firebase request was made.
- **Root cause:** Error logging includes user/provider context and document details in client diagnostics.
- **Impact:** Personal identifiers and implementation details may be exposed to anyone with access to the browser console or any downstream console collection tooling.
- **Fix:** None. Minimize diagnostic fields and avoid logging unnecessary personal data after reviewing support/debugging needs.
- **Regression test / verification:** No logging change or browser test was made; deployed console collection was not checked.

### SEC-006 — Paid AI routes have no visible caller authentication

- **Severity:** High if internet-accessible
- **Confidence:** 7/10
- **Status:** PARTIAL; route middleware inspected, public reachability unknown.
- **Files / lines:** `server.ts:27-45,157,255,297,369,409,476,553,602,667,774`; IP-based limits in `serverSecurity.ts:55-83`.
- **Evidence:** The reviewed Gemini-backed handlers have rate/concurrency controls but no visible authentication middleware. Those limits are in-memory and keyed by IP.
- **Reproduction steps:** In an authorized non-production environment, request a provider-backed route without credentials and inspect whether it reaches the provider. No live or provider call was made.
- **Root cause:** Caller authentication is not visible in the reviewed Express request path; reachability and any upstream gateway controls are unknown.
- **Impact:** If public, unauthenticated callers may consume paid provider quota or trigger resource use, subject to current IP limits.
- **Fix:** None. Verify ingress/auth configuration and service exposure before considering authentication changes.
- **Regression test / verification:** No provider-route integration test or deployed ingress check was run.

### SEC-007 — Malformed non-object API JSON

- **Severity:** Low
- **Confidence:** 9/10
- **Status:** PASS; locally fixed and regression-tested.
- **File / lines:** `app/api/__init__.py:30-39` (blueprint `before_request` guard); `tests/test_api_foundation.py:72-77` (non-object payload test).
- **Evidence:** Route handlers read fields from parsed request payloads. Arrays and scalar JSON values do not provide the mapping contract expected by these handlers.
- **Reproduction steps:** `POST /api/v1/auth/login` with a JSON array or scalar. The regression test now verifies the API returns a controlled 422 validation response for five non-object values; no pre-fix live request was made.
- **Root cause / impact:** No common API-boundary validation ensured the JSON root was an object, allowing malformed payloads to reach field access.
- **Fix:** A shared API guard returns the existing JSON 422 validation envelope for non-null JSON values that are not objects. Form-based routes are unaffected.
- **Regression test / verification:** One new test function covers empty/non-empty arrays, a string, a number, and a boolean. Targeted API tests and Ruff passed; the post-change full test result is in `FULL_REPOSITORY_TEST_RESULTS.md`.

## Security checks not verified

- GitHub Actions logs, repository Code Scanning availability, protected environments, branch protections, and Azure OIDC federated credentials.
- Deployed Firebase rules and Firestore contents.
- Online/current dependency advisories and a dedicated Python vulnerability scanner.
- Android build/test execution and YAML/actionlint validation.
- Production storage access controls and actual delivery proof objects.

No security setting, credential, production resource, or workflow was changed. No deployment or production test occurred.


---

## `FULL_REPOSITORY_TEST_RESULTS.md`

# Full Repository Test Results

**Date:** 2026-11-02
**Status:** PARTIAL

## Checks run

| Command / check | Result | Evidence / limits |
|---|---|---|
| `.venv\Scripts\python.exe -m pytest -q` (baseline, before API guard) | PASS | 305 passed in 583.57 seconds. |
| `.venv\Scripts\python.exe -m pytest -q tests\test_api_foundation.py` (after API guard) | PASS | 17 passed in 18.60 seconds. Includes the new non-object JSON regression test. |
| `.venv\Scripts\python.exe -m pytest -q` (after API guard) | PASS | 306 passed in 731.80 seconds. |
| `.venv\Scripts\python.exe -m ruff check .` (baseline) | PASS | Full repository lint completed before the API change. |
| `.venv\Scripts\python.exe -m ruff check app\api\__init__.py tests\test_api_foundation.py` | PASS | Changed Python files linted after the fix. |
| `npm test` | PASS | 8 Node tests passed, 0 failures. |
| `npm run lint` | PASS | TypeScript check (`tsc --noEmit`) passed. |
| `npm run build -- --outDir <unique temporary directory>` | PASS | Vite build passed; emitted large-chunk warnings. Temporary output was removed and existing `dist` was not overwritten. |
| `.venv\Scripts\python.exe -m pip check` | PASS | No broken requirements reported. |
| `.venv\Scripts\python.exe -m flask --app run.py db heads` | PASS | One Alembic head: `20261031_01`. |
| Python AST parse over tracked Python files | PASS | 162 files parsed; syntax validation only. |
| `npm ls --depth=0 --json` | PASS | Top-level dependency tree command exited successfully. |
| `npm audit --offline --omit=dev --json` | PARTIAL | No vulnerabilities in available offline advisory data; remote/current advisory status is not established. |
| `.venv\Scripts\python.exe scripts\validate_repository_structure.py --fail-on-review` | PASS | Final run passed; reported seven current worktree entries (two code/test files and five requested reports). |
| `git diff --check` | PASS | No whitespace errors after code change. |

## Not run

- Android Gradle unit tests/build: NOT TESTED. Tracked local Gradle/SDK state makes in-place test outputs a preservation concern; an isolated output/cache plan was not established.
- YAML parser or `actionlint`: NOT TESTED. No validator was installed; no tool was installed for this audit.
- Online dependency vulnerability scans: NOT TESTED. No authorized/current remote scan was available; offline npm data is not a substitute.
- Authenticated GitHub Actions/CodeQL and Azure log review: BLOCKED. GitHub CLI authentication was unavailable.
- Firebase emulator/rules tests and deployed-rule verification: NOT TESTED.
- Live payment, email, Azure, Firebase, or production health checks: NOT RUN.
