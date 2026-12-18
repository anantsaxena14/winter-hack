"""Phase 8 unit and integration tests for localized incremental reoptimization and rollback."""

from __future__ import annotations

import json
from typing import Any

from backend.handlers.api_handler import handle_api_request
from backend.handlers.workflow_handler import handle_workflow_step
from backend.repositories.dynamodb_repo import InMemoryEventStore
from backend.services.optimization_service import OptimizationService
from solver.engine import SolveOptions, solve_seating
from solver.incremental.reoptimizer import solve_incremental
from solver.models import Guest, PlanMode, SolverProblem, SolverStatus, Table


def _t(tid: str, cap: int = 4, wc: int = 0, warmth: int = 4, avail: bool = True) -> Table:
    return Table(
        table_id=tid,
        name=f"Table {tid}",
        capacity=cap,
        wheelchair_capacity=wc,
        warmth_rating=warmth,
        zone="Indoor",
        is_available=avail,
    )


def test_tier1_localized_preserves_100_percent_unaffected_guests() -> None:
    guests = [Guest(guest_id=f"G{i}", name=f"G{i}", family_id=f"F{i // 2}") for i in range(6)]
    tables = [_t("T1", cap=4), _t("T2", cap=4)]
    initial = solve_seating(SolverProblem(event_id="inc1", guests=guests, tables=tables))
    assert initial.solver_status == SolverStatus.OPTIMAL

    # Add 2 new guests -> fits in spare capacity without moving any of the 6 existing guests
    updated_guests = guests + [
        Guest(guest_id="G_NEW1", name="New 1"),
        Guest(guest_id="G_NEW2", name="New 2"),
    ]
    inc_prob = SolverProblem(
        event_id="inc1",
        event_version=2,
        guests=updated_guests,
        tables=tables,
        previous_assignments=initial.assignments,
    )
    plan2 = solve_incremental(inc_prob)

    assert plan2.solver_status in (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE)
    assert plan2.mandatory_violations == 0
    assert plan2.reoptimization_tier == "TIER_1_LOCALIZED"
    assert plan2.disruption_metrics.moved_guests == 0
    assert plan2.disruption_metrics.preserved_pct == 100.0
    assert plan2.disruption_metrics.newly_assigned == 2
    assert plan2.satisfaction_before is not None


def test_tier2_neighborhood_expansion_handles_fragmented_spare_seats() -> None:
    # 3 tables of cap 4: initially T1 has 3, T2 has 3, T3 has 3 (1 spare seat each -> 3 total spare)
    # Wait: make cap 4 with 2+2+3 = 7 guests (spare: 2 at T1, 2 at T2, 1 at T3)
    # Then a new mandatory group of 4 arrives -> Tier 1 cannot fit 4 in any table (max spare=2),
    # so Tier 2 shifts 2 unlocked guests from T1 to T2/T3 while leaving T3 untouched!
    guests = [
        Guest(guest_id="G1", name="G1"),
        Guest(guest_id="G2", name="G2"),
        Guest(guest_id="G3", name="G3"),
        Guest(guest_id="G4", name="G4"),
        Guest(guest_id="G5", name="G5", is_locked=True, assigned_table_id="T3"),
        Guest(guest_id="G6", name="G6"),
        Guest(guest_id="G7", name="G7"),
    ]
    prev = {"G1": "T1", "G2": "T1", "G3": "T2", "G4": "T2", "G5": "T3", "G6": "T3", "G7": "T3"}
    tables = [_t("T1", cap=4), _t("T2", cap=4), _t("T3", cap=4)]

    new_group = [Guest(guest_id=f"NG{k}", name=f"NG{k}", mandatory_group_id="CLAN4") for k in range(4)]
    prob = SolverProblem(
        event_id="inc2",
        event_version=2,
        guests=guests + new_group,
        tables=tables,
        previous_assignments=prev,
    )
    plan = solve_incremental(prob)
    assert plan.solver_status in (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE)
    assert plan.mandatory_violations == 0
    assert plan.reoptimization_tier in ("TIER_2_NEIGHBORHOOD", "TIER_3_FULL_FALLBACK")
    # Locked guest G5 never moves
    assert plan.assignments["G5"] == "T3"
    # New mandatory group sits together
    ng_tables = {plan.assignments[f"NG{k}"] for k in range(4)}
    assert len(ng_tables) == 1


def test_table_outage_only_relocates_impacted_table_when_spare_capacity_exists() -> None:
    guests = [Guest(guest_id=f"G{i}", name=f"G{i}") for i in range(6)]
    prev = {"G0": "T1", "G1": "T1", "G2": "T2", "G3": "T2", "G4": "T3", "G5": "T3"}
    tables = [_t("T1", cap=4, avail=False), _t("T2", cap=4, avail=True), _t("T3", cap=4, avail=True)]

    plan = solve_incremental(
        SolverProblem(event_id="inc3", guests=guests, tables=tables, previous_assignments=prev)
    )
    assert plan.solver_status in (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE)
    assert plan.mandatory_violations == 0
    assert plan.reoptimization_tier == "TIER_1_LOCALIZED"
    # G2, G3, G4, G5 stayed put (only G0 & G1 from unavailable T1 moved)
    assert plan.assignments["G2"] == "T2"
    assert plan.assignments["G3"] == "T2"
    assert plan.assignments["G4"] == "T3"
    assert plan.assignments["G5"] == "T3"
    assert plan.disruption_metrics.moved_guests == 2


def test_api_incremental_preview_accept_and_rollback() -> None:
    store = InMemoryEventStore()
    from backend.models.domain import Organizer
    from backend.services.email_service import EmailService

    store.upsert_organizer(
        Organizer(
            organizer_id="org-1",
            email="org-1@example.com",
            display_name="Org 1",
            auth_providers=["google.com", "password"],
            onboarding_completed=True,
        )
    )
    launched: list[dict[str, Any]] = []
    no_email = EmailService(store=store, sender_email="")
    opt_svc = OptimizationService(
        store,
        workflow_starter=lambda arn, p: launched.append(p) or "arn:exec",
        state_machine_arn="arn:sm",
        email_service=no_email,
    )

    def req(method: str, path: str, body: dict | None = None, headers: dict | None = None) -> dict:
        resp = handle_api_request(
            {
                "rawPath": path,
                "requestContext": {
                    "http": {"method": method, "path": path},
                    "authorizer": {"lambda": {"firebase_uid": "org-1", "email": "org-1@example.com", "email_verified": "true", "providers": "google.com,password"}},
                },
                "headers": headers or {},
                "body": json.dumps(body) if body is not None else "",
            },
            store=store,
            opt_service=opt_svc,
            email_service=no_email,
        )
        return resp

    ev = json.loads(req("POST", "/events", {"name": "Reopt Test", "event_date": "2026-12-21"})["body"])
    eid = ev["event_id"]

    req("POST", f"/events/{eid}/tables", {"table_id": "T1", "name": "T1", "capacity": 5, "zone": "Warm"})
    req("POST", f"/events/{eid}/tables", {"table_id": "T2", "name": "T2", "capacity": 5, "zone": "Warm"})
    for i in range(4):
        req("POST", f"/events/{eid}/guests", {"guest_id": f"G{i}", "name": f"Guest {i}"})

    # Initial solve & accept v1
    req("POST", f"/events/{eid}/optimize", {"mode": "INITIAL"}, {"Idempotency-Key": "k1"})
    s1 = handle_workflow_step({**launched[0], "task": "validate_precheck"}, store=store)
    s2 = handle_workflow_step({**s1, "task": "solve"}, store=store)
    s3 = handle_workflow_step({**s2, "task": "verify_persist"}, store=store)
    assert s3["plan_version"] == 1
    req("POST", f"/events/{eid}/plans/1/accept")

    # Add 2 last-minute guests + cancel G0 -> run INCREMENTAL
    req("PATCH", f"/events/{eid}/guests/G0", {"rsvp_status": "CANCELLED"})
    req("POST", f"/events/{eid}/guests", {"guest_id": "G_NEW1", "name": "New 1"})
    req("POST", f"/events/{eid}/guests", {"guest_id": "G_NEW2", "name": "New 2"})

    req("POST", f"/events/{eid}/optimize", {"mode": "INCREMENTAL"}, {"Idempotency-Key": "k2"})
    s1b = handle_workflow_step({**launched[1], "task": "validate_precheck"}, store=store)
    s2b = handle_workflow_step({**s1b, "task": "solve"}, store=store)
    s3b = handle_workflow_step({**s2b, "task": "verify_persist"}, store=store)
    assert s3b["plan_version"] == 2

    # Preview v2 without overwriting accepted v1
    ev_mid = json.loads(req("GET", f"/events/{eid}")["body"])
    assert ev_mid["event"]["accepted_plan_version"] == 1

    p2 = json.loads(req("GET", f"/events/{eid}/plans/2")["body"])
    assert p2["reoptimization_tier"] == "TIER_1_LOCALIZED"
    assert p2["disruption_metrics"]["removed_guests"] == 1
    assert p2["disruption_metrics"]["newly_assigned"] == 2
    assert p2["disruption_metrics"]["moved_guests"] == 0

    # Accept v2, then roll back to v1
    req("POST", f"/events/{eid}/plans/2/accept")
    assert json.loads(req("GET", f"/events/{eid}")["body"])["event"]["accepted_plan_version"] == 2

    rb = req("POST", f"/events/{eid}/plans/1/accept")
    assert rb["statusCode"] == 200
    assert json.loads(req("GET", f"/events/{eid}")["body"])["event"]["accepted_plan_version"] == 1


def test_manual_move_allowed_after_deleting_assigned_table() -> None:
    store = InMemoryEventStore()
    from backend.models.domain import Organizer
    from backend.services.email_service import EmailService

    store.upsert_organizer(
        Organizer(
            organizer_id="org-1",
            email="org-1@example.com",
            display_name="Org 1",
            auth_providers=["google.com", "password"],
            onboarding_completed=True,
        )
    )
    launched: list[dict[str, Any]] = []
    no_email = EmailService(store=store, sender_email="")
    opt_svc = OptimizationService(
        store,
        workflow_starter=lambda arn, p: launched.append(p) or "arn:exec",
        state_machine_arn="arn:sm",
        email_service=no_email,
    )

    def req(method: str, path: str, body: dict | None = None, headers: dict | None = None) -> dict:
        return handle_api_request(
            {
                "rawPath": path,
                "requestContext": {
                    "http": {"method": method, "path": path},
                    "authorizer": {"lambda": {"firebase_uid": "org-1", "email": "org-1@example.com", "email_verified": "true", "providers": "google.com,password"}},
                },
                "headers": headers or {},
                "body": json.dumps(body) if body is not None else "",
            },
            store=store,
            opt_service=opt_svc,
            email_service=no_email,
        )

    ev = json.loads(req("POST", "/events", {"name": "Delete Table Test", "event_date": "2026-12-21"})["body"])
    eid = ev["event_id"]
    req("POST", f"/events/{eid}/tables", {"table_id": "T-01", "name": "Table 1", "capacity": 5, "zone": "Warm"})
    req("POST", f"/events/{eid}/tables", {"table_id": "T-02", "name": "Table 2", "capacity": 6, "zone": "Warm"})
    for gid in ("G1", "G2", "G3"):
        req("POST", f"/events/{eid}/guests", {"guest_id": gid, "name": f"Guest {gid}"})

    req("POST", f"/events/{eid}/optimize", {"mode": "INITIAL"}, {"Idempotency-Key": "k-del-1"})
    s1 = handle_workflow_step({**launched[0], "task": "validate_precheck"}, store=store)
    s2 = handle_workflow_step({**s1, "task": "solve"}, store=store)
    handle_workflow_step({**s2, "task": "verify_persist"}, store=store)
    assert req("POST", f"/events/{eid}/plans/1/accept")["statusCode"] == 200

    # Ensure at least one guest is seated at T-01, then delete T-01
    assert req("POST", f"/events/{eid}/plans/active/move", {"guest_id": "G1", "target_table_id": "T-01"})["statusCode"] == 200
    assert req("POST", f"/events/{eid}/plans/active/move", {"guest_id": "G2", "target_table_id": "T-01"})["statusCode"] == 200
    assert req("DELETE", f"/events/{eid}/tables/T-01")["statusCode"] == 200

    summary = json.loads(req("GET", f"/events/{eid}")["body"])
    assert "T-01" not in summary["active_plan"]["assignments"].values()

    # Manual validation & assignment of orphaned G1 onto T-02 must succeed cleanly
    val = req("POST", f"/events/{eid}/plans/active/validate-move", {"guest_id": "G1", "target_table_id": "T-02"})
    assert val["statusCode"] == 200
    assert json.loads(val["body"])["valid"] is True

    mv = req("POST", f"/events/{eid}/plans/active/move", {"guest_id": "G1", "target_table_id": "T-02"})
    assert mv["statusCode"] == 200
    moved_plan = json.loads(mv["body"])
    assert moved_plan["assignments"]["G1"] == "T-02"
    assert "T-01" not in moved_plan["assignments"].values()
