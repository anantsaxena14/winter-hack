"""Phase 10B tests for Firebase Auth onboarding guard, password reset hardening, and SES email reliability."""

from __future__ import annotations

import json
import logging
from typing import Any

import boto3
from botocore.stub import ANY, Stubber

from backend.handlers.api_handler import handle_api_request
from backend.handlers.authorizer_handler import handle_authorizer
from backend.repositories.dynamodb_repo import InMemoryEventStore
from backend.services.email_service import EmailService
from backend.services.email_templates import TEMPLATE_NAMES, render_email_template
from backend.services.firebase_auth import FirebaseAuthError, VerifiedFirebaseUser
from backend.services.observability import logger as shaadi_logger
from backend.services.optimization_service import OptimizationService


class FakeFirebaseAuth:
    def __init__(self) -> None:
        self.tokens: dict[str, VerifiedFirebaseUser] = {}
        self.records: dict[str, VerifiedFirebaseUser] = {}
        self.email_to_uid: dict[str, str] = {}

    def verify_id_token(self, id_token: str) -> VerifiedFirebaseUser:
        if id_token not in self.tokens:
            raise FirebaseAuthError("Invalid token")
        return self.tokens[id_token]

    def get_user_record(self, uid: str) -> VerifiedFirebaseUser:
        if uid not in self.records:
            raise FirebaseAuthError("Unknown user")
        return self.records[uid]

    def generate_password_reset_link(self, email: str, continue_url: str) -> tuple[str, str] | None:
        uid = self.email_to_uid.get(email.strip().lower())
        if not uid:
            return None
        return f"{continue_url}?mode=resetPassword&oobCode=secret-oob-code-999", uid

    def mark_email_verified(self, uid: str) -> None:
        rec = self.records.get(uid)
        if rec:
            rec.email_verified = True


def _bearer_event(method: str, path: str, token: str | None = None, body: Any = None, headers: dict[str, str] | None = None) -> dict[str, Any]:
    hdrs = dict(headers or {})
    if token:
        hdrs["Authorization"] = f"Bearer {token}"
    return {
        "rawPath": path,
        "requestContext": {"http": {"method": method, "path": path}},
        "headers": hdrs,
        "body": json.dumps(body) if body is not None else "",
    }


def test_all_eight_email_templates_render_and_escape_html_xss() -> None:
    for name in TEMPLATE_NAMES:
        subject, html_body, text_body = render_email_template(
            name,
            {
                "organizer_name": '<script>alert("xss")</script>Anant',
                "email": "anantsaxena860@gmail.com",
                "reset_link": "https://main.d1qb2aqi9nou91.amplifyapp.com/#reset-password?oobCode=abc",
                "event_name": '<img src=x onerror="evil()">Winter Gala',
                "event_date": "2026-12-22",
                "venue": "Heritage Hall",
                "guest_name": "<b>Dadi</b>",
                "plan_version": 2,
                "solver_status": "OPTIMAL",
                "seated_count": 400,
                "confirmed_count": 400,
                "satisfaction_score": 88.5,
                "preserved_pct": 99.5,
                "moved_guests": 2,
                "change_summary": "Moved 2 guests cleanly",
            },
        )
        assert subject
        assert "#F7F6F0" in html_body
        assert "#657C68" in html_body
        assert "<script>" not in html_body
        assert "<img" not in html_body
        assert "<b>" not in html_body
        if name in {"welcome", "password_changed"}:
            assert "&lt;script&gt;" in html_body
        if name in {"event_created", "optimization_completed", "rsvp_invitation", "arrangement_updated", "final_plan_confirmation"}:
            assert "&lt;img" in html_body
        assert text_body.strip()


def test_ses_delivery_idempotency_rate_limit_and_non_blocking_failure() -> None:
    store = InMemoryEventStore()
    ses = boto3.client("sesv2", region_name="ap-southeast-2")
    stub = Stubber(ses)
    stub.add_response(
        "send_email",
        {"MessageId": "ses-msg-001"},
        expected_params={
            "FromEmailAddress": "Shaadi Seating Solver <anantsaxena860@gmail.com>",
            "Destination": {"ToAddresses": ["anantsaxena860@gmail.com"]},
            "Content": ANY,
        },
    )
    stub.add_client_error("send_email", service_error_code="MessageRejected", service_message="Email address is not verified")

    svc = EmailService(store=store, ses_client=ses, sender_email="anantsaxena860@gmail.com", sender_name="Shaadi Seating Solver")
    with stub:
        r1 = svc.send_transactional(
            to_email="anantsaxena860@gmail.com",
            template_name="welcome",
            context={"organizer_name": "Anant", "email": "anantsaxena860@gmail.com"},
            idempotency_key="welcome:uid-1",
            rate_limit_scope="test_scope",
            rate_limit_max=3,
        )
        assert r1.status == "ACCEPTED_BY_SES"
        assert r1.ses_message_id == "ses-msg-001"

        # Duplicate idempotency key skips without calling SES
        r2 = svc.send_transactional(
            to_email="anantsaxena860@gmail.com",
            template_name="welcome",
            context={"organizer_name": "Anant", "email": "anantsaxena860@gmail.com"},
            idempotency_key="welcome:uid-1",
            rate_limit_scope="test_scope",
            rate_limit_max=3,
        )
        assert r2.status == "SKIPPED_DUPLICATE"

        # Next call hits SES MessageRejected -> non-blocking FAILED status
        r3 = svc.send_transactional(
            to_email="anantsaxena860@gmail.com",
            template_name="event_created",
            context={"event_name": "Test"},
            idempotency_key="ev:2",
            rate_limit_scope="test_scope",
            rate_limit_max=3,
        )
        assert r3.status == "FAILED"

        # 4th call within window hits rate limit without calling SES
        r4 = svc.send_transactional(
            to_email="anantsaxena860@gmail.com",
            template_name="event_created",
            context={"event_name": "Test 2"},
            idempotency_key="ev:3",
            rate_limit_scope="test_scope",
            rate_limit_max=3,
        )
        assert r4.status == "RATE_LIMITED"


def test_firebase_authorizer_onboarding_guard_and_forgot_password_hardening(caplog) -> None:
    store = InMemoryEventStore()
    fb = FakeFirebaseAuth()
    ses = boto3.client("sesv2", region_name="ap-southeast-2")
    stub = Stubber(ses)
    # 1 welcome email + 1 password_reset email + 1 event_created email + 1 invitation email
    for idx in range(4):
        stub.add_response("send_email", {"MessageId": f"msg-{idx}"})
    email_svc = EmailService(store=store, ses_client=ses, sender_email="anantsaxena860@gmail.com")
    opt_svc = OptimizationService(store, email_service=email_svc)

    # User A: unauthorized password-only account (no Google sign-in!)
    pw_only = VerifiedFirebaseUser(
        uid="uid-pw-only",
        email="rogue@example.com",
        email_verified=True,
        display_name="Rogue",
        photo_url=None,
        sign_in_provider="password",
        providers=["password"],
    )
    fb.tokens["tok-pw-only"] = pw_only
    fb.records["uid-pw-only"] = pw_only

    assert handle_authorizer({"headers": {}}, firebase_auth=fb) == {"isAuthorized": False}
    auth_ok = handle_authorizer({"headers": {"Authorization": "Bearer tok-pw-only"}}, firebase_auth=fb)
    assert auth_ok["isAuthorized"] is True

    # Unverified password-only user MUST still fail authorizer
    fb.tokens["tok-pw-unverified"] = VerifiedFirebaseUser(
        uid="uid-pw-unv",
        email="unv@example.com",
        email_verified=False,
        display_name="Unv",
        photo_url=None,
        sign_in_provider="password",
        providers=["password"],
    )
    assert handle_authorizer({"headers": {"Authorization": "Bearer tok-pw-unverified"}}, firebase_auth=fb) == {"isAuthorized": False}

    # Google-linked user whose email_verified flipped false during linkWithCredential STILL passes
    fb.tokens["tok-g-linked-unv"] = VerifiedFirebaseUser(
        uid="uid-g-unv",
        email="g@example.com",
        email_verified=False,
        display_name="G",
        photo_url=None,
        sign_in_provider="google.com",
        providers=["google.com", "password"],
    )
    assert handle_authorizer({"headers": {"Authorization": "Bearer tok-g-linked-unv"}}, firebase_auth=fb)["isAuthorized"] is True

    me_rogue = handle_api_request(_bearer_event("GET", "/auth/me", "tok-pw-only"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)
    assert me_rogue["statusCode"] == 200
    assert json.loads(me_rogue["body"])["eligible"] is False

    complete_rogue = handle_api_request(_bearer_event("POST", "/auth/onboarding/complete", "tok-pw-only"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)
    assert complete_rogue["statusCode"] == 403

    events_rogue = handle_api_request(_bearer_event("GET", "/events", "tok-pw-only"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)
    assert events_rogue["statusCode"] == 403
    assert json.loads(events_rogue["body"])["error"]["code"] == "ONBOARDING_REQUIRED"

    # User B: Google Sign-In first -> incomplete onboarding resumed on next login -> link password -> complete!
    google_only = VerifiedFirebaseUser(
        uid="uid-anant",
        email="anantsaxena860@gmail.com",
        email_verified=True,
        display_name="Anant",
        photo_url="https://example.com/p.png",
        sign_in_provider="google.com",
        providers=["google.com"],
    )
    fb.tokens["tok-anant"] = google_only
    fb.records["uid-anant"] = google_only
    fb.email_to_uid["anantsaxena860@gmail.com"] = "uid-anant"

    me_new = json.loads(handle_api_request(_bearer_event("GET", "/auth/me", "tok-anant"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)["body"])
    assert me_new["eligible"] is True
    assert me_new["onboarding_completed"] is False
    assert me_new["needs_password_setup"] is True

    # Before password link, events route still blocked (403 ONBOARDING_REQUIRED)
    blocked_ev = handle_api_request(_bearer_event("GET", "/events", "tok-anant"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)
    assert blocked_ev["statusCode"] == 403

    # Cannot complete onboarding until password is linked on same UID
    not_linked = handle_api_request(_bearer_event("POST", "/auth/onboarding/complete", "tok-anant"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)
    assert not_linked["statusCode"] == 400

    with stub:
        # Link password on the SAME UID uid-anant
        linked = VerifiedFirebaseUser(
            uid="uid-anant",
            email="anantsaxena860@gmail.com",
            email_verified=True,
            display_name="Anant",
            photo_url="https://example.com/p.png",
            sign_in_provider="google.com",
            providers=["google.com", "password"],
        )
        fb.records["uid-anant"] = linked
        fb.tokens["tok-anant"] = linked

        comp = handle_api_request(_bearer_event("POST", "/auth/onboarding/complete", "tok-anant"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)
        assert comp["statusCode"] == 200
        comp_body = json.loads(comp["body"])
        assert comp_body["profile"]["organizer_id"] == "uid-anant"
        assert comp_body["profile"]["onboarding_completed"] is True
        assert comp_body["welcome_email"]["status"] == "ACCEPTED_BY_SES"

        # Returning login skips password setup
        me_done = json.loads(handle_api_request(_bearer_event("GET", "/auth/me", "tok-anant"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)["body"])
        assert me_done["onboarding_completed"] is True
        assert me_done["needs_password_setup"] is False

        # Forgot password: unknown email vs valid email return identical generic response, never log reset code!
        caplog.set_level(logging.INFO)
        shaadi_logger.propagate = True
        r_unknown = handle_api_request(_bearer_event("POST", "/auth/forgot-password", body={"email": "nobody@example.com"}), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)
        r_known = handle_api_request(_bearer_event("POST", "/auth/forgot-password", body={"email": "anantsaxena860@gmail.com"}), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)
        assert r_unknown["statusCode"] == 200
        assert r_known["statusCode"] == 200
        assert r_unknown["body"] == r_known["body"]
        assert "secret-oob-code-999" not in caplog.text

        # Create event (triggers event_created SES email) & send RSVP invitation
        ev_resp = handle_api_request(_bearer_event("POST", "/events", "tok-anant", body={"name": "Mehta Reception", "event_date": "2026-12-22"}), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)
        assert ev_resp["statusCode"] == 201
        eid = json.loads(ev_resp["body"])["event_id"]

        inv_resp = handle_api_request(
            _bearer_event(
                "POST",
                f"/events/{eid}/invitations/send",
                "tok-anant",
                body={"recipients": [{"email": "anantsaxena860@gmail.com", "guest_name": "Anant"}]},
                headers={"Idempotency-Key": "inv-batch-1"},
            ),
            store=store,
            opt_service=opt_svc,
            firebase_auth=fb,
            email_service=email_svc,
        )
        assert inv_resp["statusCode"] == 200
        assert json.loads(inv_resp["body"])["accepted"] == 1
