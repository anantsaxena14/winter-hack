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
| **Organizer** | `ORG#<organizer_id>` | `PROFILE` | — | — | `email`, `display_name`, `schema_version`, `created_at` |
| **Event** | `EVENT#<event_id>` | `META` | `ORG#<organizer_id>` | `EVENT#<updated_at>#<event_id>` | `organizer_id`, `name`, `event_date`, `event_version`, `accepted_plan_version`, `zones[]`, `weights{}`, `schema_version` |
| **Guest** | `EVENT#<event_id>` | `GUEST#<guest_id>` | — | — | `name`, `family_id`, `rsvp_status`, `age_category`, `is_elderly`, `requires_wheelchair`, `is_vip`, `preferred_zone`, `preferred_table_id`, `assigned_table_id`, `is_locked`, `schema_version` |
| **Guest Relationship** | `EVENT#<event_id>` | `REL#<rel_id>` | — | — | `guest_a_id`, `guest_b_id`, `relation_type` (`MUST_SIT_TOGETHER` / `MUST_SEPARATE` / `PREFER_TOGETHER`), `is_mandatory`, `weight` |
| **Table** | `EVENT#<event_id>` | `TABLE#<table_id>` | — | — | `name`, `capacity`, `wheelchair_capacity`, `zone`, `warmth_rating`, `draught_exposure`, `near_entrance`, `near_stage`, `is_vip_only`, `is_available`, `x`, `y` |
| **Seating Constraint** | `EVENT#<event_id>` | `CONSTRAINT#<constraint_id>` | — | — | `scope`, `rule_type`, `is_mandatory`, `weight`, `params{}` |
| **Seating Plan** | `EVENT#<event_id>` | `PLAN#<000001>` | — | — | `plan_version`, `base_event_version`, `mode` (`COMPLETE` / `PARTIAL` / `INCREMENTAL`), `status`, `solver_status`, `satisfaction_score`, `disruption_metrics{}`, `diagnostics{}`, `snapshot_ref` |
| **Seating Assignment** | `EVENT#<event_id>` | `ASSIGN#<000001>#<guest_id>` | `EVENT#<event_id>#PLAN#<000001>` | `TABLE#<table_id>#<guest_id>` | `guest_id`, `table_id`, `is_locked`, `unassigned_reason` |
| **Optimization Job** | `EVENT#<event_id>` | `JOB#<created_at>#<job_id>` | `JOB#<job_id>` | `META` | `job_id`, `snapshot_event_version`, `mode`, `status`, `execution_arn`, `input_snapshot_ref`, `resulting_plan_version`, `error_message` |
| **Audit Record** | `EVENT#<event_id>` | `AUDIT#<timestamp>#<audit_id>` | — | — | `actor_id`, `action`, `summary`, `event_version_before`, `event_version_after` |
| **Idempotency Key** | `IDEMP#<organizer_id>#<key>` | `META` | — | — | `job_id`, `expires_at` (TTL) |

---

## 3. Core Access Patterns

1. **List organizer events (newest updated first):** Query `GSI1` where `GSI1PK = ORG#<organizer_id>` and `begins_with(GSI1SK, "EVENT#")`, `ScanIndexForward = False`.
2. **Load event metadata & verify ownership:** `GetItem(PK = EVENT#<event_id>, SK = META)` and assert `item.organizer_id == caller_sub`.
3. **List guests / tables / relationships / constraints (paginated):** Query `PK = EVENT#<event_id>` with `begins_with(SK, "GUEST#" | "TABLE#" | "REL#" | "CONSTRAINT#")` and `Limit` + `ExclusiveStartKey`.
4. **Lookup optimization job directly by `job_id`:** Query `GSI1` where `GSI1PK = JOB#<job_id>` and `GSI1SK = META`.
5. **List plan history newest-first:** Query `PK = EVENT#<event_id>` with `begins_with(SK, "PLAN#")`, `ScanIndexForward = False`.
6. **Fetch all assignments for a plan (or by table):** Query `GSI1` where `GSI1PK = EVENT#<event_id>#PLAN#<ver>` (optionally `begins_with(GSI1SK, "TABLE#<table_id>#")`).
7. **Optimistic concurrency control on mutations:** Every guest/table/constraint/accept-plan write atomically updates `EVENT#<event_id>/META` with `ConditionExpression = "event_version = :expected"` and `ADD event_version :one`.
8. **Stale optimization protection:** Before persisting a completed plan as a candidate/accepted plan, Step Functions checks `current_event.event_version == job.snapshot_event_version`. If mismatched, the job transitions to `STALE` and does not alter the accepted plan.
9. **Idempotent job launch:** `PutItem` on `IDEMP#<organizer_id>#<key>` with `ConditionExpression = "attribute_not_exists(PK)"`. Duplicate requests return the existing `job_id`.
