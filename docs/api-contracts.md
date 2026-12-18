# API Contracts (API Gateway HTTP API)

All protected endpoints require `Authorization: Bearer <Firebase-ID-Token>`. Every event-scoped endpoint verifies the Firebase ID token, confirms verified Google onboarding (`onboarding_completed == true`), and enforces `event.organizer_id == firebase_uid`.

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

### Authentication & Onboarding (Firebase Auth + DynamoDB + SES)
- `GET /auth/me` (requires valid Firebase ID token, allowed before onboarding completes) -> `200 { "firebase_uid": "...", "email": "...", "onboarding_completed": true|false, "auth_providers": ["google.com", "password"], "email_verified": true }`
- `POST /auth/onboarding/complete` (requires valid Firebase ID token with verified `google.com` + `password` linked provider on the same UID) -> `200 { "profile": {...}, "welcome_email": { "status": "ACCEPTED_BY_SES|FAILED|SKIPPED", ... } }`
- `POST /auth/forgot-password` (public, rate-limited, duplicate-guarded)
  - Body: `{ "email": "user@example.com" }`
  - Response `200` (enumeration-safe generic message): `{ "message": "If an eligible account exists for this email address, a password reset link will be sent." }`
- `POST /auth/password-changed-notify` (authenticated after reset/change where supported) -> sends Password Changed confirmation email via SES.

### Events
- `GET /events` -> List events owned by authenticated organizer
- `POST /events` -> Create event (zones, weights, metadata)
- `GET /events/{eventId}` -> Event summary + dashboard counts + active plan summary
- `PATCH /events/{eventId}` -> Update event settings (`If-Match` / `expected_event_version`)

### Guests & Relationships

Guest create, patch, delete and CSV import responses include `invitation_readiness` by default. Clients that separately fetch `GET /events/{eventId}/guests/readiness` can append `?include_readiness=false` to omit that field. This option leaves email validation and family representative rules unchanged.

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

- `GET /events/{eventId}/tables` returns compact grid order. New tables append in creation order. Dragging saves a custom order, and deleting a table closes the gap. The server manages `creation_order` and `grid_order`. Legacy tables use numbered IDs followed by position for unnumbered tables. Grid coordinates in the list are derived from the current slot.
- `POST /events/{eventId}/tables/arrange` accepts `{"table_ids":["T-01","T-02"]}` in display order. Supply every current table ID exactly once. The server assigns seven columns starting at (100, 125), spaced 140 horizontally and 145 vertically. The response includes `moved` and `event_version`. No changes leave the revision unchanged. Refresh the table list if the request fails, especially for layouts larger than 99 changed tables.
- `GET /events/{eventId}/tables` -> List tables & layout coordinates
- `POST /events/{eventId}/tables` -> Create table
- `PATCH /events/{eventId}/tables/{tableId}` -> Update table properties, availability, or `(x, y)` position
- `DELETE /events/{eventId}/tables/{tableId}` -> Delete table (unassigns guests safely)
- `GET /events/{eventId}/constraints` -> List event constraints & soft preference weights
- `POST /events/{eventId}/constraints` -> Add/update constraint

### Optimization & Seating Plans & Transactional Emails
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
- `POST /events/{eventId}/invitations/send` (Header: `Idempotency-Key: <uuid>`)
  - Sends RSVP invitation transactional emails via Amazon SES (`email_delivery` summary distinguishing SES acceptance from failures; non-blocking).
- `POST /events/{eventId}/plans/{planVersion}/confirm-email` (Header: `Idempotency-Key: <uuid>`)
  - Sends Final Seating Plan Confirmation transactional email via Amazon SES.
