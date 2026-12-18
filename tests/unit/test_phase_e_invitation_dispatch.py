"""Phase E verification tests: SES batch dispatch, duplicate prevention, failure retry, and delta seating updates."""

from __future__ import annotations

import json
from typing import Any

import boto3
from botocore.stub import Stubber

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
            "Authorization": "Bearer tok-e",
            "Content-Type": "application/json",
            **(headers or {}),
        },
        "body": json.dumps(body) if body is not None else "",
    }


def test_ses_batch_dispatch_dedup_retry_and_affected_only_reoptimization() -> None:
    store = InMemoryEventStore()
    user = VerifiedFirebaseUser(
        uid="org-e",
        email="org-e@example.com",
        email_verified=True,
        display_name="Org E",
        photo_url=None,
        sign_in_provider="google.com",
        providers=["google.com", "password"],
    )
    fb = FakeFirebaseAuth(user)
    launched: list[dict[str, Any]] = []
    ses = boto3.client("sesv2", region_name="ap-southeast-2")
    stub = Stubber(ses)
    email_svc = EmailService(store=store, ses_client=ses, sender_email="anantsaxena860@gmail.com")
    opt_svc = OptimizationService(
        store=store,
        workflow_starter=lambda arn, p: launched.append(p) or "arn:exec:e",
        state_machine_arn="arn:sm:e",
        email_service=email_svc,
    )

    with stub:
        stub.add_response("send_email", {"MessageId": "msg-onb"})
        handle_api_request(_req("POST", "/auth/onboarding/complete"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)
        stub.add_response("send_email", {"MessageId": "msg-ev"})
        ev = json.loads(
            handle_api_request(
                _req("POST", "/events", {"name": "Patel Reception", "event_date": "2026-12-28"}),
                store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
            )["body"]
        )
    eid = ev["event_id"]

    # Create 2 tables + Family FAM-P (2 combined + 1 individual) + Independent G4
    handle_api_request(_req("POST", f"/events/{eid}/tables", {"table_id": "T1", "name": "Cedar", "capacity": 4, "zone": "Warm"}), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)
    handle_api_request(_req("POST", f"/events/{eid}/tables", {"table_id": "T2", "name": "Lotus", "capacity": 4, "zone": "Hall"}), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)
    handle_api_request(_req("POST", f"/events/{eid}/guests", {"guest_id": "G1", "name": "Asha Patel", "family_id": "FAM-P", "email": "fam.patel@example.com", "is_family_representative": True}), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)
    handle_api_request(_req("POST", f"/events/{eid}/guests", {"guest_id": "G2", "name": "Raj Patel", "family_id": "FAM-P"}), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)
    handle_api_request(_req("POST", f"/events/{eid}/guests", {"guest_id": "G3", "name": "Neha Patel", "family_id": "FAM-P", "invite_individually": True, "email": "neha@example.com"}), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)
    handle_api_request(_req("POST", f"/events/{eid}/guests", {"guest_id": "G4", "name": "Karan Solo", "email": "karan@example.com"}), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)

    # Generate Plan v1 (NOT yet accepted/finalized) -> dispatch must be blocked!
    handle_api_request(_req("POST", f"/events/{eid}/optimize", {"mode": "INITIAL"}, {"Idempotency-Key": "e-opt-1"}), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)
    s1 = handle_workflow_step({**launched[0], "task": "validate_precheck"}, store=store)
    s2 = handle_workflow_step({**s1, "task": "solve"}, store=store)
    handle_workflow_step({**s2, "task": "verify_persist"}, store=store)

    before_final = handle_api_request(
        _req("POST", f"/events/{eid}/invitations/send", {"confirm_dispatch": True}),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    assert before_final["statusCode"] == 400

    # Accept / finalize Plan v1 -> zero auto-sent guest emails!
    with stub:
        stub.add_response("send_email", {"MessageId": "msg-acc-1"})
        handle_api_request(_req("POST", f"/events/{eid}/plans/1/accept"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)

    ov1 = json.loads(
        handle_api_request(_req("GET", f"/events/{eid}/invitations/recipients"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)["body"]
    )
    assert ov1["is_finalized"] is True
    assert ov1["stats"]["total_guests_covered"] == 4
    # 3 envelopes: IND:G3, IND:G4, FAM:FAM-P (G1+G2 combined without duplicates!)
    assert ov1["stats"]["individual_invitations"] == 2
    assert ov1["stats"]["family_invitations"] == 1
    assert ov1["stats"]["accepted_by_ses"] == 0

    # Explicit confirmation required
    no_conf = handle_api_request(
        _req("POST", f"/events/{eid}/invitations/send", {"confirm_dispatch": False}),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    assert no_conf["statusCode"] == 400

    # Dispatch batch: simulate G3, G4 succeeding and FAM:FAM-P hitting SES sandbox rejection!
    with stub:
        # Target order from resolve_invitation_targets: IND:G4, IND:G3, FAM:FAM-P
        stub.add_response("send_email", {"MessageId": "msg-g4"})
        stub.add_response("send_email", {"MessageId": "msg-g3"})
        stub.add_client_error("send_email", service_error_code="MessageRejected", service_message="Email address is not verified")
        sent1 = handle_api_request(
            _req("POST", f"/events/{eid}/invitations/send", {"confirm_dispatch": True, "dispatch_mode": "PENDING_AND_AFFECTED"}, {"Idempotency-Key": "batch-1"}),
            store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
        )
    assert sent1["statusCode"] == 200
    s1_body = json.loads(sent1["body"])
    assert s1_body["accepted"] == 2
    assert s1_body["failed"] == 1
    assert s1_body["overview"]["stats"]["failed_invitations"] == 1
    assert s1_body["overview"]["stats"]["confirmed_deliveries"] == 0

    # Repeated send request skips G3 & G4 cleanly without duplicate SES calls!
    dup_resp = handle_api_request(
        _req("POST", f"/events/{eid}/invitations/send", {"confirm_dispatch": True, "dispatch_mode": "PENDING_AND_AFFECTED"}, {"Idempotency-Key": "batch-2"}),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    assert json.loads(dup_resp["body"])["skipped"] == 2

    # Retry failed -> sends ONLY FAM:FAM-P cleanly!
    with stub:
        stub.add_response("send_email", {"MessageId": "msg-fam-retry"})
        retry_resp = handle_api_request(
            _req("POST", f"/events/{eid}/invitations/retry", {}),
            store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
        )
    assert retry_resp["statusCode"] == 200
    r_body = json.loads(retry_resp["body"])
    assert r_body["accepted"] == 1
    assert r_body["overview"]["stats"]["accepted_by_ses"] == 3
    assert r_body["overview"]["stats"]["failed_invitations"] == 0

    # Move G4 ONLY via Planner manual move -> Plan v2 finalized; ONLY G4 needs update!
    plan_v1 = store.get_plan(eid, 1)
    other_table = "T2" if plan_v1.assignments["G4"] == "T1" else "T1"
    handle_api_request(
        _req("POST", f"/events/{eid}/plans/active/move", {"guest_id": "G4", "target_table_id": other_table}),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    ov2 = json.loads(
        handle_api_request(_req("GET", f"/events/{eid}/invitations/recipients"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)["body"]
    )
    assert ov2["finalized_plan_version"] == 2
    assert ov2["stats"]["affected_updates"] == 1
    states = {r["target_key"]: r["dispatch_state"] for r in ov2["recipients"]}
    assert states["IND:G4"] == "UPDATE_NEEDED"
    assert states["IND:G3"] == "UNCHANGED_ALREADY_SENT"
    assert states["FAM:FAM-P"] == "UNCHANGED_ALREADY_SENT"

    # Dispatch AFFECTED_ONLY -> emails ONLY G4, skipping unaffected recipients!
    with stub:
        stub.add_response("send_email", {"MessageId": "msg-g4-update"})
        upd_resp = handle_api_request(
            _req("POST", f"/events/{eid}/invitations/send", {"confirm_dispatch": True, "dispatch_mode": "AFFECTED_ONLY"}),
            store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
        )
    upd_body = json.loads(upd_resp["body"])
    assert upd_body["accepted"] == 1
    assert upd_body["skipped"] == 2

    # Archive latest plan -> invitation history & invitations_sent_count remain preserved!
    arch_resp = json.loads(
        handle_api_request(_req("DELETE", f"/events/{eid}/plans/latest"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)["body"]
    )
    assert arch_resp["invitations_previously_sent"] >= 4
    assert len(store.list_invitation_records(eid)) == 4
