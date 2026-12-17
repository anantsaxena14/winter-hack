"""Phase 6 integration tests for API handlers, workflow orchestration, security, and concurrency."""

from __future__ import annotations

import json
import logging
from typing import Any

from backend.handlers.api_handler import handle_api_request
from backend.handlers.workflow_handler import handle_workflow_step
from backend.models.domain import Organizer
from backend.repositories.dynamodb_repo import InMemoryEventStore
from backend.services.email_service import EmailService
from backend.services.observability import log_event, with_backoff
from backend.services.optimization_service import OptimizationService


def _api_event(
    method: str,
    path: str,
    sub: str | None = "org-alice",
    body: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    query: dict[str, str] | None = None,
) -> dict[str, Any]:
    rc: dict[str, Any] = {"http": {"method": method, "path": path}}
    if sub is not None:
        rc["authorizer"] = {
            "lambda": {
                "firebase_uid": sub,
                "email": f"{sub}@example.com",
                "email_verified": "true",
                "providers": "google.com,password",
            }
        }
    return {
        "rawPath": path,
        "requestContext": rc,
        "headers": headers or {},
        "queryStringParameters": query or {},
        "body": json.dumps(body) if body is not None else "",
    }


def _seed_event_via_api(store: InMemoryEventStore, opt_svc: OptimizationService, sub: str = "org-alice") -> str:
    store.upsert_organizer(
        Organizer(
            organizer_id=sub,
            email=f"{sub}@example.com",
            display_name=sub,
            auth_providers=["google.com", "password"],
            onboarding_completed=True,
        )
    )
    resp = handle_api_request(
        _api_event("POST", "/events", sub=sub, body={"name": "Winter Wedding", "event_date": "2026-12-21"}),
        store=store,
        opt_service=opt_svc,
        email_service=EmailService(store=store, sender_email=""),
    )
    assert resp["statusCode"] == 201
    event_id = json.loads(resp["body"])["event_id"]

    # Add 2 tables (T1 accessible warm, T2 cold no wheelchair)
    for t in [
        {"table_id": "T1", "name": "Heated 1", "capacity": 2, "wheelchair_capacity": 1, "zone": "Accessible", "warmth_rating": 5},
        {"table_id": "T2", "name": "Gate 2", "capacity": 2, "wheelchair_capacity": 0, "zone": "Entrance", "warmth_rating": 2},
    ]:
        r = handle_api_request(_api_event("POST", f"/events/{event_id}/tables", sub=sub, body=t), store=store, opt_service=opt_svc)
        assert r["statusCode"] == 201

    # Add 3 guests (1 wheelchair elder + 2 general)
    for g in [
        {"guest_id": "G1", "name": "Dadi", "requires_wheelchair": True, "is_elderly": True},
        {"guest_id": "G2", "name": "Asha"},
        {"guest_id": "G3", "name": "Rohan"},
    ]:
        r = handle_api_request(_api_event("POST", f"/events/{event_id}/guests", sub=sub, body=g), store=store, opt_service=opt_svc)
        assert r["statusCode"] == 201

    return event_id


def test_auth_ownership_payload_limit_and_optimistic_concurrency() -> None:
    store = InMemoryEventStore()
    opt_svc = OptimizationService(store)

    # Public health check (both root and HTTP API stage-prefixed paths)
    health = handle_api_request(_api_event("GET", "/health", sub=None), store=store, opt_service=opt_svc)
    assert health["statusCode"] == 200
    staged_health_evt = _api_event("GET", "/dev/health", sub=None)
    staged_health_evt["requestContext"]["stage"] = "dev"
    assert handle_api_request(staged_health_evt, store=store, opt_service=opt_svc)["statusCode"] == 200

    # Missing JWT sub -> 401
    unauth = handle_api_request(_api_event("GET", "/events", sub=None), store=store, opt_service=opt_svc)
    assert unauth["statusCode"] == 401

    event_id = _seed_event_via_api(store, opt_svc, sub="org-alice")
    store.upsert_organizer(
        Organizer(
            organizer_id="org-bob",
            email="org-bob@example.com",
            display_name="Bob",
            auth_providers=["google.com", "password"],
            onboarding_completed=True,
        )
    )

    # Cross-organizer access -> 403
    forbidden = handle_api_request(_api_event("GET", f"/events/{event_id}", sub="org-bob"), store=store, opt_service=opt_svc)
    assert forbidden["statusCode"] == 403

    # Oversized payload -> 413
    huge = _api_event("POST", "/events", sub="org-alice", body={"name": "X" * (600 * 1024), "event_date": "2026-12-21"})
    oversized = handle_api_request(huge, store=store, opt_service=opt_svc)
    assert oversized["statusCode"] == 413

    # Stale expected_event_version -> 409 CONFLICT
    conflict = handle_api_request(
        _api_event("PATCH", f"/events/{event_id}", sub="org-alice", body={"name": "New", "expected_event_version": 1}),
        store=store,
        opt_service=opt_svc,
    )
    assert conflict["statusCode"] == 409


def test_pagination_csv_import_export_and_idempotent_workflow() -> None:
    store = InMemoryEventStore()
    launched_payloads: list[dict[str, Any]] = []

    def fake_sfn(arn: str, payload: dict[str, Any]) -> str:
        launched_payloads.append(payload)
        return f"arn:aws:states:ap-southeast-2:123456789012:execution:test:{payload['job_id']}"


    opt_svc = OptimizationService(store, workflow_starter=fake_sfn, state_machine_arn="arn:aws:states:test")
    event_id = _seed_event_via_api(store, opt_svc)

    # Paginated guest listing (limit=2)
    p1 = handle_api_request(_api_event("GET", f"/events/{event_id}/guests", query={"limit": "2"}), store=store, opt_service=opt_svc)
    assert p1["statusCode"] == 200
    d1 = json.loads(p1["body"])
    assert len(d1["items"]) == 2
    assert d1["next_cursor"]

    p2 = handle_api_request(
        _api_event("GET", f"/events/{event_id}/guests", query={"limit": "2", "cursor": d1["next_cursor"]}),
        store=store,
        opt_service=opt_svc,
    )
    assert len(json.loads(p2["body"])["items"]) == 1

    # Formula-safe CSV export
    exp = handle_api_request(_api_event("GET", f"/events/{event_id}/guests/export"), store=store, opt_service=opt_svc)
    assert exp["statusCode"] == 200
    assert "Dadi" in exp["body"]

    # Idempotent optimize request (same key twice -> 1 SFN launch, same job_id)
    r1 = handle_api_request(
        _api_event("POST", f"/events/{event_id}/optimize", body={"mode": "INITIAL"}, headers={"Idempotency-Key": "req-1"}),
        store=store,
        opt_service=opt_svc,
    )
    r2 = handle_api_request(
        _api_event("POST", f"/events/{event_id}/optimize", body={"mode": "INITIAL"}, headers={"Idempotency-Key": "req-1"}),
        store=store,
        opt_service=opt_svc,
    )
    assert r1["statusCode"] == 202 and r2["statusCode"] == 202
    j1 = json.loads(r1["body"])
    j2 = json.loads(r2["body"])
    assert j1["job"]["job_id"] == j2["job"]["job_id"]
    assert j2["idempotent_replay"] is True
    assert len(launched_payloads) == 1

    # Run Step Functions tasks sequentially
    s1 = handle_workflow_step({**launched_payloads[0], "task": "validate_precheck"}, store=store)
    assert s1["proceed"] is True
    s2 = handle_workflow_step({**s1, "task": "solve"}, store=store)
    assert "result_ref" in s2
    s3 = handle_workflow_step({**s2, "task": "verify_persist"}, store=store)
    assert s3["outcome"] == "SUCCEEDED"
    plan_ver = s3["plan_version"]

    # Plan is CANDIDATE until accepted
    ev_before = json.loads(handle_api_request(_api_event("GET", f"/events/{event_id}"), store=store, opt_service=opt_svc)["body"])
    assert ev_before["event"]["accepted_plan_version"] is None

    # Accept plan
    acc = handle_api_request(_api_event("POST", f"/events/{event_id}/plans/{plan_ver}/accept"), store=store, opt_service=opt_svc)
    assert acc["statusCode"] == 200
    assert json.loads(acc["body"])["event"]["accepted_plan_version"] == plan_ver

    # Valid & invalid manual move validation
    bad_move = handle_api_request(
        _api_event("POST", f"/events/{event_id}/plans/active/validate-move", body={"guest_id": "G1", "target_table_id": "T2"}),
        store=store,
        opt_service=opt_svc,
    )
    assert json.loads(bad_move["body"])["valid"] is False

    good_move = handle_api_request(
        _api_event("POST", f"/events/{event_id}/plans/active/validate-move", body={"guest_id": "G2", "target_table_id": "T2"}),
        store=store,
        opt_service=opt_svc,
    )
    assert json.loads(good_move["body"])["valid"] is True


def test_stale_job_protection_and_infeasible_early_exit() -> None:
    store = InMemoryEventStore()
    launched: list[dict[str, Any]] = []
    opt_svc = OptimizationService(
        store,
        workflow_starter=lambda arn, p: launched.append(p) or "arn:exec",
        state_machine_arn="arn:sm",
    )
    event_id = _seed_event_via_api(store, opt_svc)

    handle_api_request(
        _api_event("POST", f"/events/{event_id}/optimize", body={"mode": "INITIAL"}, headers={"Idempotency-Key": "k-stale"}),
        store=store,
        opt_service=opt_svc,
    )
    s1 = handle_workflow_step({**launched[0], "task": "validate_precheck"}, store=store)
    s2 = handle_workflow_step({**s1, "task": "solve"}, store=store)

    # Mutate guest while solver was running -> bumps event_version
    handle_api_request(
        _api_event("POST", f"/events/{event_id}/guests", body={"guest_id": "G4", "name": "Late RSVP"}),
        store=store,
        opt_service=opt_svc,
    )

    s3 = handle_workflow_step({**s2, "task": "verify_persist"}, store=store)
    assert s3["outcome"] == "STALE"
    job = store.get_job(launched[0]["job_id"])
    assert job.status.value == "STALE"

    # Now make event infeasible (add 2 more guests exceeding 4 seats) -> stops at precheck
    handle_api_request(
        _api_event("POST", f"/events/{event_id}/guests", body={"guest_id": "G5", "name": "Extra"}),
        store=store,
        opt_service=opt_svc,
    )
    handle_api_request(
        _api_event("POST", f"/events/{event_id}/optimize", body={"mode": "INITIAL"}, headers={"Idempotency-Key": "k-inf"}),
        store=store,
        opt_service=opt_svc,
    )
    inf_step = handle_workflow_step({**launched[1], "task": "validate_precheck"}, store=store)
    assert inf_step["proceed"] is False
    assert inf_step["outcome"] == "INFEASIBLE"


def test_pii_safe_logging_and_throttling_backoff(caplog) -> None:
    with caplog.at_level(logging.INFO, logger="shaadi_seating"):
        log_event("info", "test_evt", event_id="evt-1", email="secret@example.com", guest_name="Dadi", token="abc")
    assert "evt-1" in caplog.text
    assert "secret@example.com" not in caplog.text
    assert "Dadi" not in caplog.text

    attempts = {"count": 0}

    class FakeThrottle(Exception):
        response = {"Error": {"Code": "ThrottlingException"}}

    def flaky() -> str:
        attempts["count"] += 1
        if attempts["count"] < 3:
            raise FakeThrottle("Slow down")
        return "ok"

    assert with_backoff(flaky, base_delay_s=0.001) == "ok"
    assert attempts["count"] == 3
