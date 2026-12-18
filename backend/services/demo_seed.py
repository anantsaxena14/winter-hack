"""Idempotent demo organizer and 'A Winter Wedding' 400-guest sample event seeding."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from backend.models.domain import AuditRecord, Event, Organizer, PlanMode
from backend.repositories.dynamodb_repo import (
    DynamoEventStore,
    ForbiddenError,
    InMemoryEventStore,
    NotFoundError,
)
from backend.validators.input_validator import (
    compute_seating_input_fingerprint,
    evaluate_event_invitation_readiness,
)
from solver.diagnostics.verifier import verify_solution
from solver.engine import SolveOptions, solve_seating
from solver.models import Guest, GuestRelationship, RsvpStatus, SolverProblem, Table

ROOT = Path(__file__).resolve().parents[2]
DEMO_DATASET_PATH = ROOT / "datasets" / "synthetic" / "winter_wedding_400.json"
DEMO_EVENT_ID = "evt-demo-winter-wedding"
DEMO_DEFAULT_UID = "demo-judge-winter-wedding"
DEMO_DEFAULT_EMAIL = "judge.demo@shaadiseating.example"


def build_winter_wedding_demo_bundle(
    organizer_id: str,
    event_id: str = DEMO_EVENT_ID,
    dataset_path: Path = DEMO_DATASET_PATH,
    solve_time_limit_s: float = 8.0,
) -> dict[str, Any]:
    """Load the 400-guest winter wedding dataset, add mixed invitation flags, and pre-solve draft Plan v1."""
    raw = json.loads(dataset_path.read_text(encoding="utf-8"))
    guests = [Guest.model_validate(g) for g in raw["guests"]]
    tables = [Table.model_validate(t) for t in raw["tables"]]
    relationships = [GuestRelationship.model_validate(r) for r in raw["relationships"]]

    # Reproducible late-RSVP family scenario: G-0409..G-0412 are a cohesive 4-member PENDING family
    late_ids = {"G-0409", "G-0410", "G-0411", "G-0412"}
    for idx, g in enumerate(guests):
        g.assigned_table_id = None
        g.is_locked = False
        if g.guest_id in late_ids:
            g.family_id = "FAM-LATE-01"
            g.rsvp_status = RsvpStatus.PENDING
            g.is_vip = False
            g.requires_wheelchair = False

    # Group active (non-CANCELLED) guests by family to assign realistic combined + individual invite preferences
    by_fam: dict[str, list[Guest]] = {}
    for g in guests:
        if g.rsvp_status != RsvpStatus.CANCELLED and g.family_id:
            by_fam.setdefault(g.family_id, []).append(g)

    fam_index = 0
    for fam_id in sorted(by_fam.keys()):
        members = by_fam[fam_id]
        fam_index += 1
        if len(members) == 1:
            g = members[0]
            g.email = f"{g.guest_id.lower()}@example.com"
            g.invite_individually = False
            g.is_family_representative = False
            continue

        # Primary representative covers combined members
        rep = members[0]
        rep.is_family_representative = True
        rep.invite_individually = False
        rep.email = f"{fam_id.lower()}@example.com"

        for pos, m in enumerate(members[1:], start=1):
            # Showcase individual invitations inside ~25% of larger families
            if fam_id != "FAM-LATE-01" and len(members) >= 3 and fam_index % 4 == 0 and pos == len(members) - 1:
                m.invite_individually = True
                m.is_family_representative = False
                m.email = f"{m.guest_id.lower()}@example.com"
            else:
                m.invite_individually = False
                m.is_family_representative = False
                m.email = None

    for g in guests:
        if g.rsvp_status != RsvpStatus.CANCELLED and not g.family_id:
            g.email = f"{g.guest_id.lower()}@example.com"

    readiness = evaluate_event_invitation_readiness(guests)
    if not readiness["ready"]:
        raise RuntimeError(f"Demo bundle failed invitation readiness self-check: {readiness}")

    ev = Event(
        event_id=event_id,
        organizer_id=organizer_id,
        name="A Winter Wedding",
        event_date="2026-12-24",
        venue="Heritage Bagh & Heated Pavilion, Jaipur",
        target_capacity=sum(t.capacity for t in tables),
        event_version=1,
        accepted_plan_version=None,
        is_demo=True,
    )

    problem = SolverProblem(
        event_id=event_id,
        event_version=1,
        guests=guests,
        tables=tables,
        relationships=relationships,
        constraints=[],
        weights=ev.weights,
        allow_partial=False,
        time_limit_seconds=solve_time_limit_s,
    )
    draft_plan = solve_seating(problem, SolveOptions(plan_version=1, mode=PlanMode.INITIAL))
    ver = verify_solution(problem, draft_plan.assignments, allow_partial=False)
    if not ver.is_valid:
        raise RuntimeError(f"Demo draft plan failed independent verification: {ver.violations}")
    draft_plan.mandatory_violations = 0
    draft_plan.satisfaction_score = ver.satisfaction_score
    draft_plan.status = "CANDIDATE"
    draft_plan.seating_fingerprint = compute_seating_input_fingerprint(
        guests, tables, relationships, [], ev.weights
    )
    draft_plan.change_summary = (
        f"Pre-generated draft Plan v1 ({len(draft_plan.assignments)} confirmed guests seated cleanly with 0 violations; "
        "4-member pending family FAM-LATE-01 ready for incremental RSVP demo)."
    )

    return {
        "event": ev,
        "guests": guests,
        "tables": tables,
        "relationships": relationships,
        "draft_plan": draft_plan,
        "readiness": readiness,
    }


def seed_demo_account(
    store: DynamoEventStore | InMemoryEventStore,
    *,
    organizer_id: str = DEMO_DEFAULT_UID,
    organizer_email: str = DEMO_DEFAULT_EMAIL,
    display_name: str = "Hackathon Judge Demo",
    event_id: str = DEMO_EVENT_ID,
    reset: bool = False,
    solve_time_limit_s: float = 8.0,
) -> dict[str, Any]:
    """Idempotently provision the isolated demo organizer and 'A Winter Wedding' event."""
    clean_email = organizer_email.strip().lower()

    existing_ev: Event | None = None
    try:
        existing_ev = store.get_event(event_id)
    except NotFoundError:
        existing_ev = None

    if existing_ev is not None:
        if existing_ev.organizer_id != organizer_id:
            raise ForbiddenError(
                f"Refusing to modify existing event '{event_id}' because it belongs to a different organizer."
            )
        if not reset:
            store.upsert_organizer(
                Organizer(
                    organizer_id=organizer_id,
                    email=clean_email,
                    display_name=display_name,
                    auth_providers=["password"],
                    onboarding_completed=True,
                )
            )
            return {
                "status": "ALREADY_SEEDED",
                "organizer_id": organizer_id,
                "organizer_email": clean_email,
                "event_id": event_id,
                "event_name": existing_ev.name,
                "event_version": existing_ev.event_version,
            }
        store.delete_event_subtree(event_id)

    org = Organizer(
        organizer_id=organizer_id,
        email=clean_email,
        display_name=display_name,
        auth_providers=["password"],
        onboarding_completed=True,
    )
    store.upsert_organizer(org)

    bundle = build_winter_wedding_demo_bundle(
        organizer_id=organizer_id,
        event_id=event_id,
        solve_time_limit_s=solve_time_limit_s,
    )
    ev: Event = bundle["event"]
    store.create_event(ev)
    store.batch_put_guests(event_id, bundle["guests"])
    for t in bundle["tables"]:
        store.put_table(event_id, t)
    for r in bundle["relationships"]:
        store.put_relationship(event_id, r)
    store.put_plan(event_id, bundle["draft_plan"])
    store.put_audit(
        AuditRecord(
            audit_id=f"AUD-{uuid.uuid4().hex[:12]}",
            event_id=event_id,
            actor_id=organizer_id,
            action="DEMO_SEEDED",
            summary=(
                f"Seeded 'A Winter Wedding' ({len(bundle['guests'])} guests, {len(bundle['tables'])} tables) "
                "with pre-generated draft Plan v1."
            ),
            event_version_before=1,
            event_version_after=1,
        )
    )

    return {
        "status": "RESET_AND_SEEDED" if reset else "SEEDED",
        "organizer_id": organizer_id,
        "organizer_email": clean_email,
        "event_id": event_id,
        "event_name": ev.name,
        "guest_count": len(bundle["guests"]),
        "table_count": len(bundle["tables"]),
        "draft_plan_version": bundle["draft_plan"].plan_version,
        "seated_confirmed_count": len(bundle["draft_plan"].assignments),
        "satisfaction_score": bundle["draft_plan"].satisfaction_score,
        "late_rsvp_family": "FAM-LATE-01 (G-0409..G-0412)",
    }
