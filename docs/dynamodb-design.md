# DynamoDB Design & Access Patterns

Table name: `ShaadiSeatingTable` (BillingMode: `PAY_PER_REQUEST`, Point-in-Time Recovery optional for prod, TTL enabled on `expires_at`).

---

## 1. Keys & Global Secondary Index

- **Primary Key:** `PK` (String), `SK` (String)
- **GSI1:** `GSI1PK` (String), `GSI1SK` (String) — Projection: `ALL`

Every event-scoped item is partitioned under `EVENT#<event_id>` so queries never require full-table scans and events remain strictly isolated.

---

## 2. Entity Mapping (10 Logical Entities + Idempotency)

| Entity | `PK` | `SK` | `GSI1PK` | `GSI1SK` | Key Attributes |
| --- | --- | --- | --- | --- | --- |
| **Organizer** | `ORG#<firebase_uid>` | `PROFILE` | — | — | `firebase_uid`, `email`, `display_name`, `photo_url`, `auth_providers[]`, `onboarding_completed`, `password_configured_at`, `welcome_email_sent_at`, `schema_version`, `created_at` |
| **Event** | `EVENT#<event_id>` | `META` | `ORG#<organizer_id>` | `EVENT#<updated_at>#<event_id>` | `organizer_id`, `name`, `event_date`, `event_version`, `accepted_plan_version`, `zones[]`, `weights{}`, `schema_version` |
| **Guest** | `EVENT#<event_id>` | `GUEST#<guest_id>` | — | — | `name`, `family_id`, `rsvp_status`, `age_category`, `is_elderly`, `requires_wheelchair`, `is_vip`, `preferred_zone`, `preferred_table_id`, `assigned_table_id`, `is_locked`, `schema_version` |
| **Guest Relationship** | `EVENT#<event_id>` | `REL#<rel_id>` | — | — | `guest_a_id`, `guest_b_id`, `relation_type` (`MUST_SIT_TOGETHER` / `MUST_SEPARATE` / `PREFER_TOGETHER`), `is_mandatory`, `weight` |
| **Table** | `EVENT#<event_id>` | `TABLE#<table_id>` | — | — | `name`, `capacity`, `wheelchair_capacity`, `zone`, `warmth_rating`, `draught_exposure`, `near_entrance`, `near_stage`, `is_vip_only`, `is_available`, `x`, `y` |
| **Seating Constraint** | `EVENT#<event_id>` | `CONSTRAINT#<constraint_id>` | — | — | `scope`, `rule_type`, `is_mandatory`, `weight`, `params{}` |
| **Seating Plan** | `EVENT#<event_id>` | `PLAN#<000001>` | — | — | `plan_version`, `base_event_version`, `mode` (`INITIAL` / `PARTIAL` / `INCREMENTAL`), `status`, `solver_status`, `satisfaction_score`, `disruption_metrics{}`, `diagnostics{}`, `assignments{}`, `unassigned_guests{}` |
| **Plan counter** | `EVENT#<event_id>` | `COUNTER#PLAN` | - | - | `last_version` increments atomically. Initialize from the newest existing plan. Gaps are possible after failed publications. |
| **Optimization Job** | `JOB#<job_id>` | `META` | `JOB#<job_id>` | `META` | `job_id`, `snapshot_event_version`, `mode`, `status`, `execution_arn`, `input_snapshot_ref`, `resulting_plan_version`, `error_message` |
| **Audit Record** | `EVENT#<event_id>` | `AUDIT#<timestamp>#<audit_id>` | — | — | `actor_id`, `action`, `summary`, `event_version_before`, `event_version_after` |
| **Idempotency Key** | `IDEMP#<organizer_id>#<key>` | `META` | — | — | `job_id`, `expires_at` (TTL) |
| **Email Delivery / Rate Limit** | `EMAIL#<scope>#<key>` | `META` | — | — | `template_name`, `ses_message_id`, `status` (`ACCEPTED_BY_SES` / `FAILED`), `attempt_count`, `expires_at` (TTL) |

---

## 3. Core Access Patterns

1. **List organizer events (newest updated first):** Query `GSI1` where `GSI1PK = ORG#<organizer_id>` and `begins_with(GSI1SK, "EVENT#")`, `ScanIndexForward = False`.
2. **Load event metadata & verify ownership:** `GetItem(PK = EVENT#<event_id>, SK = META)` and assert `item.organizer_id == caller_firebase_uid` after confirming `ORG#<firebase_uid>/PROFILE` has `onboarding_completed == true`.
3. **List guests / tables / relationships / constraints (paginated):** Query `PK = EVENT#<event_id>` with `begins_with(SK, "GUEST#" | "TABLE#" | "REL#" | "CONSTRAINT#")` and `Limit` + `ExclusiveStartKey`.
4. Read jobs consistently by `JOB#<job_id>/META`. For older event-partition jobs, fall back to the existing GSI1 query. Drain older workflows before switching writers.
5. **List plan history newest-first:** Query `PK = EVENT#<event_id>` with `begins_with(SK, "PLAN#")`, `ScanIndexForward = False`.
6. Read the assignment map on the plan item and filter by table in the caller. Existing ASSIGN rows remain untouched. New plans do not populate the historical assignment index.
7. Guest upserts, manual moves and plan acceptance use a conditional event revision in a transaction. Changes to more than 98 guests can require subsequent transactions guarded by the accepted revision. Check projections after any interrupted batch. Other bulk mutations use separate version checks.
8. **Stale optimization protection:** Before persisting a completed plan as a candidate/accepted plan, Step Functions checks `current_event.event_version == job.snapshot_event_version`. If mismatched, the job transitions to `STALE` and does not alter the accepted plan.
9. Claim the organizer-scoped idempotency key and queued job in one transaction. The same key on a different event returns a conflict. Candidate publication checks the snapshot revision, creates the plan and closes the job in one transaction.
