# Architecture — Shaadi Seating Solver

**Team:** IV Bits  
**Hackathon:** WeMakeDevs Winter Hacks (AWS Builder Center)  
**Target Region:** `ap-southeast-2` (Sydney)

---

## 1. Architectural Principles

1. **Correctness First:** Mathematical constraint optimization via **Google OR-Tools CP-SAT** rather than heuristic-only or LLM-generated seating. Every generated or manually edited plan passes an independent hard-constraint verifier.
2. **Solver Decoupling:** `solver/` has zero AWS SDK (`boto3`) dependencies so all constraint logic, diagnostics, incremental reoptimization, and 25–800 guest benchmarks run deterministically offline and in Pytest.
3. **Asynchronous Optimization:** Long-running solves run via **AWS Step Functions** + dedicated **Solver Lambda** so API Gateway requests never block or time out.
4. **Single-Identity Firebase Auth + AWS Data Isolation:** **Firebase Authentication** handles identity exclusively (Google-only registration, account-linked email/password login, custom password recovery via Firebase Admin SDK). All organizer profiles, onboarding flags, wedding events, guests, tables, constraints, and seating plans live strictly in **Amazon DynamoDB**.
5. **Non-Blocking Transactional Emails via Amazon SES:** Account onboarding, custom password reset/confirmation, event creation, optimization completion, RSVP invitations, and plan confirmation emails render HTML + plain-text templates safely and send via Amazon SES (`boto3`) with idempotency, rate limiting, and bounded retries—never failing core account or solver mutations if SES rejects or throttles.
6. **Optimistic Concurrency & Stale-Job Protection:** Every event carries a monotonically increasing `event_version`. Jobs record `snapshot_event_version` at launch and refuse to overwrite an accepted plan if the event changed mid-solve.
7. **Serverless Cost Efficiency:** Pay-per-use DynamoDB On-Demand, Lambda, HTTP API Gateway, Step Functions, Amazon SES, AWS Secrets Manager (cached Firebase Admin key), and AWS Amplify — zero NAT Gateways and zero always-on compute instances.

---

## 2. End-to-End Request, Auth & Optimization Flow

```text
Organizer Browser (React + Vite + Tailwind + Motion + TanStack Query)
   │  Hosted on AWS Amplify
   │  Auth: Firebase Web SDK (Google Sign-In, linkWithCredential, Email/Password)
   ▼
Amazon API Gateway HTTP API (Bearer Firebase ID Token)
   ├──► Lambda JWT Authorizer / Firebase Admin SDK (Secrets Manager cached)
   │      • Verifies Firebase ID token signature, expiry & email_verified
   │      • Enforces verified Google onboarding (except /auth/me & /auth/onboarding/complete)
   │
   ├──► Auth & Email Endpoints (/auth/me, /auth/onboarding/complete, /auth/forgot-password)
   │      • Public /auth/forgot-password (rate-limited, enumeration-safe generic 200)
   │      • Firebase Admin SDK generates reset link -> Amazon SES sends branded email
   │
   ├──► CRUD & Validation Lambdas (Python 3.12 + Pydantic)
   │      └──► Amazon DynamoDB (Single-Table + GSI1) + Optional SES notifications
   │
   └──► Start Optimization Lambda (Idempotency Key + Snapshot)
            └──► AWS Step Functions (Standard Workflow)
                     1. ValidateInput & Lock Snapshot
                     2. Preliminary Feasibility Check
                     3. Run OR-Tools CP-SAT Solver Lambda
                     4. Independent Verifier & Metrics
                     5. Conditional Persist (Versioned Plan)
                     6. Trigger Non-Blocking Optimization-Completed SES Email
            (S3 overflow only if snapshot > DynamoDB/SFN limit)
```

---

## 3. Component Responsibilities

| Directory | Responsibility |
| --- | --- |
| `frontend/` | Organizer UI, Firebase Google-only signup + first-time password linking + login + forgot/reset flows, interactive seating canvas, job polling, plan diff & rollback |
| `backend/` | API Gateway Lambda handlers, Firebase Admin token verification & onboarding enforcement, Pydantic models, DynamoDB repositories, SES email service + HTML/text templates, Step Functions task handlers |
| `solver/` | Pure Python CP-SAT model, greedy baseline, compatibility pruning, soft preference normalization, infeasibility diagnostics, incremental reoptimization |
| `infrastructure/` | AWS SAM (`template.yaml`), Step Functions ASL workflow definition (`workflows/`), environment config (`configuration/`), cross-platform packaging (`package_function.py`) |
| `datasets/` | Reproducible synthetic 400-guest feasible winter wedding scenario, scaling fixtures (25–800), intentionally infeasible scenarios |
| `tests/` | Unit, integration, edge-case matrix, auth/SES reliability tests, and benchmark suites |

---

## 4. Security & Reliability Controls

- **Authentication & Onboarding Guard:** Firebase ID tokens verified server-side via Firebase Admin SDK (`FIREBASE_SECRET_ARN` in AWS Secrets Manager, or local service account path in dev). Backend rejects any user lacking verified Google onboarding (`onboarding_completed == true` in DynamoDB or `google.com` provider identity on onboarding completion), blocking standalone email/password account creation at both UI and API layers.
- **No Password Storage:** Passwords are never sent to, stored in, or logged by DynamoDB or backend Lambdas; Firebase handles all password hashing and validation.
- **Password Recovery Hardening:** `/auth/forgot-password` validates email format, enforces DynamoDB rate limiting, uses Firebase Admin `generate_password_reset_link`, never logs reset URLs/action codes, and always returns the generic response: *"If an eligible account exists for this email address, a password reset link will be sent."*
- **Transactional Email Safety:** All template interpolation escapes HTML (`html.escape`) to prevent HTML/XSS injection, enforces idempotency + per-recipient rate limiting, uses bounded retries, and isolates SES acceptance vs. delivery status without blocking primary workflows.
- **Ownership, CSV & Concurrency Safety:** Every event-scoped call verifies `event.organizer_id == firebase_uid`; CSV exports escape formula prefixes (`=`, `+`, `-`, `@`, `\t`, `\r`); `/optimize` enforces `Idempotency-Key` conditional writes.
- **Observability:** Structured JSON logs to CloudWatch (14-day retention) with PII, passwords, tokens, and reset links stripped.
