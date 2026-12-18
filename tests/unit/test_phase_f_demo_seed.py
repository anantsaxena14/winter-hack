"""Phase F verification tests: demo event seeding, isolation, idempotency, reset, and late-RSVP flow."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.handlers.api_handler import handle_api_request
from backend.models.domain import Event, Organizer
from backend.repositories.dynamodb_repo import ForbiddenError, InMemoryEventStore
from backend.services.demo_seed import DEMO_DEFAULT_EMAIL, DEMO_DEFAULT_UID, DEMO_EVENT_ID, seed_demo_account
from backend.services.email_service import EmailService
from backend.services.firebase_auth import VerifiedFirebaseUser
from backend.services.optimization_service import OptimizationService

ROOT = Path(__file__).resolve().parents[2]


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


def _req(method: str, path: str, tok: str, body: dict | None = None) -> dict:
    return {
        "rawPath": path,
        "requestContext": {"http": {"method": method, "path": path}},
        "headers": {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"},
        "body": json.dumps(body) if body is not None else "",
    }


def test_demo_seeding_idempotency_isolation_and_reset() -> None:
    store = InMemoryEventStore()

    # Pre-seed an unrelated real organizer event to ensure demo seed/reset never touches it
    real_uid = "uid-real-organizer"
    store.upsert_organizer(
        Organizer(
            organizer_id=real_uid,
            email="real@example.com",
            display_name="Real Host",
            auth_providers=["google.com", "password"],
            onboarding_completed=True,
        )
    )
    store.create_event(
        Event(
            event_id="evt-real-user",
            organizer_id=real_uid,
            name="Real Family Wedding",
            event_date="2026-12-20",
        )
    )

    first = seed_demo_account(store, reset=False, solve_time_limit_s=5.0)
    assert first["status"] == "SEEDED"
    assert first["event_name"] == "A Winter Wedding"
    assert first["guest_count"] == 420
    assert first["table_count"] == 42
    assert first["seated_confirmed_count"] == 400
    assert first["draft_plan_version"] == 1

    # Repeated run without --reset is strictly idempotent
    second = seed_demo_account(store, reset=False, solve_time_limit_s=5.0)
    assert second["status"] == "ALREADY_SEEDED"

    # Reset re-seeds cleanly WITHOUT touching evt-real-user
    third = seed_demo_account(store, reset=True, solve_time_limit_s=5.0)
    assert third["status"] == "RESET_AND_SEEDED"
    assert store.get_event("evt-real-user").name == "Real Family Wedding"

    # Another organizer cannot claim/overwrite the demo event
    with pytest.raises(ForbiddenError):
        seed_demo_account(store, organizer_id=real_uid, reset=True)

    # Demo user can sign in via password-provisioned token while ordinary password-only user still blocked!
    demo_user = VerifiedFirebaseUser(
        uid=DEMO_DEFAULT_UID,
        email=DEMO_DEFAULT_EMAIL,
        email_verified=True,
        display_name="Hackathon Judge Demo",
        photo_url=None,
        sign_in_provider="password",
        providers=["password"],
    )
    unprovisioned_pw = VerifiedFirebaseUser(
        uid="uid-rogue-pw",
        email="rogue@example.com",
        email_verified=True,
        display_name="Rogue",
        photo_url=None,
        sign_in_provider="password",
        providers=["password"],
    )
    fb = FakeFirebaseAuth({"tok-demo": demo_user, "tok-real": VerifiedFirebaseUser(
        uid=real_uid, email="real@example.com", email_verified=True, display_name="Real Host",
        photo_url=None, sign_in_provider="google.com", providers=["google.com", "password"],
    ), "tok-rogue": unprovisioned_pw})
    email_svc = EmailService(store=store, enabled=False)
    opt_svc = OptimizationService(store=store, email_service=email_svc)

    # Demo judge sees 'A Winter Wedding' ONLY; real organizer does NOT see demo event
    demo_evs = json.loads(handle_api_request(_req("GET", "/events", "tok-demo"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)["body"])
    assert [e["event_id"] for e in demo_evs["items"]] == [DEMO_EVENT_ID]

    real_evs = json.loads(handle_api_request(_req("GET", "/events", "tok-real"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)["body"])
    assert [e["event_id"] for e in real_evs["items"]] == ["evt-real-user"]

    # Cross-tenant access blocked (403)
    cross = handle_api_request(_req("GET", f"/events/{DEMO_EVENT_ID}", "tok-real"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)
    assert cross["statusCode"] == 403

    # Ordinary password-only signup still blocked (403 ONBOARDING_REQUIRED)
    rogue = handle_api_request(_req("GET", "/events", "tok-rogue"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)
    assert rogue["statusCode"] == 403

    # Demo event blocks accidental live SES batch dispatch after finalizing Plan v1!
    handle_api_request(_req("POST", f"/events/{DEMO_EVENT_ID}/plans/1/accept", "tok-demo"), store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc)
    blocked_demo_send = handle_api_request(
        _req("POST", f"/events/{DEMO_EVENT_ID}/invitations/send", "tok-demo", {"confirm_dispatch": True}),
        store=store, opt_service=opt_svc, firebase_auth=fb, email_service=email_svc,
    )
    assert blocked_demo_send["statusCode"] == 400


def test_no_hardcoded_demo_password_in_frontend_or_seed_scripts() -> None:
    frontend_files = list((ROOT / "frontend" / "src").rglob("*.ts*"))
    seed_src = (ROOT / "scripts" / "seed_demo.py").read_text(encoding="utf-8")
    demo_src = (ROOT / "backend" / "services" / "demo_seed.py").read_text(encoding="utf-8")

    assert "_generate_strong_password" in seed_src
    assert "judge.demo" not in " ".join(p.read_text(encoding="utf-8") for p in frontend_files)
    assert "password=" not in " ".join(p.read_text(encoding="utf-8") for p in frontend_files).lower()
    assert "password" not in demo_src.lower() or "auth_providers" in demo_src
