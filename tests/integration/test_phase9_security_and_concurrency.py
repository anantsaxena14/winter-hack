"""Phase 9 tests for authorization, restricted CORS, concurrency races, and DynamoDB conditional stubs."""

from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import boto3
from botocore.stub import ANY, Stubber

from backend.handlers.api_handler import handle_api_request
from backend.handlers.workflow_handler import handle_workflow_step
from backend.models.domain import Event, Organizer
from backend.repositories.dynamodb_repo import (
    ConflictError,
    DynamoEventStore,
    InMemoryEventStore,
)
from backend.services.email_service import EmailService
from backend.services.optimization_service import OptimizationService


def _req(
    method: str,
    path: str,
    sub: str | None = "org-alice",
    body: Any = None,
    headers: dict[str, str] | None = None,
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
    raw_body = body if isinstance(body, str) else (json.dumps(body) if body is not None else "")
    return {
        "rawPath": path,
        "requestContext": rc,
        "headers": headers or {},
        "body": raw_body,
    }


def _seed_orgs(store: InMemoryEventStore) -> None:
    for uid in ("org-alice", "org-bob"):
        store.upsert_organizer(
            Organizer(
                organizer_id=uid,
                email=f"{uid}@example.com",
                display_name=uid,
                auth_providers=["google.com", "password"],
                onboarding_completed=True,
            )
        )


def test_unauthorized_cross_tenant_cors_and_malformed_requests() -> None:
    store = InMemoryEventStore()
    _seed_orgs(store)
    no_email = EmailService(store=store, sender_email="")
    opt_svc = OptimizationService(store, email_service=no_email)

    # Every protected endpoint rejects missing JWT sub with 401
    protected = [
        ("GET", "/events"),
        ("POST", "/events"),
        ("GET", "/events/evt-1"),
        ("GET", "/events/evt-1/guests"),
        ("POST", "/events/evt-1/optimize"),
        ("GET", "/jobs/job-1"),
        ("GET", "/events/evt-1/plans"),
    ]
    for method, path in protected:
        resp = handle_api_request(_req(method, path, sub=None), store=store, opt_service=opt_svc)
        assert resp["statusCode"] == 401

    # Restricted CORS never reflects untrusted origin
    cors_resp = handle_api_request(
        _req("GET", "/health", sub=None, headers={"Origin": "https://evil.example"}),
        store=store,
        opt_service=opt_svc,
    )
    assert cors_resp["headers"]["Access-Control-Allow-Origin"] != "https://evil.example"

    # Create Alice's event
    ev_resp = handle_api_request(
        _req("POST", "/events", sub="org-alice", body={"name": "Alice Wedding", "event_date": "2026-12-21"}),
        store=store,
        opt_service=opt_svc,
    )
    eid = json.loads(ev_resp["body"])["event_id"]

    # Bob cannot read/mutate/optimize Alice's event (403)
    bob_calls = [
        ("GET", f"/events/{eid}", None),
        ("PATCH", f"/events/{eid}", {"name": "Hacked", "expected_event_version": 1}),
        ("POST", f"/events/{eid}/guests", {"guest_id": "G1", "name": "X"}),
        ("POST", f"/events/{eid}/tables", {"table_id": "T1", "name": "T1", "capacity": 5, "zone": "Warm"}),
        ("POST", f"/events/{eid}/optimize", {"mode": "INITIAL"}),
        ("POST", f"/events/{eid}/plans/active/validate-move", {"guest_id": "G1", "target_table_id": "T1"}),
    ]
    for method, path, body in bob_calls:
        resp = handle_api_request(
            _req(method, path, sub="org-bob", body=body, headers={"Idempotency-Key": "k-bob"}),
            store=store,
            opt_service=opt_svc,
        )
        assert resp["statusCode"] == 403

    # Malformed JSON -> 400
    bad_json = handle_api_request(
        _req("POST", "/events", sub="org-alice", body="{not-json"),
        store=store,
        opt_service=opt_svc,
    )
    assert bad_json["statusCode"] == 400


def test_concurrent_optimistic_locking_and_idempotency_races() -> None:
    store = InMemoryEventStore()
    _seed_orgs(store)
    no_email = EmailService(store=store, sender_email="")
    launch_count = {"n": 0}
    launch_lock = threading.Lock()

    def counted_sfn(_arn: str, payload: dict[str, Any]) -> str:
        with launch_lock:
            launch_count["n"] += 1
        return f"arn:exec:{payload['job_id']}"

    opt_svc = OptimizationService(store, workflow_starter=counted_sfn, state_machine_arn="arn:sm", email_service=no_email)
    ev = json.loads(
        handle_api_request(
            _req("POST", "/events", sub="org-alice", body={"name": "Race Event", "event_date": "2026-12-21"}),
            store=store,
            opt_service=opt_svc,
            email_service=no_email,
        )["body"]
    )
    eid = ev["event_id"]

    # 1. Optimistic locking race: 6 threads update version=1 concurrently -> 1 wins (200), 5 get 409
    def patch_race(idx: int) -> int:
        r = handle_api_request(
            _req("PATCH", f"/events/{eid}", sub="org-alice", body={"name": f"Title {idx}", "expected_event_version": 1}),
            store=store,
            opt_service=opt_svc,
        )
        return r["statusCode"]

    with ThreadPoolExecutor(max_workers=6) as pool:
        codes = list(pool.map(patch_race, range(6)))

    assert codes.count(200) == 1
    assert codes.count(409) == 5

    # 2. Idempotency race: 6 threads trigger /optimize with same Idempotency-Key -> 1 SFN launch, same job_id
    def opt_race(_idx: int) -> str:
        r = handle_api_request(
            _req(
                "POST",
                f"/events/{eid}/optimize",
                sub="org-alice",
                body={"mode": "INITIAL"},
                headers={"Idempotency-Key": "concurrent-key-99"},
            ),
            store=store,
            opt_service=opt_svc,
        )
        assert r["statusCode"] == 202
        return json.loads(r["body"])["job"]["job_id"]

    with ThreadPoolExecutor(max_workers=6) as pool:
        job_ids = list(pool.map(opt_race, range(6)))

    assert len(set(job_ids)) == 1
    assert launch_count["n"] == 1

    # 3. Workflow mark_failed state transitions job to FAILED cleanly
    failed_out = handle_workflow_step(
        {"task": "mark_failed", "event_id": eid, "job_id": job_ids[0], "error": "Lambda timeout"},
        store=store,
    )
    assert failed_out["outcome"] == "FAILED"
    assert store.get_job(job_ids[0]).status.value == "FAILED"


def test_dynamodb_repository_conditional_expressions_via_botocore_stub() -> None:
    ddb = boto3.resource("dynamodb", region_name="ap-southeast-2")
    client = ddb.meta.client
    stubber = Stubber(client)

    repo = DynamoEventStore(table_name="shaadi-seating-dev", dynamodb_resource=ddb)
    ev = Event(event_id="evt-stub", organizer_id="org-1", name="Stub", event_date="2026-12-21")

    stubber.add_response(
        "put_item",
        {},
        expected_params={
            "TableName": "shaadi-seating-dev",
            "Item": ANY,
            "ConditionExpression": "attribute_not_exists(PK)",
        },
    )
    stubber.add_client_error(
        "update_item",
        service_error_code="ConditionalCheckFailedException",
        service_message="The conditional request failed",
    )

    with stubber:
        repo.create_event(ev)
        try:
            repo.bump_event_version("evt-stub", expected_version=1)
            assert False, "Expected ConflictError on ConditionalCheckFailedException"
        except ConflictError:
            pass

    from backend.models.domain import JobStatus, OptimizationJob, PlanMode, SeatingPlan, SolverStatus

    plan = SeatingPlan(
        event_id="evt-stub",
        plan_version=1,
        base_event_version=1,
        mode=PlanMode.INITIAL,
        solver_status=SolverStatus.OPTIMAL,
    )
    job = OptimizationJob(
        job_id="job-stub",
        event_id="evt-stub",
        organizer_id="org-1",
        snapshot_event_version=1,
        mode=PlanMode.INITIAL,
        status=JobStatus.SUCCEEDED,
        stage_message="Done",
    )
    stub2 = Stubber(client)
    stub2.add_response("transact_write_items", {}, expected_params={"TransactItems": ANY})
    with stub2:
        repo.publish(job, plan)
