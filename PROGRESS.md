# Shaadi Seating Solver — Implementation Progress

**Team:** IV Bits
**Repository:** https://github.com/anantsaxena14/winter-hack
**Target AWS Region:** `ap-southeast-2` (Sydney)
**AWS Profile:** `komal`
**Deployment Target:** Shared AWS account `136725693644`
**Live Frontend URL:** `https://main.d1qb2aqi9nou91.amplifyapp.com`
**Live API Endpoint:** `https://1uknhaqgw4.execute-api.ap-southeast-2.amazonaws.com/dev`
---

## Overall Implementation Progress

`[███████████████████░] 97%` *(Expanded Scope: Phases 0–10D Core Platform [75%] + Phases A–G Feature Enhancements, Security & Live AWS Deployment [22%] complete · Phase 11 Documentation & Submission Pending [3%])*

- **Current Phase:** Phase G — Integration Testing, Security Checks and Deployment (Complete) -> Ready for Phase 11
- **Completed Phases:** Phase 0 (2%), Phase 1 (3%), Phase 2 (4%), Phase 3 (5%), Phase 4 (11%), Phase 5 (6%), Phase 6 (8%), Phase 7 (8%), Phase 8 (6%), Phase 9 (5%), Phase 10A (2%), Phase 10B (5%), Phase 10C (5%), Phase 10D (5%), Phase A (2%), Phase B (4%), Phase C (3%), Phase D (3%), Phase E (4%), Phase F (3%), Phase G (3%) — **Total Completed: 97%**
- **Pending Phases:** Phase 11 (3%)
- **Blocked Tasks:** None (Amazon SES account remains in `ap-southeast-2` Sandbox mode `200/day` for unverified recipient addresses)
- **Next Action:** Await user approval to execute **Phase 11 — Documentation and Hackathon Submission (3%)**

---

## Phase Checklists

### [x] Phase 0 — AWS Authentication and Environment Verification (3%)
- [x] Connect AWS account securely via `aws login --profile shaadi-project --region ap-southeast-2`
- [x] Verified CLI identity in the previous AWS environment using `AccountFullAccessRole`.
- [x] Verify AWS CLI (`2.44.2`), SAM CLI (`1.175.0`), Node (`v24.16.0`), npm (`11.13.0`), Python (`3.12.10`), Git, GitHub CLI (`2.97.0`)
- [x] Verify service availability in `ap-southeast-2` (CloudFormation, Lambda, Step Functions, DynamoDB, API Gateway v2, Cognito, Amplify, CloudWatch Logs, S3, ECR)
- [x] Document billing safeguards & temporary session note

### [x] Phase 1 — Architecture and Project Initialization (4%)
- [x] Finalize system architecture (`ARCHITECTURE.md`)
- [x] Document DynamoDB single-table schema and access patterns (`docs/dynamodb-design.md`)
- [x] Document REST API contracts (`docs/api-contracts.md`)
- [x] Create monorepo directory layout (`frontend/`, `backend/`, `solver/`, `infrastructure/`, `tests/`, `datasets/`, `scripts/`, `docs/`, `.github/workflows/`)
- [x] Configure Python `3.12` venv (`.venv`) with `ortools==9.12.4544`, `pydantic==2.14.4`, `boto3==1.45.2`, `pytest==8.4.2`
- [x] Configure frontend Vite + React + TypeScript + Tailwind CSS v4 + Motion + Lucide + TanStack Query + `@dnd-kit/core`
- [x] Configure `.gitignore`, `.env.example`, `pyproject.toml`, and `README.md`
- [x] Run baseline verification tests (`pytest` and `frontend` production build)

### [x] Phase 2 — UI/UX Foundation (6%)
- [x] Design tokens (warm ivory `#F7F6F0`, muted sage `#657C68`, charcoal green `#29352D`, semantic alerts in `tokens.css`)
- [x] Typography (`Newsreader` + `Plus Jakarta Sans`), responsive `AppShell` navigation, and hash routing
- [x] Reusable UI primitives (`Primitives.tsx`), layout-matched skeletons (`Skeletons.tsx`), `JobStageStepper.tsx`, and reduced-motion-safe Motion transitions
- [x] Representative page layouts for all 10 screens (`Auth`, `Events`, `Dashboard`, `Guests`, `Tables`, `Constraints`, `Planner`, `Results`, `History`, `Settings`)

### [x] Phase 3 — Data Modelling and Constraints (7%)
- [x] Define pure solver Pydantic models (`solver/models.py`) and backend domain models (`backend/models/domain.py`)
- [x] Implement DynamoDB PK/SK/GSI1 key builders, cursor encoding, and Decimal-safe serialization (`backend/repositories/dynamodb_keys.py`)
- [x] Implement server-side input validation & formula-safe CSV import/export (`backend/validators/input_validator.py`)
- [x] Implement relationship graph builder with cycle resolution, deduplication, and contradiction checks (`solver/preprocessing/relationship_graph.py`)
- [x] Define all 11 hard constraints (`solver/constraints/spec.py`) and normalized soft weights (`solver/objectives/weights.py`)
- [x] Generate reproducible synthetic datasets (`winter_wedding_400.json`, scaling 25–200, 4 infeasible fixtures, `sample_guests.csv`)
- [x] Add Phase 3 unit test suite (`tests/unit/test_phase3_models_and_validation.py`)
### [x] Phase 4 — Core Optimization Engine (15%)
- [x] Implement compatibility pre-pruning & mandatory group domain propagation (`solver/preprocessing/compatibility.py`)
- [x] Implement constraint-aware greedy baseline (`solver/preprocessing/greedy_baseline.py`)
- [x] Implement OR-Tools CP-SAT solver with unit grouping, all 11 hard constraints, compact $O(|F| \cdot |T|)$ family cohesion, weighted soft preferences, partial-plan mode, and warm-start hints (`solver/engine.py`)
- [x] Implement independent post-solve hard-constraint validator & disruption evaluator (`solver/diagnostics/verifier.py`)
- [x] Benchmark Greedy vs. CP-SAT (hinted vs. unhinted) across 25–400 guests (`tests/benchmarks/benchmark_solver.py`)
- [x] Add Phase 4 unit & 400-guest verification suite (`tests/unit/test_phase4_solver.py`)
### [x] Phase 5 — Edge Cases and Infeasibility Handling (8%)
- [x] Implement deterministic preliminary feasibility checks (`solver/diagnostics/feasibility.py`)
- [x] Implement CP-SAT assumption-based conflict localization (`solver/diagnostics/conflict_analyzer.py`)
- [x] Wire preliminary checks, assumption explanations, partial-mode unassigned reasons, and timeout disclaimers into `solver/engine.py`
- [x] Document and test edge-case matrix (`docs/edge-case-matrix.md`, `tests/edge_cases/test_edge_case_matrix.py`)
### [x] Phase 6 — AWS Backend and Orchestration (10%)
- [x] Verify Python 3.12 Linux `manylinux_2_27_x86_64` wheel size for `ortools==9.12.4544` + `pydantic==2.14.4` (`210.16 MB` unzipped < `250 MB` Lambda limit)
- [x] Implement PII-safe CloudWatch JSON logger, restricted CORS, error envelopes, and bounded backoff (`backend/services/observability.py`)
- [x] Implement DynamoDB + S3 overflow repository & parity in-memory store (`backend/repositories/dynamodb_repo.py`)
- [x] Implement event/guest/table/constraint CRUD, CSV import/export, and manual move validation (`backend/services/event_service.py`)
- [x] Implement async optimization lifecycle with idempotency keys and stale `event_version` protection (`backend/services/optimization_service.py`)
- [x] Implement API Gateway HTTP API Lambda handler & Step Functions task handler (`backend/handlers/api_handler.py`, `backend/handlers/workflow_handler.py`)
- [x] Author Step Functions ASL (`infrastructure/workflows/optimization_workflow.asl.json`) and SAM template (`infrastructure/template.yaml`) passing `sam validate --lint`
- [x] Add Phase 6 integration tests (`tests/integration/test_phase6_backend_and_workflow.py`)
### [x] Phase 7 — Frontend and Interactive Seating Planner (10%)
- [x] Add local full-stack HTTP server wrapping real backend handlers & async CP-SAT execution (`scripts/local_api.py`) plus partial-merge `PATCH` support
- [x] Implement typed API client, Cognito/local auth adapter, and TanStack Query polling hooks (`frontend/src/services/api.ts`, `auth.ts`, `hooks/useSeatingApi.ts`)
- [x] Connect all 10 pages to live backend APIs (`Auth`, `Events`, `Dashboard`, `Guests`, `Tables`, `Constraints`, `Planner`, `Results`, `History`, `Settings`)
- [x] Implement accessible `@dnd-kit/core` drag-and-drop venue planner with zoom, table repositioning, seat locks, plan diffs, and backend move validation (`frontend/src/pages/PlannerPage.tsx`)
- [x] Add Phase 7 HTTP end-to-end integration tests (`tests/integration/test_phase7_local_api_and_frontend.py`)
### [x] Phase 8 — Dynamic RSVP and Incremental Optimization (8%)
- [x] Implement 3-tier localized incremental reoptimization (`TIER_1_LOCALIZED` -> `TIER_2_NEIGHBORHOOD` -> `TIER_3_FULL_FALLBACK`) in `solver/incremental/reoptimizer.py`
- [x] Add reoptimization stability priority (`stability_multiplier=4`) and merged previous+greedy hints in `solver/engine.py`
- [x] Wire `solve_incremental` into `OptimizationService` and surface `satisfaction_before`, `reoptimization_tier`, and `change_summary` in `ResultsPage.tsx` & `HistoryPage.tsx`
- [x] Benchmark Full vs. Incremental on 400-guest late RSVP & capacity-cut scenarios (`tests/benchmarks/benchmark_incremental.py`)
- [x] Add Phase 8 unit & rollback integration tests (`tests/unit/test_phase8_incremental.py`)
### [x] Phase 9 — Security, Reliability and Performance Testing (6%)
- [x] Add `threading.RLock` thread safety to `InMemoryEventStore` and `cp_model.LinearExpr.weighted_sum` bottleneck optimization in `solver/engine.py`
- [x] Cap incremental Tier 1/2 time budgets cleanly in `solver/incremental/reoptimizer.py`
- [x] Run authorization, restricted CORS, concurrency race (6-thread optimistic lock & idempotency), and `botocore.stub.Stubber` DynamoDB tests (`tests/integration/test_phase9_security_and_concurrency.py`)
- [x] Run static security & frontend accessibility checks (`tests/unit/test_phase9_accessibility_and_security.py`), `pip check`, and `npm audit`
- [x] Benchmark 25–800 guest scalability (`wedding_800.json`: `800/800` seated with `0` violations in `22.66s` at 20s limit) & update `docs/edge-case-matrix.md`
### [x] Phase 10A — Architecture Docs, Firebase Project & Amazon SES Setup (3%)
- [x] Update `ARCHITECTURE.md`, `PROGRESS.md`, `docs/api-contracts.md`, `docs/dynamodb-design.md`, `docs/edge-case-matrix.md`, `docs/aws-deployment.md`, and `.env.example` for Firebase Auth + Amazon SES + Secrets Manager (replacing Cognito)
- [x] Verify Amazon SES account status in `ap-southeast-2` (`SendingEnabled: true`, `ProductionAccessEnabled: false`, Sandbox 200/day) and Secrets Manager access
- [x] Register verified sender identity `anantsaxena860@gmail.com` in SES (`VerificationStatus: PENDING` — email verification dispatched to inbox)
- [x] User clicks SES verification email link & provides Firebase Web config + stores Firebase Admin SDK JSON in Secrets Manager (`shaadi-seating/firebase-admin-dev`)
### [x] Phase 10B — SES Email Templates, Reliability Layer & Firebase Admin Backend (6%)
- [x] Implement 8 responsive ivory/sage HTML + plain-text email templates with `html.escape` XSS safety (`backend/services/email_templates.py`)
- [x] Implement Boto3 SESv2 `EmailService` with idempotency, rate limiting, bounded retries, and non-blocking failures (`backend/services/email_service.py`)
- [x] Implement `FirebaseAuthService` with lazy AWS Secrets Manager loading and Firebase Admin ID token + reset-link generation (`backend/services/firebase_auth.py`)
- [x] Add HTTP API v2 Lambda JWT Authorizer (`backend/handlers/authorizer_handler.py`) and DynamoDB organizer/email/rate-limit persistence (`backend/repositories/dynamodb_repo.py`)
- [x] Implement `/auth/me`, `/auth/onboarding/complete` (`ONBOARDING_REQUIRED` backend gate), enumeration-safe `/auth/forgot-password`, `/auth/password-changed-notify`, `/invitations/send`, and `/plans/{v}/confirm-email` (`backend/handlers/api_handler.py`, `backend/services/optimization_service.py`)
- [x] Replace Cognito in `infrastructure/template.yaml` with `FirebaseJwtAuthorizer` + Secrets Manager + SES permissions (`sam validate --lint` passed)
- [x] Add and pass Phase 10B unit/integration tests (`tests/unit/test_phase10b_auth_and_email.py`: `60 passed in 7.27s`)
### [x] Phase 10C — Frontend Firebase Auth, Onboarding & Password Recovery UI (6%)
- [x] Install modular `firebase` Web SDK (`0` npm vulnerabilities)
- [x] Implement Firebase Auth service (`frontend/src/services/auth.ts`) supporting Google Sign-In (`signInWithPopup` + redirect fallback), Email/Password login, `linkWithCredential` onboarding on single UID, `browserLocalPersistence` / `browserSessionPersistence`, `onIdTokenChanged` auto-refresh, and custom `oobCode` password reset
- [x] Update API client (`frontend/src/services/api.ts`) for automatic fresh Firebase ID token injection + SES invitation/confirmation methods
- [x] Build all 7 calm ivory/sage auth screens (`AuthPage.tsx`): Login, Google-only Register, First-Time Create Password with live strength checklist, Forgot Password, Reset Password (with Skeleton verification + expired/used link handling), Password Reset Successful, and Error States
- [x] Enforce onboarding-required route protection in `App.tsx` and update `AppShell.tsx` Firebase status badge
- [x] Pass `npm run typecheck`, `npm run build` (`2068` modules), `npm audit` (`0` vulnerabilities), and `pytest` (`61 passed in 8.85s`)
### [x] Phase 10D — Local Verification, AWS Redeployment & Live E2E Validation (5%)
- [x] Run local full-stack E2E browser verification (`http://127.0.0.1:5173/` -> `local_api.py`, 400-guest CP-SAT solve `0` violations, Firebase Auth UI checks, `0` console/network errors)
- [x] Configure Firebase project `btms-88ec2` (Google + Email/Password enabled, `main.d1qb2aqi9nou91.amplifyapp.com`, `localhost`, `127.0.0.1` authorized), store Admin SDK key in Secrets Manager (`shaadi-seating/firebase-admin-dev-iClOyb`), and verify SES sender `anantsaxena860@gmail.com` (`Status: SUCCESS`)
- [x] Verify live Secrets Manager + Amazon SES email send (`ACCEPTED_BY_SES`, `010801a2853366b0-...`)
- [x] Fix API Gateway Lambda Authorizer invoke permission (`FirebaseAuthorizerInvokePermission`) & DynamoDB `begins_with(#s, :fail)` syntax, then deploy SAM (`shaadi-seating-dev`) and Amplify (`jobId: 4`, `SUCCEED`)
- [x] Execute live AWS E2E validation (`GET /health 200`, `401` unauth, `/auth/forgot-password 200`, password-only `403 ONBOARDING_REQUIRED`, Google onboarding `200`, Step Functions CP-SAT `OPTIMAL` `0` violations, live Lambda -> SES `ACCEPTED_BY_SES`, CloudWatch log streams verified)
- [x] Pass full `pytest` suite (`61 passed in 17.25s`) and `tsc --noEmit` (`0` errors) and push cleanly to GitHub `origin/main`

### [x] Phase A — Dashboard Empty State and UI Cleanup (2%)
- [x] Distinguish Loading, Empty, Success, and Error (with retry) states on `DashboardPage`
- [x] Build calm personalized welcome screen for users with zero events (`Create Your First Event` CTA + 4-step workflow guide)
- [x] Remove the header `Skeletons` toggle button (`AppShell.tsx`) and `showSkeletons` demo state (`App.tsx` + pages)
- [x] Ensure async buttons use inline spinner, contextual text, disabled state, and duplicate-click guards (`Primitives.tsx` `Button`)

### [x] Phase B — Guest Attributes, Family Representatives and Validation (4%)
- [x] Add `invite_individually` and `is_family_representative` (plus normalized `email` syntax & formula validation) to `Guest` (`solver/models.py`), DynamoDB serialization, and CSV import/export
- [x] Implement email validation rules (`evaluate_guest_email_requirement`, `evaluate_event_invitation_readiness`) covering single guests, single-member families, `invite_individually`, multi-member family representatives, shared-email duplicate warnings, and draft vs dispatch-blocking gates
- [x] Add `GET /events/{id}/guests/readiness`, `PATCH /events/{id}/families/{fam}/representative`, and unified Add/Edit Guest modal + Family Representatives panel in `GuestsPage` (`frontend/src/pages/GuestsPage.tsx`)

### [x] Phase C — Finalized Seating Plan Lifecycle and Deletion (3%)
- [x] Add deterministic seating-input fingerprint tracking (`compute_seating_input_fingerprint`) so non-seating edits (emails, invite flags, notes, event title) never invalidate finalized seating
- [x] Lock `Generate Seating Plan` on frontend (`AppShell`, `DashboardPage`) and reject redundant `POST /events/{id}/optimize` on backend (`409 Conflict`) when finalized plan matches current seating inputs
- [x] Surface configuration-changed notification + incremental `Update / Reoptimize Seating` action while keeping finalized plan active until replacement is approved
- [x] Implement soft-delete / archival (`DELETE /events/{id}/plans/latest`) from `EventsPage` with confirmation modal, sent-invitation warning, preserved guests/venue/constraints/audit/invitation history, and restored `Generate Seating Plan` CTA

### [x] Phase D — Invitation Templates and Preview (3%)
- [x] Build responsive HTML + plain-text Default Wedding Invitation (`wedding_invitation_full`) populated dynamically from finalized seating without leaking sensitive solver/medical/conflict metadata or unimplemented seat numbers
- [x] Scope `ArtifactsBucket` 7-day lifecycle expiration strictly to `Prefix: snapshots/` in `infrastructure/template.yaml` and add S3/in-memory custom template upload, magic-byte validation (`PNG`, `JPG/JPEG`, `PDF`), preview, replace, remove, and restore default
- [x] Add MIME `Raw` attachment/inline card dispatch to `EmailService` and build `InvitationsPage` template studio, recipient-selectable HTML/plain-text preview (with draft warning), and SES test-email send without touching `seating_fingerprint`

### [x] Phase E — Amazon SES Invitation Dispatch and Tracking (4%)
- [x] Resolve individual vs combined family invitation recipients without duplicate sends (displaying per-member tables/zones when split) and expose inline family representative switching in `InvitationsPage`
- [x] Enforce finalized-plan, readiness, demo-account protection, and explicit confirmation gates (`confirm_dispatch=true`) before sending via Amazon SES (with MIME attachment/inline card support)
- [x] Persist versioned `InvitationRecord` history (`INVITE#<plan_version>#<target_key>`) in DynamoDB, compute 7-metric stats (explicitly separating `accepted_by_ses` from `confirmed_deliveries`), deduplicate repeat sends, support `RETRY_FAILED`, and detect/update only affected recipients (`AFFECTED_ONLY`) after seating changes

### [x] Phase F — Demo Account and Sample Event Seeding (3%)
- [x] Create idempotent admin seed/reset service (`backend/services/demo_seed.py`) and CLI (`scripts/seed_demo.py`) provisioning dedicated Firebase + DynamoDB demo organizer + isolated `A Winter Wedding` (`420` guests / `42` tables, mixed individual/family invites, pre-generated CP-SAT draft Plan v1, reproducible pending family `FAM-LATE-01`)
- [x] Enforce strict tenant isolation (`ForbiddenError`), `is_demo` live SES dispatch block, zero hardcoded credentials in repo/frontend, and full unit tests (`test_phase_f_demo_seed.py`: `74 passed in 10.94s`)
- [x] Run `scripts/seed_demo.py --mode aws --profile komal` against live AWS once `aws login --profile komal --region ap-southeast-2` session is refreshed (`judge.demo@shaadiseating.example`, UID `demo-judge-winter-wedding`, Event `evt-demo-winter-wedding`, `420` guests, `42` tables, draft Plan v1 `400` seated at `75.45%`)

### [x] Phase G — Integration Testing, Security Checks and Deployment (3%)
- [x] Execute all 25 required Section 11 enhancement test scenarios across frontend, backend, solver, and SES stubs (`tests/integration/test_phase_g_verification_matrix.py` + `tests/unit/test_phase_[a-f]*.py`)
- [x] Run `pytest` (`76 passed in 13.67s`), `npm run typecheck && npm run build` (`0` errors, `2070` modules), `npm audit` (`0` vulnerabilities), `pip check` (`0` broken reqs), and `sam validate --lint` (Valid)
- [x] Patch `infrastructure/template.yaml` IAM policies (`ses:SendRawEmail` on `ApiFunctionRole` and `WorkflowPersistFunctionRole`) so SESv2 MIME attachment emails succeed in live AWS, deploy `shaadi-seating-dev` (`UPDATE_COMPLETE`, `SES_SENDER_NAME="Shaadi Seating Solver"`), deploy Amplify frontend (`jobId: 7`, `SUCCEED`, verified live in browser with `0` console errors and `A Winter Wedding` dashboard loaded), verify live E2E (`verify_aws_firebase_e2e.py` Steps 1–11 incl. live `S3 -> SES ACCEPTED_BY_SES`), and verify seeded judge demo API responses

### [ ] Phase 11 — Documentation and Hackathon Submission (3%)

---

## Testing Results

| Phase | Check | Command | Result |
| --- | --- | --- | --- |
| Phase 1 | Python structure & CP-SAT smoke tests | `.\.venv\Scripts\pytest.exe -v` | **3 passed in 1.00s** |
| Phase 1 | Frontend TypeScript & Vite build | `npm run build` (`tsc -b && vite build`) | **Passed** (27 modules, built in 493ms, 0 npm audit vulnerabilities) |
| Phase 2 | Frontend TypeScript typecheck | `npm run typecheck` (`tsc --noEmit`) | **Passed** (0 errors) |
| Phase 2 | Frontend UI foundation production build | `npm run build` (`tsc -b && vite build`) | **Passed** (2050 modules, built in 2.44s) |
| Phase 2 | UI foundation & Phase 1 test suite | `.\.venv\Scripts\pytest.exe -v` | **6 passed in 0.90s** |
| Phase 3 | Data models, DynamoDB keys, validation, graph & datasets | `.\.venv\Scripts\pytest.exe -v` | **13 passed in 1.54s** |
| Phase 4 | Solver benchmarks (25–400 guests, greedy vs CP-SAT) | `.\.venv\Scripts\python.exe tests/benchmarks/benchmark_solver.py` | **400/400 seated, 0 violations** (`10.45s`, `12.70 MB` peak; greedy hint boosted 400-guest satisfaction `37.81% -> 57.14%`) |
| Phase 4 | Full test suite (Phases 1–4) | `.\.venv\Scripts\pytest.exe -v` | **19 passed in 11.49s** |
| Phase 5 | Full test suite + edge-case matrix | `.\.venv\Scripts\pytest.exe -v` | **25 passed in 16.57s** |
| Phase 6 | SAM template lint validation | `sam validate --lint --template-file infrastructure/template.yaml` | **Passed** (`LINT_EXIT=0`, valid SAM template) |
| Phase 6 | Full test suite + backend/workflow integration | `.\.venv\Scripts\pytest.exe -v` | **29 passed in 16.83s** |
| Phase 7 | Frontend TypeScript & Vite production build | `npm run typecheck && npm run build` | **Passed** (`0` TS errors, `2056` modules, `2.80s`) |
| Phase 7 | Full test suite + HTTP local API E2E tests | `.\.venv\Scripts\pytest.exe -v` | **31 passed in 13.71s** |
| Phase 8 | 400-guest Full vs. Incremental benchmark | `.\.venv\Scripts\python.exe tests/benchmarks/benchmark_incremental.py` | **Late family (+5 / -2): `99.75%` preserved (1 moved) in `10.01s`; Capacity cut + warmth: `98.00%` preserved (8 moved); `0` violations** |
| Phase 8 | Frontend build + Full test suite (Phases 1–8) | `npm run build` & `.\.venv\Scripts\pytest.exe -v` | **Frontend built (`3.01s`); 35 passed in 14.92s** |
| Phase 9 | Dependency security audits | `pip check` & `npm audit` | **0 broken Python reqs; 0 npm vulnerabilities** |
| Phase 9 | Scalability benchmark (25–800 guests) | `tests/benchmarks/benchmark_solver.py` + 20s 800-guest check | **400/400 `69.31%` (`10.48s`, `13.1 MB`); 800/800 `66.1%` (`22.66s`, `0` violations)** |
| Phase 9 | Full test suite (unit, integration, edge cases, security, concurrency) | `.\.venv\Scripts\pytest.exe -v` | **40 passed in 14.32s** |
| Phase 10 (Legacy Cognito Baseline) | Live AWS E2E (`Cognito -> API GW -> SFN -> CP-SAT -> DynamoDB`) | `verify_aws_e2e.py` (profile `komal`, `ap-southeast-2`) | **Passed (`GET /health 200`, `401` unauth, Plan v1 `OPTIMAL`, Plan v2 `FEASIBLE` `100.0%` preserved, CloudWatch streams verified)** |
| Phase 10 (Legacy Cognito Baseline) | Full test suite + Amplify `jobId: 2` browser check | `.\.venv\Scripts\pytest.exe -v` & Amplify reload | **57 passed in 6.91s; Amplify `200 OK`, zero console errors** |
| Phase 10A | SES `ap-southeast-2` & Secrets Manager setup | `aws sesv2 create-email-identity` & `get-account` | **Sender `anantsaxena860@gmail.com` registered (`PENDING` verification); Sandbox `200/day` confirmed** |
| Phase 10B | Full Python suite (incl. 8 email templates, SES Stubber, Firebase auth guard) + `pip check` + `sam validate --lint` | `.\.venv\Scripts\pytest.exe -v` | **60 passed in 7.27s; `pip check` clean; valid SAM template** |
| Phase 10C | Frontend TypeScript, Vite build, `npm audit`, and full `pytest` suite | `npm run typecheck && npm run build && npm audit` & `.\.venv\Scripts\pytest.exe -v` | **0 TS errors; 2068 modules (`4.81s`); 0 npm vulnerabilities; 61 passed in 8.85s** |
| Phase 10D | Local browser E2E (`127.0.0.1:5173`) + Live AWS E2E (`Firebase -> API GW -> Authorizer -> Secrets Manager -> SFN -> DynamoDB -> SES`) + final `pytest` | `verify_aws_firebase_e2e.py` & `.\.venv\Scripts\pytest.exe -v` | **Live AWS `OPTIMAL` `0` violations, `403 ONBOARDING_REQUIRED` verified, SES `ACCEPTED_BY_SES` verified, `61 passed in 17.25s`** |
| Phase A | Frontend `typecheck` + `build` & full `pytest` suite (incl. Dashboard state & cleanup tests) | `npm run typecheck && npm run build` & `.\.venv\Scripts\pytest.exe -v` | **0 TS errors; 2068 modules (`3.66s`); 64 passed in 12.44s** |
| Phase B | Frontend `typecheck` + `build` & full `pytest` suite (incl. email/family readiness & CSV tests) | `npm run typecheck && npm run build` & `.\.venv\Scripts\pytest.exe -v` | **0 TS errors; 2069 modules (`3.23s`); 67 passed in 8.71s** |
| Phase C | Frontend `typecheck` + `build` & full `pytest` suite (incl. finalized lock, fingerprint & plan archival tests) | `npm run typecheck && npm run build` & `.\.venv\Scripts\pytest.exe -v` | **0 TS errors; 2069 modules (`3.44s`); 69 passed in 8.86s** |
| Phase D | Frontend `typecheck` + `build`, `sam validate --lint` & full `pytest` suite (incl. privacy filter, magic-byte S3 template & MIME test-send) | `npm run typecheck && npm run build` & `.\.venv\Scripts\pytest.exe -v` | **0 TS errors; 2070 modules (`3.23s`); 71 passed in 8.60s** |
| Phase E | Frontend `typecheck` + `build` & full `pytest` suite (incl. batch dispatch, dedup, SES failure retry & delta update tests) | `npm run typecheck && npm run build` & `.\.venv\Scripts\pytest.exe -v` | **0 TS errors; 2070 modules (`3.13s`); 72 passed in 8.24s** |
| Phase F | Full `pytest` suite (incl. demo seed idempotency, isolation & credential hygiene) + `seed_demo.py --mode local` | `.\.venv\Scripts\pytest.exe -v` & `python scripts/seed_demo.py --mode local --reset` | **74 passed in 10.94s; `A Winter Wedding` (`420` guests, `42` tables, `400` seated draft v1)** |
| Phase G | Full 76-test `pytest` suite + frontend build + `pip check` + `npm audit` + `sam validate --lint` + Live AWS E2E + Amplify `jobId: 7` + Demo Judge AWS Seed | `.\.venv\Scripts\pytest.exe -v`, `sam deploy`, `verify_aws_firebase_e2e.py`, `seed_demo.py --mode aws` | **76 passed in 13.67s; `2070` modules (`3.21s`); `0` npm/pip issues; Valid SAM template; Live `shaadi-seating-dev` & Amplify `jobId: 7` `SUCCEED` (`0` console errors); E2E Steps 1–11 passed (`OPTIMAL`, `ACCEPTED_BY_SES`)** |

---

## Important Architectural Decisions

1. **Pure Solver Decoupling:** `solver/` has zero dependency on `boto3` or AWS services (verified by automated test), enabling fast offline benchmarking and unit testing.
2. **Single-Table DynamoDB + Optimistic Concurrency:** All event entities share `PK = EVENT#<event_id>` with `GSI1` for organizer event listing, direct job lookup, and plan/table assignment queries; mutations enforce `event_version` conditional writes to prevent stale optimization overwrites.
3. **React `18.3.1` + `@dnd-kit/core` + Tailwind CSS v4:** Chosen to avoid React 19 peer dependency conflicts with `@dnd-kit/core` while keeping bundle size small and accessible keyboard/pointer drag-and-drop intact.
4. **Target AWS Region `ap-southeast-2`:** Deploy the shared **New Project** environment in Sydney using the local `shaadi-project` CLI profile.
5. **Compact $O(|F|\cdot|T|)$ Family Cohesion + Warm-Start Hints:** Replaced $O(|F|^2\cdot|T|)$ pairwise family variables with tight convex-hull family-table indicators (`fvar <= fam_at_t`), cutting 400-guest peak solver memory from `32.39 MB` to `12.70 MB`, while greedy hints boosted 400-guest satisfaction from `37.81%` to `57.14%` (with `0` hard violations vs. greedy leaving 18 guests unseated).
6. **Standard Lambda Zip Packaging Verified (`210.16 MB`):** Measured `ortools==9.12.4544` + `pydantic==2.14.4` (`manylinux_2_27_x86_64`, Python 3.12) at `210.16 MB` unzipped, fitting within AWS Lambda's `250 MB` limit without requiring Docker/ECR.

---

## Known Limitations

- **Docker not installed locally:** Solved cleanly via cross-platform Linux `manylinux` wheel flags in `infrastructure/package_function.py` and `scripts/build_sam_artifacts.py` (`ortools` + `pydantic` fit within AWS Lambda's `250 MB` limit).
- **Amplify manual deployment vs Git CI/CD:** Frontend is deployed via Amplify manual zip upload (`jobId: 7`, `SUCCEED`, POSIX permissions preserved so `/assets/*` bundles serve cleanly) with `VITE_*` env vars configured for `btms-88ec2` and API Gateway `dev`; connecting GitHub OAuth in Amplify Console enables automatic git-push rebuilds.
- **AWS Budget:** Budget alert setup on account `136725693644` should be confirmed by the account owner (`komal`) in AWS Billing & Cost Management.
- **Git remote push:** Authorized to commit and push to `origin/main` after each completed phase.
