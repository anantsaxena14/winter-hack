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

`[███████████████████░] 97%` *(Phase 0: 3% + Phase 1: 5% + Phase 2: 7% + Phase 3: 8% + Phase 4: 18% + Phase 5: 10% + Phase 6: 12% + Phase 7: 12% + Phase 8: 10% + Phase 9: 7% + Phase 10: 5%)*

- **Current Phase:** Phase 10 — AWS Deployment and End-to-End Validation *(Complete)*
- **Completed Phases:** Phase 0 (3%), Phase 1 (5%), Phase 2 (7%), Phase 3 (8%), Phase 4 (18%), Phase 5 (10%), Phase 6 (12%), Phase 7 (12%), Phase 8 (10%), Phase 9 (7%), Phase 10 (5%)
- **Pending Phases:** Phase 11 (3%)
- **Next Action:** Obtain user approval before starting **Phase 11 — Documentation and Hackathon Submission**

---

## Phase Checklists

### [x] Phase 0 — AWS Authentication and Environment Verification (3%)
- [x] Connect AWS account securely via `aws login --profile shaadi-project --region ap-southeast-2`
- [x] Verified CLI identity in the previous AWS environment using `AccountFullAccessRole`.
- [x] Verify AWS CLI (`2.44.2`), SAM CLI (`1.175.0`), Node (`v24.16.0`), npm (`11.13.0`), Python (`3.12.10`), Git, GitHub CLI (`2.97.0`)
- [x] Verify service availability in `ap-southeast-2` (CloudFormation, Lambda, Step Functions, DynamoDB, API Gateway v2, Cognito, Amplify, CloudWatch Logs, S3, ECR)
- [x] Document billing safeguards & temporary session note

### [x] Phase 1 — Architecture and Project Initialization (5%)
- [x] Finalize system architecture (`ARCHITECTURE.md`)
- [x] Document DynamoDB single-table schema and access patterns (`docs/dynamodb-design.md`)
- [x] Document REST API contracts (`docs/api-contracts.md`)
- [x] Create monorepo directory layout (`frontend/`, `backend/`, `solver/`, `infrastructure/`, `tests/`, `datasets/`, `scripts/`, `docs/`, `.github/workflows/`)
- [x] Configure Python `3.12` venv (`.venv`) with `ortools==9.12.4544`, `pydantic==2.14.4`, `boto3==1.45.2`, `pytest==8.4.2`
- [x] Configure frontend Vite + React + TypeScript + Tailwind CSS v4 + Motion + Lucide + TanStack Query + `@dnd-kit/core`
- [x] Configure `.gitignore`, `.env.example`, `pyproject.toml`, and `README.md`
- [x] Run baseline verification tests (`pytest` and `frontend` production build)

### [x] Phase 2 — UI/UX Foundation (7%)
- [x] Design tokens (warm ivory `#F7F6F0`, muted sage `#657C68`, charcoal green `#29352D`, semantic alerts in `tokens.css`)
- [x] Typography (`Newsreader` + `Plus Jakarta Sans`), responsive `AppShell` navigation, and hash routing
- [x] Reusable UI primitives (`Primitives.tsx`), layout-matched skeletons (`Skeletons.tsx`), `JobStageStepper.tsx`, and reduced-motion-safe Motion transitions
- [x] Representative page layouts for all 10 screens (`Auth`, `Events`, `Dashboard`, `Guests`, `Tables`, `Constraints`, `Planner`, `Results`, `History`, `Settings`)

### [x] Phase 3 — Data Modelling and Constraints (8%)
- [x] Define pure solver Pydantic models (`solver/models.py`) and backend domain models (`backend/models/domain.py`)
- [x] Implement DynamoDB PK/SK/GSI1 key builders, cursor encoding, and Decimal-safe serialization (`backend/repositories/dynamodb_keys.py`)
- [x] Implement server-side input validation & formula-safe CSV import/export (`backend/validators/input_validator.py`)
- [x] Implement relationship graph builder with cycle resolution, deduplication, and contradiction checks (`solver/preprocessing/relationship_graph.py`)
- [x] Define all 11 hard constraints (`solver/constraints/spec.py`) and normalized soft weights (`solver/objectives/weights.py`)
- [x] Generate reproducible synthetic datasets (`winter_wedding_400.json`, scaling 25–200, 4 infeasible fixtures, `sample_guests.csv`)
- [x] Add Phase 3 unit test suite (`tests/unit/test_phase3_models_and_validation.py`)
### [x] Phase 4 — Core Optimization Engine (18%)
- [x] Implement compatibility pre-pruning & mandatory group domain propagation (`solver/preprocessing/compatibility.py`)
- [x] Implement constraint-aware greedy baseline (`solver/preprocessing/greedy_baseline.py`)
- [x] Implement OR-Tools CP-SAT solver with unit grouping, all 11 hard constraints, compact $O(|F| \cdot |T|)$ family cohesion, weighted soft preferences, partial-plan mode, and warm-start hints (`solver/engine.py`)
- [x] Implement independent post-solve hard-constraint validator & disruption evaluator (`solver/diagnostics/verifier.py`)
- [x] Benchmark Greedy vs. CP-SAT (hinted vs. unhinted) across 25–400 guests (`tests/benchmarks/benchmark_solver.py`)
- [x] Add Phase 4 unit & 400-guest verification suite (`tests/unit/test_phase4_solver.py`)
### [x] Phase 5 — Edge Cases and Infeasibility Handling (10%)
- [x] Implement deterministic preliminary feasibility checks (`solver/diagnostics/feasibility.py`)
- [x] Implement CP-SAT assumption-based conflict localization (`solver/diagnostics/conflict_analyzer.py`)
- [x] Wire preliminary checks, assumption explanations, partial-mode unassigned reasons, and timeout disclaimers into `solver/engine.py`
- [x] Document and test edge-case matrix (`docs/edge-case-matrix.md`, `tests/edge_cases/test_edge_case_matrix.py`)
### [x] Phase 6 — AWS Backend and Orchestration (12%)
- [x] Verify Python 3.12 Linux `manylinux_2_27_x86_64` wheel size for `ortools==9.12.4544` + `pydantic==2.14.4` (`210.16 MB` unzipped < `250 MB` Lambda limit)
- [x] Implement PII-safe CloudWatch JSON logger, restricted CORS, error envelopes, and bounded backoff (`backend/services/observability.py`)
- [x] Implement DynamoDB + S3 overflow repository & parity in-memory store (`backend/repositories/dynamodb_repo.py`)
- [x] Implement event/guest/table/constraint CRUD, CSV import/export, and manual move validation (`backend/services/event_service.py`)
- [x] Implement async optimization lifecycle with idempotency keys and stale `event_version` protection (`backend/services/optimization_service.py`)
- [x] Implement API Gateway HTTP API Lambda handler & Step Functions task handler (`backend/handlers/api_handler.py`, `backend/handlers/workflow_handler.py`)
- [x] Author Step Functions ASL (`infrastructure/workflows/optimization_workflow.asl.json`) and SAM template (`infrastructure/template.yaml`) passing `sam validate --lint`
- [x] Add Phase 6 integration tests (`tests/integration/test_phase6_backend_and_workflow.py`)
### [x] Phase 7 — Frontend and Interactive Seating Planner (12%)
- [x] Add local full-stack HTTP server wrapping real backend handlers & async CP-SAT execution (`scripts/local_api.py`) plus partial-merge `PATCH` support
- [x] Implement typed API client, Cognito/local auth adapter, and TanStack Query polling hooks (`frontend/src/services/api.ts`, `auth.ts`, `hooks/useSeatingApi.ts`)
- [x] Connect all 10 pages to live backend APIs (`Auth`, `Events`, `Dashboard`, `Guests`, `Tables`, `Constraints`, `Planner`, `Results`, `History`, `Settings`)
- [x] Implement accessible `@dnd-kit/core` drag-and-drop venue planner with zoom, table repositioning, seat locks, plan diffs, and backend move validation (`frontend/src/pages/PlannerPage.tsx`)
- [x] Add Phase 7 HTTP end-to-end integration tests (`tests/integration/test_phase7_local_api_and_frontend.py`)
### [x] Phase 8 — Dynamic RSVP and Incremental Optimization (10%)
- [x] Implement 3-tier localized incremental reoptimization (`TIER_1_LOCALIZED` -> `TIER_2_NEIGHBORHOOD` -> `TIER_3_FULL_FALLBACK`) in `solver/incremental/reoptimizer.py`
- [x] Add reoptimization stability priority (`stability_multiplier=4`) and merged previous+greedy hints in `solver/engine.py`
- [x] Wire `solve_incremental` into `OptimizationService` and surface `satisfaction_before`, `reoptimization_tier`, and `change_summary` in `ResultsPage.tsx` & `HistoryPage.tsx`
- [x] Benchmark Full vs. Incremental on 400-guest late RSVP & capacity-cut scenarios (`tests/benchmarks/benchmark_incremental.py`)
- [x] Add Phase 8 unit & rollback integration tests (`tests/unit/test_phase8_incremental.py`)
### [x] Phase 9 — Security, Reliability and Performance Testing (7%)
- [x] Add `threading.RLock` thread safety to `InMemoryEventStore` and `cp_model.LinearExpr.weighted_sum` bottleneck optimization in `solver/engine.py`
- [x] Cap incremental Tier 1/2 time budgets cleanly in `solver/incremental/reoptimizer.py`
- [x] Run authorization, restricted CORS, concurrency race (6-thread optimistic lock & idempotency), and `botocore.stub.Stubber` DynamoDB tests (`tests/integration/test_phase9_security_and_concurrency.py`)
- [x] Run static security & frontend accessibility checks (`tests/unit/test_phase9_accessibility_and_security.py`), `pip check`, and `npm audit`
- [x] Benchmark 25–800 guest scalability (`wedding_800.json`: `800/800` seated with `0` violations in `22.66s` at 20s limit) & update `docs/edge-case-matrix.md`
### [x] Phase 10 — AWS Deployment and End-to-End Validation (5%)
- [x] Verify `komal` IAM profile (`arn:aws:iam::136725693644:user/anant`, group `ShaadiProjectTeam`) and `ap-southeast-2` service permissions
- [x] Create and deploy frontend to AWS Amplify (`d1qb2aqi9nou91` -> `https://main.d1qb2aqi9nou91.amplifyapp.com`, job `SUCCEED`, HTTP `200`)
- [x] Fix HTTP API stage prefix stripping (`_normalize_path` in `backend/handlers/api_handler.py`), DynamoDB reserved keyword `#d` (`diagnostics` in `backend/repositories/dynamodb_repo.py`), and cross-platform Linux wheel build (`infrastructure/package_function.py` + `scripts/build_sam_artifacts.py`)
- [x] Deploy updated `shaadi-seating-dev` SAM stack with restricted CORS (`AllowedOrigin=https://main.d1qb2aqi9nou91.amplifyapp.com`)
- [x] Execute live AWS E2E test (Cognito `USER_PASSWORD_AUTH`, API Gateway `200/401/201/202`, Step Functions `shaadi-optimization-dev`, CP-SAT Solver Lambda Plan v1 `OPTIMAL` + Incremental Plan v2 `FEASIBLE` `100.0%` preserved, CloudWatch log streams verified)
- [x] Document deployment details, cost controls, and cleanup commands (`docs/aws-deployment.md`)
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
| Phase 10 | Live AWS E2E (`Cognito -> API GW -> SFN -> CP-SAT -> DynamoDB`) | `verify_aws_e2e.py` (profile `komal`, `ap-southeast-2`) | **Passed (`GET /health 200`, `401` unauth, Plan v1 `OPTIMAL`, Plan v2 `FEASIBLE` `100.0%` preserved, CloudWatch streams verified)** |
| Phase 10 | Full test suite after AWS fixes | `.\.venv\Scripts\pytest.exe -v` | **57 passed in 6.91s** |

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
- **Amplify manual deployment vs Git CI/CD:** Frontend is currently deployed via Amplify manual zip upload (`jobId=1`, `SUCCEED`) with `amplify.yml` and `VITE_*` env vars configured; connecting GitHub OAuth in Amplify Console enables automatic git-push rebuilds.
- **AWS Budget:** Budget alert setup on account `136725693644` should be confirmed by the account owner (`komal`) in AWS Billing & Cost Management.
- **Git remote push:** Authorized to commit and push to `origin/main` after each completed phase.
