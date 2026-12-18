"""Phase B verification tests for guest emails, invite_individually, family representatives, and dynamic revalidation."""

from __future__ import annotations

import json

import pytest

from backend.handlers.api_handler import handle_api_request
from backend.repositories.dynamodb_repo import InMemoryEventStore
from backend.services.email_service import EmailService
from backend.services.firebase_auth import VerifiedFirebaseUser
from backend.services.optimization_service import OptimizationService
from backend.validators.input_validator import (
    evaluate_event_invitation_readiness,
    evaluate_guest_email_requirement,
    export_guests_csv,
    parse_guests_csv,
)
from solver.models import Guest, RsvpStatus


class FakeFirebaseAuth:
    def __init__(self, user: VerifiedFirebaseUser) -> None:
        self.user = user

    def verify_id_token(self, token: str) -> VerifiedFirebaseUser:
        return self.user

    def get_user_record(self, uid: str) -> VerifiedFirebaseUser:
        return self.user


def _authed_req(method: str, path: str, body: dict | None = None) -> dict:
    return {
        "requestContext": {"http": {"method": method, "path": path}},
        "headers": {"Authorization": "Bearer test-tok", "Content-Type": "application/json"},
        "body": json.dumps(body) if body is not None else "",
    }


def _bootstrap_organizer_and_event():
    store = InMemoryEventStore()
    user = VerifiedFirebaseUser(
        uid="org-b",
        email="org@example.com",
        email_verified=True,
        display_name="Org B",
        photo_url=None,
        sign_in_provider="google.com",
        providers=["google.com", "password"],
    )
    fb = FakeFirebaseAuth(user)
    email_svc = EmailService(store=store, enabled=False)
    opt_svc = OptimizationService(store=store, email_service=email_svc)

    handle_api_request(_authed_req("POST", "/auth/onboarding/complete"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)
    ev = json.loads(
        handle_api_request(
            _authed_req("POST", "/events", {"name": "Winter Gala", "event_date": "2026-12-22"}),
            store=store,
            opt_service=opt_svc,
            firebase_auth=fb,
            email_service=email_svc,
        )["body"]
    )
    return store, fb, email_svc, opt_svc, ev["event_id"]


def test_email_requirement_and_readiness_rules() -> None:
    # 1. Independent guest without email -> required / not ready
    g_single = Guest(guest_id="G1", name="Aarav")
    req, reason = evaluate_guest_email_requirement(g_single, [])
    assert req is True
    assert "not in a family" in reason.lower()
    r1 = evaluate_event_invitation_readiness([g_single])
    assert r1["ready"] is False
    assert r1["blocking_guest_ids"] == ["G1"]

    # 2. Single-member family without email -> required / not ready
    g_solo_fam = Guest(guest_id="G2", name="Meera", family_id="FAM-SOLO")
    req2, _ = evaluate_guest_email_requirement(g_solo_fam, [])
    assert req2 is True
    r2 = evaluate_event_invitation_readiness([g_solo_fam])
    assert r2["ready"] is False

    # 3. Family with one representative having valid email + combined member without email -> READY
    rep = Guest(guest_id="G3", name="Priya", family_id="FAM-A", email="priya@example.com", is_family_representative=True)
    kid = Guest(guest_id="G4", name="Rohan", family_id="FAM-A", email=None)
    req_kid, kid_reason = evaluate_guest_email_requirement(kid, [rep, kid])
    assert req_kid is False
    assert "representative" in kid_reason.lower()
    r3 = evaluate_event_invitation_readiness([rep, kid])
    assert r3["ready"] is True
    assert r3["families"][0]["representative_guest_id"] == "G3"

    # 4. Family with mixed invite_individually (missing email blocks even when rep exists)
    indiv_no_email = Guest(guest_id="G5", name="Kabir", family_id="FAM-A", invite_individually=True, email=None)
    r4 = evaluate_event_invitation_readiness([rep, kid, indiv_no_email])
    assert r4["ready"] is False
    assert r4["blocking_guest_ids"] == ["G5"]

    # 5. All family members invited individually -> ready with no representative required
    i1 = Guest(guest_id="G6", name="Dia", family_id="FAM-IND", invite_individually=True, email="dia@example.com")
    i2 = Guest(guest_id="G7", name="Dev", family_id="FAM-IND", invite_individually=True, email="dev@example.com")
    r5 = evaluate_event_invitation_readiness([i1, i2])
    assert r5["ready"] is True
    assert r5["families"][0]["mode"] == "ALL_INDIVIDUAL"
    assert r5["families"][0]["representative_guest_id"] is None

    # 6. Family with no eligible combined recipient (individual member has email, combined members do not) -> NOT ready
    comb_no_email = Guest(guest_id="G8", name="Sunita", family_id="FAM-BAD", email=None)
    comb_no_email2 = Guest(guest_id="G9", name="Ramesh", family_id="FAM-BAD", email=None)
    indiv_with_email = Guest(guest_id="G10", name="Maya", family_id="FAM-BAD", invite_individually=True, email="maya@example.com")
    r6 = evaluate_event_invitation_readiness([comb_no_email, comb_no_email2, indiv_with_email])
    assert r6["ready"] is False
    assert len(r6["family_issues"]) == 1
    assert r6["family_issues"][0]["family_id"] == "FAM-BAD"

    # 7. Shared / duplicate email allowed but flagged as warning
    dup1 = Guest(guest_id="G11", name="Anil", email="shared@example.com")
    dup2 = Guest(guest_id="G12", name="Neha", email="shared@example.com")
    r7 = evaluate_event_invitation_readiness([dup1, dup2])
    assert r7["ready"] is True
    assert len(r7["duplicate_email_warnings"]) == 1
    assert "shared@example.com" in r7["duplicate_email_warnings"][0]["email"]


def test_csv_roundtrip_with_email_and_invite_flags() -> None:
    raw_csv = (
        "guest_id,name,email,family_id,invite_individually,is_family_representative,rsvp_status\n"
        "G-1,Priya,priya@example.com,FAM-1,false,true,CONFIRMED\n"
        "G-2,Rohan,,FAM-1,false,false,CONFIRMED\n"
        "G-3,Kiran,kiran@example.com,FAM-1,true,false,PENDING\n"
    )
    guests, errors = parse_guests_csv(raw_csv)
    assert errors == []
    assert len(guests) == 3
    assert guests[0].is_family_representative is True
    assert guests[2].invite_individually is True

    exported = export_guests_csv(guests)
    assert "email" in exported
    assert "invite_individually" in exported
    assert "is_family_representative" in exported
    reparsed, errs2 = parse_guests_csv(exported)
    assert errs2 == []
    assert [g.invite_individually for g in reparsed] == [False, False, True]


def test_api_draft_blocking_representative_switch_and_removal_revalidation() -> None:
    store, fb, email_svc, opt_svc, eid = _bootstrap_organizer_and_event()

    # Enforce validation rejects missing email for single guest
    bad = handle_api_request(
        _authed_req("POST", f"/events/{eid}/guests", {
            "guest_id": "G1",
            "name": "Solo Guest",
            "enforce_email_validation": True,
        }),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    assert bad["statusCode"] == 400

    # Save explicitly as draft -> succeeds cleanly, but readiness is False and /invitations/send is blocked!
    draft = handle_api_request(
        _authed_req("POST", f"/events/{eid}/guests", {
            "guest_id": "G1",
            "name": "Solo Guest",
            "save_as_draft": True,
        }),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    assert draft["statusCode"] == 201
    assert json.loads(draft["body"])["invitation_readiness"]["ready"] is False

    blocked_send = handle_api_request(
        _authed_req("POST", f"/events/{eid}/invitations/send", {}),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    assert blocked_send["statusCode"] == 400

    # Fix G1 into FAM-1 and add G2 with representative email
    handle_api_request(
        _authed_req("PATCH", f"/events/{eid}/guests/G1", {"family_id": "FAM-1"}),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    g2_resp = handle_api_request(
        _authed_req("POST", f"/events/{eid}/guests", {
            "guest_id": "G2",
            "name": "Rep Two",
            "family_id": "FAM-1",
            "email": "rep2@example.com",
            "is_family_representative": True,
        }),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    assert json.loads(g2_resp["body"])["invitation_readiness"]["ready"] is True

    # Delete representative G2 -> automatic revalidation marks G1 (now single-member family without email) as incomplete!
    del_resp = handle_api_request(
        _authed_req("DELETE", f"/events/{eid}/guests/G2"),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    del_readiness = json.loads(del_resp["body"])["invitation_readiness"]
    assert del_readiness["ready"] is False
    assert del_readiness["blocking_guest_ids"] == ["G1"]

    # Add two guests with emails and switch representative via PATCH /families/{fam}/representative
    handle_api_request(
        _authed_req("PATCH", f"/events/{eid}/guests/G1", {"email": "g1@example.com"}),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    handle_api_request(
        _authed_req("POST", f"/events/{eid}/guests", {
            "guest_id": "G3",
            "name": "New Rep",
            "family_id": "FAM-1",
            "email": "g3@example.com",
        }),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    rep_switch = handle_api_request(
        _authed_req("PATCH", f"/events/{eid}/families/FAM-1/representative", {"guest_id": "G3"}),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    assert rep_switch["statusCode"] == 200
    assert json.loads(rep_switch["body"])["representative_guest_id"] == "G3"
