"""Phase D verification tests: default & custom invitation templates, S3 asset validation, privacy filters, and MIME test dispatch."""

from __future__ import annotations

import base64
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
            "Authorization": "Bearer tok-d",
            "Content-Type": "application/json",
            **(headers or {}),
        },
        "body": json.dumps(body) if body is not None else "",
    }


def _seed_event_with_split_family(finalize: bool = True):
    store = InMemoryEventStore()
    user = VerifiedFirebaseUser(
        uid="org-d",
        email="anantsaxena860@gmail.com",
        email_verified=True,
        display_name="Anant Host",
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
        workflow_starter=lambda arn, p: launched.append(p) or "arn:exec:d",
        state_machine_arn="arn:sm:d",
        email_service=email_svc,
    )

    with stub:
        stub.add_response("send_email", {"MessageId": "msg-welcome"})
        handle_api_request(_req("POST", "/auth/onboarding/complete"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)
        stub.add_response("send_email", {"MessageId": "msg-created"})
        ev = json.loads(
            handle_api_request(
                _req("POST", "/events", {"name": "Verma Winter Reception", "event_date": "2026-12-26", "venue": "Royal Courtyard"}),
                store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
            )["body"]
        )
    eid = ev["event_id"]

    handle_api_request(
        _req("POST", f"/events/{eid}/tables", {"table_id": "T1", "name": "Cedar Warm Table", "capacity": 2, "wheelchair_capacity": 1, "is_accessible": True, "warmth_rating": 5, "zone": "Warm Indoor"}),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    handle_api_request(
        _req("POST", f"/events/{eid}/tables", {"table_id": "T2", "name": "Jasmine Table", "capacity": 4, "zone": "General Hall"}),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )

    # Elder + wheelchair + VIP flags must NEVER leak into invitations!
    # Also force T1 & T2 split via MUST_SEPARATE on G1 and G2 inside FAM-V
    handle_api_request(
        _req("POST", f"/events/{eid}/guests", {
            "guest_id": "G1", "name": "Dadi Verma", "family_id": "FAM-V",
            "email": "verma.family@example.com", "is_family_representative": True,
            "age_category": "ELDER", "is_elderly": True, "requires_wheelchair": True, "mandatory_warmth": True,
        }),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    handle_api_request(
        _req("POST", f"/events/{eid}/guests", {
            "guest_id": "G2", "name": "Rohan Verma", "family_id": "FAM-V", "is_vip": True,
        }),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    handle_api_request(
        _req("POST", f"/events/{eid}/relationships", {
            "rel_id": "R1", "guest_a_id": "G1", "guest_b_id": "G2", "relation_type": "MUST_SEPARATE", "is_mandatory": True,
        }),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )

    handle_api_request(
        _req("POST", f"/events/{eid}/optimize", {"mode": "INITIAL"}, {"Idempotency-Key": "d-opt-1"}),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    s1 = handle_workflow_step({**launched[0], "task": "validate_precheck"}, store=store)
    s2 = handle_workflow_step({**s1, "task": "solve"}, store=store)
    handle_workflow_step({**s2, "task": "verify_persist"}, store=store)

    if finalize:
        with stub:
            stub.add_response("send_email", {"MessageId": "msg-accept"})
            handle_api_request(
                _req("POST", f"/events/{eid}/plans/1/accept"),
                store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
            )

    return store, fb, ses, stub, email_svc, opt_svc, eid


def test_preview_before_finalization_warns_and_never_leaks_sensitive_attributes() -> None:
    store, fb, _ses, _stub, email_svc, opt_svc, eid = _seed_event_with_split_family(finalize=False)

    prev = handle_api_request(
        _req("POST", f"/events/{eid}/invitations/preview", {"target_key": "FAM:FAM-V"}),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    assert prev["statusCode"] == 200
    body = json.loads(prev["body"])
    assert body["is_finalized"] is False
    assert body["warnings"]
    assert "NOT YET FINALIZED" in body["text_body"]

    # Both split family tables appear
    assert "Cedar Warm Table" in body["html_body"]
    assert "Jasmine Table" in body["html_body"]

    # Sensitive internal labels MUST NOT leak into invitation text or HTML
    combined = (body["html_body"] + "\n" + body["text_body"]).lower()
    for forbidden in ("must_separate", "elderly", "wheelchair", "mandatory_warmth", "vip", "seat number"):
        assert forbidden not in combined, f"Leaked forbidden term '{forbidden}'"


def test_custom_template_upload_validation_persistence_restore_and_mime_test_send() -> None:
    store, fb, _ses, stub, email_svc, opt_svc, eid = _seed_event_with_split_family(finalize=True)

    # 1. Invalid spoofed file (text claiming to be PNG) -> rejected 400
    bad_png = handle_api_request(
        _req("POST", f"/events/{eid}/invitations/template/upload", {
            "filename": "fake.png",
            "content_type": "image/png",
            "data_base64": base64.b64encode(b"<script>alert(1)</script>").decode("ascii"),
        }),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    assert bad_png["statusCode"] == 400

    # 2. Valid minimal PNG header + bytes -> stored cleanly without changing seating_fingerprint!
    fp_before = store.get_event(eid).finalized_seating_fingerprint
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    up = handle_api_request(
        _req("POST", f"/events/{eid}/invitations/template/upload", {
            "filename": "royal_card.png",
            "content_type": "image/png",
            "data_base64": base64.b64encode(png_bytes).decode("ascii"),
        }),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    assert up["statusCode"] == 200
    up_body = json.loads(up["body"])
    assert up_body["has_custom_template"] is True
    assert up_body["invitation_config"]["mode"] == "CUSTOM"

    # Seating plan MUST remain finalized & locked after custom upload + text edit!
    fp_after = store.get_event(eid).finalized_seating_fingerprint
    assert fp_after == fp_before

    # 3. Preview embeds custom asset alongside personalized seating
    prev = json.loads(
        handle_api_request(
            _req("POST", f"/events/{eid}/invitations/preview", {"target_key": "FAM:FAM-V"}),
            store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
        )["body"]
    )
    assert prev["is_finalized"] is True
    assert prev["custom_asset"]["filename"] == "royal_card.png"
    assert "data:image/png;base64," in prev["html_body"]

    # 4. Test dispatch uses Raw MIME email with attached/inline custom card
    with stub:
        stub.add_response("send_email", {"MessageId": "msg-test-raw"})
        test_send = handle_api_request(
            _req("POST", f"/events/{eid}/invitations/test-send", {
                "to_email": "anantsaxena860@gmail.com",
                "target_key": "FAM:FAM-V",
            }),
            store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
        )
        assert test_send["statusCode"] == 200
        assert json.loads(test_send["body"])["email_delivery"]["status"] == "ACCEPTED_BY_SES"

    # 5. Remove custom template & verify restore to DEFAULT cleanly
    removed = handle_api_request(
        _req("DELETE", f"/events/{eid}/invitations/template/custom"),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    assert removed["statusCode"] == 200
    rem_body = json.loads(removed["body"])
    assert rem_body["has_custom_template"] is False
    assert rem_body["invitation_config"]["mode"] == "DEFAULT"
