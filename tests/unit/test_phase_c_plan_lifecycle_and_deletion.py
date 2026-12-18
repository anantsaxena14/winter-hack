"""Phase C verification tests: finalized plan fingerprinting, lock enforcement, and soft-delete archival."""

from __future__ import annotations

import json
from typing import Any

from backend.handlers.api_handler import handle_api_request
from backend.handlers.workflow_handler import handle_workflow_step
from backend.repositories.dynamodb_repo import InMemoryEventStore
from backend.services.email_service import EmailService
from backend.services.firebase_auth import VerifiedFirebaseUser
from backend.services.optimization_service import OptimizationService


class FakeFirebaseAuth:
    def __init__(self, user: VerifiedFirebaseUser) -> None:
        self.user = user

    def verify_id_token(self, token: str) -> VerifiedFirebaseUser:
        return self.user

    def get_user_record(self, uid: str) -> VerifiedFirebaseUser:
        return self.user


def _req(method: str, path: str, body: dict | None = None, headers: dict | None = None) -> dict:
    return {
        "rawPath": path,
        "requestContext": {"http": {"method": method, "path": path}},
        "headers": {
            "Authorization": "Bearer tok-c",
            "Content-Type": "application/json",
            **(headers or {}),
        },
        "body": json.dumps(body) if body is not None else "",
    }


def _setup_finalized_event():
    store = InMemoryEventStore()
    user = VerifiedFirebaseUser(
        uid="org-c",
        email="orgc@example.com",
        email_verified=True,
        display_name="Org C",
        photo_url=None,
        sign_in_provider="google.com",
        providers=["google.com", "password"],
    )
    fb = FakeFirebaseAuth(user)
    launched: list[dict[str, Any]] = []
    email_svc = EmailService(store=store, enabled=False)
    opt_svc = OptimizationService(
        store=store,
        workflow_starter=lambda arn, payload: launched.append(payload) or "arn:exec:c",
        state_machine_arn="arn:sm:c",
        email_service=email_svc,
    )

    handle_api_request(_req("POST", "/auth/onboarding/complete"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)
    ev = json.loads(
        handle_api_request(
            _req("POST", "/events", {"name": "Sharma Reception", "event_date": "2026-12-23"}),
            store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
        )["body"]
    )
    eid = ev["event_id"]

    for tid in ("T1", "T2"):
        handle_api_request(
            _req("POST", f"/events/{eid}/tables", {"table_id": tid, "name": tid, "capacity": 5, "zone": "Warm"}),
            store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
        )
    for idx in range(4):
        handle_api_request(
            _req("POST", f"/events/{eid}/guests", {"guest_id": f"G{idx}", "name": f"Guest {idx}", "email": f"g{idx}@example.com"}),
            store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
        )

    # Initial optimization + workflow completion + accept v1
    r_opt = handle_api_request(
        _req("POST", f"/events/{eid}/optimize", {"mode": "INITIAL"}, {"Idempotency-Key": "c-init-1"}),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    assert r_opt["statusCode"] == 202
    s1 = handle_workflow_step({**launched[0], "task": "validate_precheck"}, store=store)
    s2 = handle_workflow_step({**s1, "task": "solve"}, store=store)
    s3 = handle_workflow_step({**s2, "task": "verify_persist"}, store=store)
    assert s3["plan_version"] == 1

    acc = handle_api_request(
        _req("POST", f"/events/{eid}/plans/1/accept"),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    assert acc["statusCode"] == 200
    return store, fb, email_svc, opt_svc, launched, eid


def test_finalized_plan_locks_generation_ignores_email_edits_and_unlocks_on_seating_change() -> None:
    store, fb, email_svc, opt_svc, launched, eid = _setup_finalized_event()

    # 1. Finalized with zero changes -> summary shows FINALIZED_LOCKED and POST /optimize returns 409
    summary_1 = json.loads(
        handle_api_request(_req("GET", f"/events/{eid}"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)["body"]
    )
    assert summary_1["seating_lifecycle"]["state"] == "FINALIZED_LOCKED"
    assert summary_1["seating_lifecycle"]["can_generate_plan"] is False

    blocked = handle_api_request(
        _req("POST", f"/events/{eid}/optimize", {"mode": "INITIAL"}, {"Idempotency-Key": "c-blocked-1"}),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    assert blocked["statusCode"] == 409

    # 2. Email-only / invite_individually / event title edit MUST NOT unlock or mark seating stale
    handle_api_request(
        _req("PATCH", f"/events/{eid}/guests/G0", {"email": "updated0@example.com", "invite_individually": True}),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    cur_ev = store.get_event(eid)
    handle_api_request(
        _req("PATCH", f"/events/{eid}", {"name": "Sharma Grand Reception", "expected_event_version": cur_ev.event_version}),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )

    summary_after_email = json.loads(
        handle_api_request(_req("GET", f"/events/{eid}"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)["body"]
    )
    assert summary_after_email["seating_lifecycle"]["state"] == "FINALIZED_LOCKED"
    assert summary_after_email["seating_lifecycle"]["seating_changed"] is False

    still_blocked = handle_api_request(
        _req("POST", f"/events/{eid}/optimize", {"mode": "INITIAL"}, {"Idempotency-Key": "c-blocked-2"}),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    assert still_blocked["statusCode"] == 409

    # 3. Seating-relevant edit (RSVP change) transitions to FINALIZED_CHANGES_PENDING while keeping v1 active
    handle_api_request(
        _req("PATCH", f"/events/{eid}/guests/G1", {"rsvp_status": "CANCELLED"}),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    summary_after_rsvp = json.loads(
        handle_api_request(_req("GET", f"/events/{eid}"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)["body"]
    )
    assert summary_after_rsvp["seating_lifecycle"]["state"] == "FINALIZED_CHANGES_PENDING"
    assert summary_after_rsvp["seating_lifecycle"]["can_generate_plan"] is True
    assert summary_after_rsvp["seating_lifecycle"]["recommended_mode"] == "INCREMENTAL"
    assert summary_after_rsvp["event"]["accepted_plan_version"] == 1

    reopt = handle_api_request(
        _req("POST", f"/events/{eid}/optimize", {"mode": "INCREMENTAL"}, {"Idempotency-Key": "c-reopt-1"}),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    assert reopt["statusCode"] == 202


def test_delete_latest_plan_archives_cleanly_preserves_data_and_restores_generate() -> None:
    store, fb, email_svc, opt_svc, launched, eid = _setup_finalized_event()

    # Simulate invitations already recorded against finalized plan
    ev = store.get_event(eid)
    ev.invitations_sent_count = 3
    store.events[eid] = ev

    del_resp = handle_api_request(
        _req("DELETE", f"/events/{eid}/plans/latest"),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    assert del_resp["statusCode"] == 200
    del_body = json.loads(del_resp["body"])
    assert del_body["archived_plan_version"] == 1
    assert del_body["was_finalized"] is True
    assert del_body["invitations_previously_sent"] == 3
    assert del_body["event"]["accepted_plan_version"] is None

    # Active plans list is now empty, while archived plan remains stored with audit record
    active_plans = json.loads(
        handle_api_request(_req("GET", f"/events/{eid}/plans"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)["body"]
    )
    assert active_plans["items"] == []
    assert store.plans[eid][1].is_deleted is True
    assert store.plans[eid][1].status == "ARCHIVED"
    assert any(a.action == "ARCHIVE_PLAN" for a in store.audits[eid])

    # Guests & tables preserved intact!
    assert len(store.list_all_guests(eid)) == 4
    assert len(store.list_tables(eid)) == 2

    # Summary restores NO_PLAN / Generate Seating Plan and never reuses deleted v1 (next is v2)
    summary_restored = json.loads(
        handle_api_request(_req("GET", f"/events/{eid}"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)["body"]
    )
    assert summary_restored["seating_lifecycle"]["state"] == "NO_PLAN"
    assert summary_restored["seating_lifecycle"]["can_generate_plan"] is True

    regen = handle_api_request(
        _req("POST", f"/events/{eid}/optimize", {"mode": "INITIAL"}, {"Idempotency-Key": "c-regen-1"}),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    assert regen["statusCode"] == 202
    s1 = handle_workflow_step({**launched[1], "task": "validate_precheck"}, store=store)
    s2 = handle_workflow_step({**s1, "task": "solve"}, store=store)
    s3 = handle_workflow_step({**s2, "task": "verify_persist"}, store=store)
    assert s3["plan_version"] == 2
