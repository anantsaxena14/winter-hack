# Architecture — Shaadi Seating Solver

**Team:** IV Bits  
**Hackathon:** WeMakeDevs Winter Hacks (AWS Builder Center)  
**Target Region:** `ap-southeast-2` (Sydney)

---

## Phase 3 local validation

The API, validation and persistence handlers load without OR-Tools. The solver function loads it on demand. Incremental jobs run input validation first and build one compatibility index during the repair step. A verified candidate and its final job state publish together. The accepted plan remains unchanged until the organizer accepts a version.

See the [local comparison and readiness checklist](docs/phase3-benchmark.md) and [storage access patterns](docs/dynamodb-design.md). The infrastructure changes have only been checked locally.

## 1. Architectural Principles

1. **Correctness First:** Mathematical constraint optimization via **Google OR-Tools CP-SAT** rather than heuristic-only or LLM-generated seating. Every generated or manually edited plan passes an independent hard-constraint verifier.
2. **Solver Decoupling:** `solver/` has zero AWS SDK (`boto3`) dependencies so all constraint logic, diagnostics, incremental reoptimization, and 25–800 guest benchmarks run deterministically offline and in Pytest.
3. **Asynchronous Optimization:** Long-running solves run via **AWS Step Functions** + dedicated **Solver Lambda** so API Gateway requests never block or time out.
4. **Optimistic Concurrency & Stale-Job Protection:** Every event carries a monotonically increasing `event_version`. Jobs record `snapshot_event_version` at launch and refuse to overwrite an accepted plan if the event changed mid-solve.
5. **Serverless Cost Efficiency:** Pay-per-use DynamoDB On-Demand, Lambda, HTTP API Gateway, Step Functions, Cognito, and Amplify — zero NAT Gateways and zero always-on compute instances.

---

## 2. End-to-End Request & Optimization Flow

```text
Organizer Browser (React + Vite + Tailwind + Motion + TanStack Query)
   │  Hosted on AWS Amplify
   ▼
Amazon Cognito (User Pool JWT) ──► Amazon API Gateway (HTTP API + JWT Authorizer)
                                       │
                                       ├──► CRUD & Validation Lambdas (Python 3.12 + Pydantic)
                                       │        └──► Amazon DynamoDB (Single-Table + GSI1)
                                       │
                                       └──► Start Optimization Lambda (Idempotency Key + Snapshot)
                                                └──► AWS Step Functions (Standard Workflow)
                                                         1. ValidateInput & Lock Snapshot
                                                         2. Preliminary Feasibility Check
                                                         3. Run OR-Tools CP-SAT Solver Lambda
                                                         4. Independent Verifier & Metrics
                                                         5. Conditional Persist (Versioned Plan)
                                                         6. Mark Job Complete / Infeasible / Stale
                                                (S3 overflow only if snapshot > DynamoDB/SFN limit)
```

---

## 3. Component Responsibilities

| Directory | Responsibility |
| --- | --- |
| `frontend/` | Organizer UI, venue layout canvas, drag-and-drop seating with server validation, job status polling, plan diff & rollback |
| `backend/` | API Gateway Lambda handlers, Cognito `sub` ownership checks, Pydantic request/response models, DynamoDB repositories, Step Functions task handlers |
| `solver/` | Pure Python CP-SAT model, greedy baseline, compatibility pruning, soft preference normalization, infeasibility diagnostics, incremental reoptimization |
| `infrastructure/` | AWS SAM (`template.yaml`), Step Functions ASL workflow definition (`workflows/`), environment config (`configuration/`) |
| `datasets/` | Reproducible synthetic 400-guest feasible winter wedding scenario, scaling fixtures (25–800), intentionally infeasible scenarios |
| `tests/` | Unit, integration, edge-case matrix, and benchmark suites |

---

## 4. Security & Reliability Controls

- **Authentication & Authorization:** Cognito JWT validated at API Gateway; every Lambda checks `event.organizer_id == claims["sub"]` before reading or mutating event data.
- **Input & CSV Safety:** Strict Pydantic validation server-side; CSV exports sanitize formula prefixes (`=`, `+`, `-`, `@`, `\t`, `\r`).
- **Idempotency & Concurrency:** `POST /events/{eventId}/optimize` requires `Idempotency-Key` (stored via conditional write `attribute_not_exists(PK)`).
- **Observability:** Structured JSON logs to CloudWatch with retention limits; no guest PII or credentials logged.
- **Packaging Strategy Note:** Python `3.12` Lambda runtime (`x86_64`). We will benchmark `ortools` Linux wheel packaging size during Phase 4/6; if unzipped dependencies exceed Lambda's 250 MB zip limit, the Solver Lambda will deploy as an ECR container image.
