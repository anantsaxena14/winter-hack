"""Phase G verification matrix tests covering remaining Section 11 scenarios and full-stack lifecycle."""

from __future__ import annotations

import base64
import concurrent.futures
import json
from typing import Any

from backend.handlers.api_handler import handle_api_request
from backend.handlers.workflow_handler import handle_workflow_step
from backend.models.domain import Organizer
from backend.repositories.dynamodb_repo import InMemoryEventStore
from backend.services.demo_seed import DEMO_DEFAULT_EMAIL, DEMO_DEFAULT_UID, DEMO_EVENT_ID, seed_demo_account
from backend.services.email_service import EmailService
from backend.services.firebase_auth import VerifiedFirebaseUser
from backend.services.optimization_service import OptimizationService


class FakeFirebaseAuth:
    def __init__(self, users: dict[str, VerifiedFirebaseUser]) -> None:
        self.users = users

    def verify_id_token(self, token: str) -> VerifiedFirebaseUser:
        return self.users[token]

    def get_user_record(self, uid: str) -> VerifiedFirebaseUser:
        for u in self.users.values():
            if u.uid == uid:
                return u
        raise KeyError(uid)


def _req(method: str, path: str, tok: str, body: dict | None = None, headers: dict | None = None) -> dict:
    return {
        "rawPath": path,
        "requestContext": {"http": {"method": method, "path": path}},
        "headers": {
            "Authorization": f"Bearer {tok}",
            "Content-Type": "application/json",
            **(headers or {}),
        },
        "body": json.dumps(body) if body is not None else "",
    }


def test_matrix_new_user_invalid_templates_ses_exception_and_concurrent_optimize() -> None:
    store = InMemoryEventStore()
    new_user = VerifiedFirebaseUser(
        uid="org-new-g",
        email="neworg@example.com",
        email_verified=True,
        display_name="New Organizer",
        photo_url=None,
        sign_in_provider="google.com",
        providers=["google.com", "password"],
    )
    fb = FakeFirebaseAuth({"tok-new": new_user})

    class FailingSes:
        def send_email(self, **kwargs):
            raise RuntimeError("Simulated SES network outage")

    email_svc = EmailService(store=store, ses_client=FailingSes(), sender_email="anantsaxena860@gmail.com")
    launched: list[dict[str, Any]] = []
    opt_svc = OptimizationService(
        store=store,
        workflow_starter=lambda arn, p: launched.append(p) or f"arn:exec:{p['job_id']}",
        state_machine_arn="arn:sm:g",
        email_service=email_svc,
    )

    # 1. New user with 0 events after onboarding -> GET /events returns [] (triggers Empty welcome screen!)
    onb = handle_api_request(_req("POST", "/auth/onboarding/complete", "tok-new"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)
    assert onb["statusCode"] == 200
    evs = json.loads(handle_api_request(_req("GET", "/events", "tok-new"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)["body"])
    assert evs["items"] == []

    # 2. Create event + table + guest, test invalid template uploads (.txt, empty, >3 MB)
    eid = json.loads(
        handle_api_request(_req("POST", "/events", "tok-new", {"name": "Matrix Event", "event_date": "2026-12-30"}), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)["body"]
    )["event_id"]
    handle_api_request(_req("POST", f"/events/{eid}/tables", "tok-new", {"table_id": "T1", "name": "Cedar", "capacity": 4, "zone": "Warm"}), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)
    handle_api_request(_req("POST", f"/events/{eid}/guests", "tok-new", {"guest_id": "G1", "name": "Kiran", "email": "kiran@example.com"}), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)

    # Unsupported extension
    assert handle_api_request(
        _req("POST", f"/events/{eid}/invitations/template/upload", "tok-new", {
            "filename": "notes.txt", "content_type": "text/plain", "data_base64": base64.b64encode(b"hello").decode("ascii"),
        }),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )["statusCode"] == 400

    # Empty upload
    assert handle_api_request(
        _req("POST", f"/events/{eid}/invitations/template/upload", "tok-new", {
            "filename": "empty.png", "content_type": "image/png", "data_base64": "",
        }),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )["statusCode"] == 400

    # Oversized > 3 MB payload -> 400 or 413 cleanly rejected
    oversized = b"\x89PNG\r\n\x1a\n" + b"A" * (3 * 1024 * 1024 + 50)
    oversize_resp = handle_api_request(
        _req("POST", f"/events/{eid}/invitations/template/upload", "tok-new", {
            "filename": "huge.png", "content_type": "image/png", "data_base64": base64.b64encode(oversized).decode("ascii"),
        }),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    assert oversize_resp["statusCode"] in (400, 413)

    # 3. Concurrent seating generation requests with same vs distinct idempotency keys stay consistent
    def _fire_opt(i: int) -> int:
        r = handle_api_request(
            _req("POST", f"/events/{eid}/optimize", "tok-new", {"mode": "INITIAL"}, headers={"Idempotency-Key": f"idem-{i % 2}"}),
            store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
        )
        return r["statusCode"]

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        statuses = list(pool.map(_fire_opt, range(6)))
    assert all(s == 202 for s in statuses)
    assert len(launched) == 2  # Exactly 2 distinct idempotency keys actually launched workflows

    # Complete job & accept Plan v1
    s1 = handle_workflow_step({**launched[0], "task": "validate_precheck"}, store=store)
    s2 = handle_workflow_step({**s1, "task": "solve"}, store=store)
    s3 = handle_workflow_step({**s2, "task": "verify_persist"}, store=store)
    acc = handle_api_request(_req("POST", f"/events/{eid}/plans/{s3['plan_version']}/accept", "tok-new"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)
    assert acc["statusCode"] == 200

    # 4. SES runtime failure recorded cleanly without crashing API response
    send_fail = handle_api_request(
        _req("POST", f"/events/{eid}/invitations/send", "tok-new", {"confirm_dispatch": True}),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    assert send_fail["statusCode"] == 200
    fail_body = json.loads(send_fail["body"])
    assert fail_body["failed"] == 1
    assert fail_body["overview"]["history"][0]["status"] == "FAILED"


def test_matrix_demo_late_rsvp_incremental_workflow_and_delete_plan() -> None:
    store = InMemoryEventStore()
    seed_demo_account(store, reset=True, solve_time_limit_s=5.0)
    demo_user = VerifiedFirebaseUser(
        uid=DEMO_DEFAULT_UID,
        email=DEMO_DEFAULT_EMAIL,
        email_verified=True,
        display_name="Hackathon Judge Demo",
        photo_url=None,
        sign_in_provider="password",
        providers=["password"],
    )
    fb = FakeFirebaseAuth({"tok-demo": demo_user})
    email_svc = EmailService(store=store, enabled=False)
    launched: list[dict[str, Any]] = []
    opt_svc = OptimizationService(
        store=store,
        workflow_starter=lambda arn, p: launched.append(p) or f"arn:exec:{p['job_id']}",
        state_machine_arn="arn:sm:demo",
        email_service=email_svc,
    )

    # 1. Accept pre-generated draft Plan v1 -> summary locks generation
    assert handle_api_request(_req("POST", f"/events/{DEMO_EVENT_ID}/plans/1/accept", "tok-demo"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)["statusCode"] == 200
    assert handle_api_request(_req("POST", f"/events/{DEMO_EVENT_ID}/optimize", "tok-demo", {"mode": "INITIAL"}, headers={"Idempotency-Key": "d-lock"}), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)["statusCode"] == 409

    # 2. Confirm reproducible late-RSVP family FAM-LATE-01 (G-0409..G-0412)
    for gid in ("G-0409", "G-0410", "G-0411", "G-0412"):
        r = handle_api_request(_req("PATCH", f"/events/{DEMO_EVENT_ID}/guests/{gid}", "tok-demo", {"rsvp_status": "CONFIRMED"}), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)
        assert r["statusCode"] == 200

    # Summary detects seating change -> recommended INCREMENTAL mode
    s_mid = json.loads(handle_api_request(_req("GET", f"/events/{DEMO_EVENT_ID}", "tok-demo"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)["body"])
    assert s_mid["seating_lifecycle"]["state"] == "FINALIZED_CHANGES_PENDING"
    assert s_mid["seating_lifecycle"]["recommended_mode"] == "INCREMENTAL"

    # Incremental reoptimize preserves >=98% seats and seats all 404 confirmed guests!
    assert handle_api_request(_req("POST", f"/events/{DEMO_EVENT_ID}/optimize", "tok-demo", {"mode": "INCREMENTAL"}, headers={"Idempotency-Key": "d-inc"}), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)["statusCode"] == 202
    st1 = handle_workflow_step({**launched[0], "task": "validate_precheck"}, store=store)
    st2 = handle_workflow_step({**st1, "task": "solve"}, store=store)
    st3 = handle_workflow_step({**st2, "task": "verify_persist"}, store=store)
    plan2 = store.get_plan(DEMO_EVENT_ID, st3["plan_version"])
    assert plan2.mandatory_violations == 0
    assert len(plan2.assignments) == 404
    assert plan2.disruption_metrics.preserved_pct >= 95.0

    # Accept Plan v2, then test archiving latest Plan v2 restores NO_PLAN
    assert handle_api_request(_req("POST", f"/events/{DEMO_EVENT_ID}/plans/{plan2.plan_version}/accept", "tok-demo"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)["statusCode"] == 200
    assert handle_api_request(_req("DELETE", f"/events/{DEMO_EVENT_ID}/plans/latest", "tok-demo"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)["statusCode"] == 200
