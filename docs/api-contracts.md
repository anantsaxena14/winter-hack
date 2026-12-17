# API Contracts (API Gateway HTTP API)

All endpoints except `/health` require `Authorization: Bearer <Cognito-JWT>`. Every event-scoped endpoint enforces `event.organizer_id == jwt.claims.sub`.

---

## Common Error Envelope

```json
{
  "error": {
    "code": "CONFLICT | VALIDATION_ERROR | FORBIDDEN | NOT_FOUND | INFEASIBLE | STALE_PLAN",
    "message": "Human-readable explanation",
    "details": {}
  }
}
```

---

## Endpoints

### Health
- `GET /health` -> `200 { "status": "ok", "version": "1.0.0" }`

### Events
- `GET /events` -> List events owned by authenticated organizer
- `POST /events` -> Create event (zones, weights, metadata)
- `GET /events/{eventId}` -> Event summary + dashboard counts + active plan summary
- `PATCH /events/{eventId}` -> Update event settings (`If-Match` / `expected_event_version`)

### Guests & Relationships
- `GET /events/{eventId}/guests?cursor=&search=&rsvp=&zone=` -> Paginated guest list
- `POST /events/{eventId}/guests` -> Create guest
- `PATCH /events/{eventId}/guests/{guestId}` -> Update guest / RSVP / lock status
- `DELETE /events/{eventId}/guests/{guestId}` -> Delete guest and cleanup relationships
- `POST /events/{eventId}/guests/import` -> Validated CSV/bulk import (with duplicate detection)
- `GET /events/{eventId}/guests/export` -> Formula-injection-safe CSV export
- `GET /events/{eventId}/relationships` -> List guest relationships
- `POST /events/{eventId}/relationships` -> Create relationship (rejects self-loops & invalid refs)
- `DELETE /events/{eventId}/relationships/{relId}` -> Delete relationship

### Tables & Constraints
- `GET /events/{eventId}/tables` -> List tables & layout coordinates
- `POST /events/{eventId}/tables` -> Create table
- `PATCH /events/{eventId}/tables/{tableId}` -> Update table properties, availability, or `(x, y)` position
- `DELETE /events/{eventId}/tables/{tableId}` -> Delete table (unassigns guests safely)
- `GET /events/{eventId}/constraints` -> List event constraints & soft preference weights
- `POST /events/{eventId}/constraints` -> Add/update constraint

### Optimization & Seating Plans
- `POST /events/{eventId}/optimize` (Header: `Idempotency-Key: <uuid>`)
  - Body: `{ "mode": "INITIAL | INCREMENTAL | FULL", "allow_partial": false, "time_limit_seconds": 15 }`
  - Response `202`: `{ "job_id": "...", "status": "QUEUED", "snapshot_event_version": 12 }`
- `GET /jobs/{jobId}`
  - Response `200`: `{ "job_id": "...", "status": "QUEUED|VALIDATING|PRECHECK|SOLVING|VERIFYING|SUCCEEDED|INFEASIBLE|STALE|FAILED", "stage_message": "...", "resulting_plan_version": 4, "diagnostics": {...} }`
- `GET /events/{eventId}/plans` -> List versioned seating plans
- `GET /events/{eventId}/plans/{planVersion}` -> Full seating plan, assignments, metrics, diff vs accepted plan
- `POST /events/{eventId}/plans/{planVersion}/accept` -> Promote previewed or historical version to accepted plan (optimistic concurrency check on `event_version`)
- `POST /events/{eventId}/plans/active/validate-move`
  - Body: `{ "guest_id": "...", "target_table_id": "..." }`
  - Response `200`: `{ "valid": true|false, "violations": [...] }`
- `POST /events/{eventId}/plans/active/move`
  - Executes validated manual drag-and-drop move and creates a new minor plan revision / audit record.
