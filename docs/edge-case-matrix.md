# Edge-Case Test Matrix — Shaadi Seating Solver

Documented per Section 10. All solver/model edge cases below are backed by automated tests in [test_edge_case_matrix.py](file:///c:/Users/smyaj/Downloads/winter_hack/tests/edge_cases/test_edge_case_matrix.py), [test_phase3_models_and_validation.py](file:///c:/Users/smyaj/Downloads/winter_hack/tests/unit/test_phase3_models_and_validation.py), and [test_phase4_solver.py](file:///c:/Users/smyaj/Downloads/winter_hack/tests/unit/test_phase4_solver.py). Infrastructure & API failure edge cases are scheduled for Phases 6, 8, and 9.

---

## 1. Guest & Capacity Edge Cases

| Case | Input | Expected Behavior | Actual Behavior | Status | Limitations |
| --- | --- | --- | --- | --- | --- |
| Zero guests | `0` guests, `1` table | `OPTIMAL` with `0` assignments | Returned `OPTIMAL`, `assignments={}` | Pass | None |
| Zero tables | `1` confirmed guest, `0` tables | `INFEASIBLE` with resolution hint | `INFEASIBLE` (`0 available tables`) | Pass | None |
| One guest | `1` guest, `1` table | `OPTIMAL` seated at `T1` | `OPTIMAL`, `{"G1": "T1"}` | Pass | None |
| Exact capacity match | `40` guests, `4x10` tables | All `40` seated, `0` violations | Seated `40/40`, `0` violations | Pass | Requires feasible secondary attributes |
| Insufficient capacity | `400` guests, `390` seats (`infeasible_capacity.json`) | `INFEASIBLE`, exact deficit reported | `INFEASIBLE` (`short by 10`), suggested adding capacity or partial mode | Pass | Partial mode must be opted-in explicitly |
| Excess capacity | `5` guests, `100` seats | All `5` seated, `0` violations | Seated `5/5`, `0` violations | Pass | None |
| Duplicate guest IDs | Two guests sharing `G1` | Validation error | Flagged by `validate_problem_input` | Pass | None |
| Duplicate display names | Two guests named `"Asha"` with distinct IDs | Allowed with warning | Validation warning emitted | Pass | Relies on unique `guest_id` |
| Invalid table capacities | `capacity=0` or `wheelchair_capacity > capacity` | Rejected by schema | Raised `ValueError` | Pass | None |
| Extremely large family + all requesting `T1` | `24` guests in `MEGA-CLAN` preferring `T1` (`10`-seat tables) | All `24` seated across 3 tables without overflow | Seated `24/24`, `0` violations | Pass | Family split softly across tables |

---

## 2. Accessibility & Winter-Specific Cases

| Case | Input | Expected Behavior | Actual Behavior | Status | Limitations |
| --- | --- | --- | --- | --- | --- |
| Insufficient wheelchair capacity | `12` WC users, fewer WC slots (`infeasible_wheelchair.json`) | `INFEASIBLE` + wheelchair resolution | `INFEASIBLE` (`wheelchair position(s)`) | Pass | None |
| Cold accessible table + mandatory warmth | WC+mandatory warmth elder with only cold WC & warm non-WC tables | `INFEASIBLE` explaining intersection | `INFEASIBLE` (`BOTH wheelchair and mandatory warmth`) | Pass | Requires heated accessible table |
| Warm tables unavailable fallback | Soft elder WC user when warm WC table `is_available=False` | Falls back to cold accessible table | Seated at `T_COLD_WC`, `0` violations | Pass | None |
| Multiple WC users in one family | `4` WC guests in `FAM-WC` across `2` tables (`wc=2` each) | Seated respecting `wc <= 2` per table | Seated cleanly, `0` violations | Pass | Cannot force all 4 on 1 table if `wc < 4` |

---

## 3. Relationship Constraints

| Case | Input | Expected Behavior | Actual Behavior | Status | Limitations |
| --- | --- | --- | --- | --- | --- |
| Contradictory relationships | `G1`/`G2` both `MUST_SIT_TOGETHER` & `MUST_SEPARATE` | `INFEASIBLE` before CP-SAT | `INFEASIBLE` (`Contradictory constraints`) | Pass | None |
| Cyclic group relationships | `A-B`, `B-C`, `C-A` `MUST_SIT_TOGETHER` | Collapsed to single component | Merged to `[["A", "B", "C"]]` | Pass | None |
| Self-referencing relationship | `guest_a_id == guest_b_id` | Rejected by schema | Raised `ValueError` | Pass | None |
| Dangling guest references | Relationship referencing missing guest ID | Caught by validator | Flagged by `validate_problem_input` | Pass | None |
| Mandatory group > max capacity | `12`-person mandatory group, max `10` cap | `INFEASIBLE` + split suggestion | `INFEASIBLE` (`exceeds maximum table capacity`) | Pass | None |
| Combinatorial pigeonhole packing | `3` mandatory groups of `3` on `2` tables of `5` | `INFEASIBLE` + assumption conflict explanation | `INFEASIBLE` via CP-SAT assumptions (sufficient subset, non-minimal disclaimer) | Pass | Reports sufficient subset, not guaranteed minimal IIS |

---

## 4. Dynamic Locks & Solver Failure Edge Cases

| Case | Input | Expected Behavior | Actual Behavior | Status | Limitations |
| --- | --- | --- | --- | --- | --- |
| Locked seats > reduced table capacity | `2` locked guests on `capacity=1` table | `INFEASIBLE` + unlock suggestion | `INFEASIBLE` (`Locked assignments ... exceed table`) | Pass | None |
| Solver timeout vs infeasibility | `time_limit_seconds=1e-6` on 200-guest problem | Returns `UNKNOWN` (or `FEASIBLE` if found), never falsely `INFEASIBLE` | Verified `UNKNOWN` disclaimer when timed out | Pass | On fast CPUs presolve/solution may finish quickly |

---

## 5. Dynamic Changes (Verified in Phase 8 & 9)

| Case | Input | Expected Behavior | Actual Behavior | Status | Limitations |
| --- | --- | --- | --- | --- | --- |
| Last-minute RSVP additions & cancellations | +5 new family guests, -2 cancelled on 400-guest plan | Localized/neighborhood reopt minimizes moves | Seated `403/403`, `99.75%` preserved (1 moved) via `TIER_2_NEIGHBORHOOD` | Pass | Tier 1+2 adds fallback time if global shifts needed |
| Table capacity reduction / outage | Table `T1` unavailable (`avail=False`) or `T-30` reduced `10->5` | Relocates impacted guests, preserves unaffected | Seated `100%` confirmed, `0` violations, `98.00%` preserved on 400 guests | Pass | Requires sufficient remaining capacity |
| Organizer seat lock preservation | `is_locked=True` across Tier 1/2/3 | Locked seats never move | `G5` stayed pinned to `T3` across all tiers | Pass | Infeasible if lock conflicts with updated rules |
| Repeated optimization requests | Same `Idempotency-Key` across 6 concurrent threads | Only 1 SFN launch, same `job_id` returned | `len(set(job_ids)) == 1`, `launch_count == 1` | Pass | 24h TTL on idempotency records |

---

## 6. Infrastructure & Application Failures (Verified in Phase 6 & 9)

| Case | Input | Expected Behavior | Actual Behavior | Status | Limitations |
| --- | --- | --- | --- | --- | --- |
| Unauthorized / missing JWT | Protected API call without verified Firebase ID token | `401 UNAUTHORIZED` | Verified locally; AWS Firebase Admin authorizer scheduled in Phase 10B | Pass | Migrating from Cognito to Firebase Admin SDK |
| Cross-organizer access | `org-bob` accesses `org-alice`'s event/job | `403 FORBIDDEN` | All 6 cross-tenant actions returned `403` | Pass | None |
| Concurrent organizer updates | 6 threads `PATCH` same `expected_event_version` | 1 succeeds (`200`), 5 fail (`409 CONFLICT`) | Observed `[200 x1, 409 x5]` & Botocore `Stubber` `ConditionalCheckFailedException` | Pass | Client retries after refresh |
| Stale mid-solve mutations | Event mutated while job runs | `verify_persist` marks job `STALE`, no overwrite | Job transitioned to `STALE`, accepted plan untouched | Pass | Requires organizer re-run |
| DynamoDB throttling | Transient `ThrottlingException` in `with_backoff` | Bounded retry with backoff succeeds | Retried 3 times and returned `"ok"` | Pass | Max 4 attempts before raising |
| Workflow failure / Lambda timeout | Step Functions catches error -> `mark_failed` | Job marked `FAILED` cleanly | Job status transitioned to `FAILED` | Pass | Timeout cap configured at 55–60s in SAM |
| Payload limit & malformed JSON | `> 512 KB` body / invalid JSON | `413` / `400` clean error envelope | Returned `413` and `400` with restricted CORS | Pass | None |

---

## 7. Authentication, Onboarding & Transactional Email Edge Cases (Verified in Phases 10B–10D)

| Case | Input | Expected Behavior | Status | Notes / Verification |
| --- | --- | --- | --- | --- |
| Standalone email/password signup attempt | Firebase user created with `password` provider only (no verified Google onboarding) | Blocked at both UI (no signup form) and backend (`403 ONBOARDING_REQUIRED`) | Pass | Verified in `test_phase10b` + live AWS E2E (`403 ONBOARDING_REQUIRED`) |
| Incomplete Google onboarding resumed | User authenticates via Google, closes tab before Create Password, signs in again | Backend reports `onboarding_completed=false`; UI resumes Create Password screen | Pass | Verified in `test_phase10b`, `App.tsx`, and live AWS `/auth/me` |
| Existing onboarded Google user signs in | User with `google.com` + `password` linked and `onboarding_completed=true` | Logs directly into Dashboard without second password prompt | Pass | Verified in `test_phase10b` and `AuthPage.tsx` |
| Password reset link expired / invalid / used | User opens stale or tampered `oobCode` reset URL | Graceful error state explaining cause + link back to Forgot Password | Pass | Uses Firebase `verifyPasswordResetCode` + friendly error mapper |
| Password reset email enumeration & rate limit | Unknown email or repeated `/auth/forgot-password` requests | Always returns generic `200` message; throttles excessive requests without logging links | Pass | Verified in `test_phase10b` + live AWS `/auth/forgot-password` (`200`) |
| Amazon SES failure or Sandbox unverified recipient | SES throws `MessageRejected` / `Throttling` during signup or optimization | Core onboarding / solver completes; failure logged safely without PII; UI shows warning | Pass | Verified in `test_phase10b` + live AWS onboarding (`welcome_email=FAILED` non-blocking) |
| Malicious HTML in guest/event fields | Event or guest name contains `<script>` or HTML tags | Escaped (`html.escape`) in all HTML email templates | Pass | Verified across all 8 templates in `test_phase10b` |
| Duplicate email send retry | Duplicate webhook/API retry with same idempotency key | Duplicate SES send skipped via conditional DynamoDB email record (`begins_with`) | Pass | Verified in `test_phase10b` + live AWS DynamoDB & SES |
