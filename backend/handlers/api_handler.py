"""AWS Lambda API Gateway HTTP API v2 handler."""

from __future__ import annotations

import base64
import json
from typing import Any

from pydantic import ValidationError as PydanticValidationError

from backend.models.domain import PlanMode
from backend.repositories.dynamodb_repo import (
    ConflictError,
    DynamoEventStore,
    ForbiddenError,
    InMemoryEventStore,
    NotFoundError,
    ValidationError,
)
from backend.services.event_service import EventService
from backend.services.observability import (
    MAX_REQUEST_BODY_BYTES,
    error_response,
    json_response,
    log_event,
    measure_request,
)
from backend.services.optimization_service import OptimizationService

StoreType = DynamoEventStore | InMemoryEventStore

_DEFAULT_STORE: StoreType | None = None


def _get_store() -> StoreType:
    global _DEFAULT_STORE
    if _DEFAULT_STORE is None:
        _DEFAULT_STORE = DynamoEventStore()
    return _DEFAULT_STORE


def _extract_organizer_id(event: dict[str, Any]) -> str | None:
    rc = event.get("requestContext") or {}
    authorizer = rc.get("authorizer") or {}
    jwt = authorizer.get("jwt") or {}
    claims = jwt.get("claims") or {}
    sub = claims.get("sub")
    return str(sub) if sub else None


def _get_header(event: dict[str, Any], name: str) -> str | None:
    headers = event.get("headers") or {}
    target = name.lower()
    for k, v in headers.items():
        if k.lower() == target:
            return str(v)
    return None


def _parse_body(event: dict[str, Any]) -> dict[str, Any]:
    raw_body = event.get("body") or ""
    if not raw_body:
        return {}
    if event.get("isBase64Encoded"):
        raw_bytes = base64.b64decode(raw_body)
        if len(raw_bytes) > MAX_REQUEST_BODY_BYTES:
            raise OverflowError("Request payload exceeds maximum allowed size.")
        raw_body = raw_bytes.decode("utf-8")
    elif len(raw_body.encode("utf-8")) > MAX_REQUEST_BODY_BYTES:
        raise OverflowError("Request payload exceeds maximum allowed size.")
    data = json.loads(raw_body)
    if not isinstance(data, dict):
        raise ValidationError("Request body must be a JSON object.")
    return data


def _normalize_path(event: dict[str, Any], path: str) -> str:
    rc = event.get("requestContext") or {}
    stage = str(rc.get("stage") or "").strip("/")
    if stage and stage != "$default":
        prefix = f"/{stage}"
        if path == prefix:
            return "/"
        if path.startswith(prefix + "/"):
            return path[len(prefix) :]
    return path


@measure_request("api_duration")
def handle_api_request(
    event: dict[str, Any],
    store: StoreType | None = None,
    opt_service: OptimizationService | None = None,
) -> dict[str, Any]:
    """Route API Gateway HTTP API v2 event with strict Cognito JWT ownership checks."""
    origin = _get_header(event, "origin")
    rc = event.get("requestContext") or {}
    http_info = rc.get("http") or {}
    method = str(http_info.get("method") or event.get("httpMethod") or "GET").upper()
    raw_path = str(event.get("rawPath") or http_info.get("path") or event.get("path") or "/")
    path = _normalize_path(event, raw_path)

    if method == "OPTIONS":
        return json_response(204, {}, origin=origin)

    if method == "GET" and path == "/health":
        return json_response(200, {"status": "ok", "version": "1.0.0"}, origin=origin)

    organizer_id = _extract_organizer_id(event)
    if not organizer_id:
        return error_response(401, "UNAUTHORIZED", "Valid Cognito JWT sub claim is required.", origin=origin)

    active_store = store or _get_store()
    ev_svc = EventService(active_store)
    op_svc = opt_service or OptimizationService(active_store)
    query = event.get("queryStringParameters") or {}

    try:
        segments = [s for s in path.strip("/").split("/") if s]

        # /events
        if segments == ["events"]:
            if method == "GET":
                evs = ev_svc.list_events(organizer_id)
                return json_response(200, {"items": [e.model_dump(mode="json") for e in evs]}, origin=origin)
            if method == "POST":
                body = _parse_body(event)
                created = ev_svc.create_event(organizer_id, body)
                return json_response(201, created.model_dump(mode="json"), origin=origin)

        # /jobs/{jobId}
        if len(segments) == 2 and segments[0] == "jobs" and method == "GET":
            job = active_store.get_job(segments[1], organizer_id=organizer_id)
            return json_response(200, job.model_dump(mode="json"), origin=origin)

        # /events/{eventId}...
        if len(segments) >= 2 and segments[0] == "events":
            event_id = segments[1]

            if len(segments) == 2:
                if method == "GET":
                    return json_response(200, ev_svc.get_event_summary(event_id, organizer_id), origin=origin)
                if method == "PATCH":
                    body = _parse_body(event)
                    expected = body.get("expected_event_version") or _get_header(event, "If-Match")
                    if expected is None:
                        raise ValidationError("expected_event_version or If-Match header is required.")
                    updated = ev_svc.update_event(event_id, organizer_id, int(expected), body)
                    return json_response(200, updated.model_dump(mode="json"), origin=origin)

            sub = segments[2]

            if sub == "guests":
                if len(segments) == 3:
                    if method == "GET":
                        limit = int(query.get("limit", 200))
                        return json_response(
                            200,
                            ev_svc.list_guests(event_id, organizer_id, limit=limit, cursor=query.get("cursor")),
                            origin=origin,
                        )
                    if method == "POST":
                        guest, ver = ev_svc.upsert_guest(event_id, organizer_id, _parse_body(event))
                        return json_response(201, {"guest": guest.model_dump(mode="json"), "event_version": ver}, origin=origin)
                if len(segments) == 4:
                    if segments[3] == "import" and method == "POST":
                        body = _parse_body(event)
                        res = ev_svc.import_guests_csv(event_id, organizer_id, str(body.get("csv", "")))
                        return json_response(200, res, origin=origin)
                    if segments[3] == "export" and method == "GET":
                        csv_data = ev_svc.export_guests_csv(event_id, organizer_id)
                        return {
                            "statusCode": 200,
                            "headers": {
                                **json_response(200, {}, origin=origin)["headers"],
                                "Content-Type": "text/csv; charset=utf-8",
                                "Content-Disposition": f'attachment; filename="{event_id}-guests.csv"',
                            },
                            "body": csv_data,
                        }
                    guest_id = segments[3]
                    if method == "PATCH":
                        body = _parse_body(event)
                        body["guest_id"] = guest_id
                        guest, ver = ev_svc.upsert_guest(event_id, organizer_id, body, merge_existing=True)
                        return json_response(200, {"guest": guest.model_dump(mode="json"), "event_version": ver}, origin=origin)
                    if method == "DELETE":
                        ver = ev_svc.delete_guest(event_id, organizer_id, guest_id)
                        return json_response(200, {"deleted": guest_id, "event_version": ver}, origin=origin)

            if sub == "relationships":
                if len(segments) == 3 and method == "GET":
                    active_store.get_event(event_id, organizer_id=organizer_id)
                    rels = active_store.list_relationships(event_id)
                    return json_response(200, {"items": [r.model_dump(mode="json") for r in rels]}, origin=origin)
                if len(segments) == 3 and method == "POST":
                    rel, ver = ev_svc.upsert_relationship(event_id, organizer_id, _parse_body(event))
                    return json_response(201, {"relationship": rel.model_dump(mode="json"), "event_version": ver}, origin=origin)
                if len(segments) == 4 and method == "DELETE":
                    ver = ev_svc.delete_relationship(event_id, organizer_id, segments[3])
                    return json_response(200, {"deleted": segments[3], "event_version": ver}, origin=origin)

            if sub == "tables":
                if len(segments) == 3 and method == "GET":
                    active_store.get_event(event_id, organizer_id=organizer_id)
                    tables = active_store.list_tables(event_id)
                    return json_response(200, {"items": [t.model_dump(mode="json") for t in tables]}, origin=origin)
                if len(segments) == 3 and method == "POST":
                    table, ver = ev_svc.upsert_table(event_id, organizer_id, _parse_body(event))
                    return json_response(201, {"table": table.model_dump(mode="json"), "event_version": ver}, origin=origin)
                if len(segments) == 4 and method == "PATCH":
                    body = _parse_body(event)
                    body["table_id"] = segments[3]
                    table, ver = ev_svc.upsert_table(event_id, organizer_id, body, merge_existing=True)
                    return json_response(200, {"table": table.model_dump(mode="json"), "event_version": ver}, origin=origin)
                if len(segments) == 4 and method == "DELETE":
                    ver = ev_svc.delete_table(event_id, organizer_id, segments[3])
                    return json_response(200, {"deleted": segments[3], "event_version": ver}, origin=origin)

            if sub == "constraints":
                if len(segments) == 3 and method == "GET":
                    active_store.get_event(event_id, organizer_id=organizer_id)
                    cons = active_store.list_constraints(event_id)
                    return json_response(200, {"items": [c.model_dump(mode="json") for c in cons]}, origin=origin)
                if len(segments) == 3 and method == "POST":
                    con, ver = ev_svc.upsert_constraint(event_id, organizer_id, _parse_body(event))
                    return json_response(201, {"constraint": con.model_dump(mode="json"), "event_version": ver}, origin=origin)

            if sub == "optimize" and len(segments) == 3 and method == "POST":
                body = _parse_body(event)
                idem = _get_header(event, "Idempotency-Key") or ""
                job, replayed = op_svc.start_optimization(
                    event_id=event_id,
                    organizer_id=organizer_id,
                    idempotency_key=idem,
                    mode=PlanMode(body.get("mode", PlanMode.INITIAL.value)),
                    allow_partial=bool(body.get("allow_partial", False)),
                    time_limit_seconds=float(body.get("time_limit_seconds", 15.0)),
                )
                return json_response(
                    202,
                    {"job": job.model_dump(mode="json"), "idempotent_replay": replayed},
                    origin=origin,
                )

            if sub == "plans":
                if len(segments) == 3 and method == "GET":
                    active_store.get_event(event_id, organizer_id=organizer_id)
                    plans = active_store.list_plans(event_id)
                    return json_response(200, {"items": [p.model_dump(mode="json") for p in plans]}, origin=origin)
                if len(segments) == 4 and method == "GET":
                    active_store.get_event(event_id, organizer_id=organizer_id)
                    plan = active_store.get_plan(event_id, int(segments[3]))
                    return json_response(200, plan.model_dump(mode="json"), origin=origin)
                if len(segments) == 5 and segments[4] == "accept" and method == "POST":
                    ev, plan = op_svc.accept_plan(event_id, organizer_id, int(segments[3]))
                    return json_response(
                        200,
                        {"event": ev.model_dump(mode="json"), "plan": plan.model_dump(mode="json")},
                        origin=origin,
                    )
                if len(segments) == 5 and segments[3] == "active" and method == "POST":
                    body = _parse_body(event)
                    if segments[4] == "validate-move":
                        res = ev_svc.validate_manual_move(
                            event_id, organizer_id, str(body["guest_id"]), str(body["target_table_id"])
                        )
                        return json_response(200, res, origin=origin)
                    if segments[4] == "move":
                        plan = ev_svc.execute_manual_move(
                            event_id,
                            organizer_id,
                            str(body["guest_id"]),
                            str(body["target_table_id"]),
                            lock_guest=body.get("lock_guest"),
                        )
                        return json_response(200, plan.model_dump(mode="json"), origin=origin)

        return error_response(404, "NOT_FOUND", f"Route {method} {path} not found.", origin=origin)

    except OverflowError as exc:
        return error_response(413, "PAYLOAD_TOO_LARGE", str(exc), origin=origin)
    except (ValidationError, PydanticValidationError, ValueError, KeyError, json.JSONDecodeError) as exc:
        return error_response(400, "VALIDATION_ERROR", str(exc), origin=origin)
    except ForbiddenError as exc:
        return error_response(403, "FORBIDDEN", str(exc), origin=origin)
    except NotFoundError as exc:
        return error_response(404, "NOT_FOUND", str(exc), origin=origin)
    except ConflictError as exc:
        return error_response(409, "CONFLICT", str(exc), origin=origin)
    except Exception as exc:
        log_event("error", "unhandled_api_error", path=path, method=method, error_type=type(exc).__name__)
        return error_response(500, "INTERNAL_ERROR", "An unexpected server error occurred.", origin=origin)


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """AWS Lambda entrypoint."""
    _ = context
    return handle_api_request(event)
