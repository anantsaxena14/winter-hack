"""Phase 4 tests for greedy baseline, CP-SAT solver, independent verifier, and 400-guest solve."""

from __future__ import annotations

import json
from pathlib import Path

from solver.diagnostics.verifier import verify_solution
from solver.engine import SolveOptions, solve_seating
from solver.models import (
    DraughtExposure,
    Guest,
    GuestRelationship,
    RelationType,
    RsvpStatus,
    SolverProblem,
    SolverStatus,
    Table,
)

ROOT = Path(__file__).resolve().parents[2]


def test_empty_guests_returns_optimal() -> None:
    prob = SolverProblem(
        event_id="evt-empty",
        guests=[],
        tables=[Table(table_id="T1", name="T1", capacity=10, zone="Warm")],
    )
    plan = solve_seating(prob)
    assert plan.solver_status == SolverStatus.OPTIMAL
    assert plan.assignments == {}
    assert plan.mandatory_violations == 0


def test_all_hard_constraints_enforced_and_verified() -> None:
    guests = [
        Guest(guest_id="G1", name="WC Elder", is_elderly=True, requires_wheelchair=True, mandatory_warmth=True),
        Guest(guest_id="G2", name="Locked VIP", is_vip=True, is_locked=True, assigned_table_id="T_VIP"),
        Guest(guest_id="G3", name="Group A", family_id="F1"),
        Guest(guest_id="G4", name="Group B", family_id="F1"),
        Guest(guest_id="G5", name="Rival", family_id="F2"),
        Guest(guest_id="G6", name="Cancelled", rsvp_status=RsvpStatus.CANCELLED),
        Guest(guest_id="G7", name="Pending", rsvp_status=RsvpStatus.PENDING),
    ]
    tables = [
        Table(table_id="T_COLD", name="Gate", capacity=5, wheelchair_capacity=0, zone="Entrance", warmth_rating=2, draught_exposure=DraughtExposure.HIGH),
        Table(table_id="T_UNAVAIL", name="Broken", capacity=5, wheelchair_capacity=5, zone="Warm", warmth_rating=5, is_available=False),
        Table(table_id="T_VIP", name="VIP Stage", capacity=2, wheelchair_capacity=0, zone="VIP", warmth_rating=5, is_vip_only=True, near_stage=True),
        Table(table_id="T_ACC", name="Heated Accessible", capacity=4, wheelchair_capacity=1, zone="Accessible", warmth_rating=5),
    ]
    rels = [
        GuestRelationship(rel_id="R1", guest_a_id="G3", guest_b_id="G4", relation_type=RelationType.MUST_SIT_TOGETHER),
        GuestRelationship(rel_id="R2", guest_a_id="G3", guest_b_id="G5", relation_type=RelationType.MUST_SEPARATE),
    ]
    prob = SolverProblem(event_id="evt-hard", guests=guests, tables=tables, relationships=rels)
    plan = solve_seating(prob)

    assert plan.solver_status == SolverStatus.OPTIMAL
    assert plan.mandatory_violations == 0
    assert "G6" not in plan.assignments
    assert "G7" not in plan.assignments
    assert plan.assignments["G1"] == "T_ACC"
    assert plan.assignments["G2"] == "T_VIP"
    assert plan.assignments["G3"] == plan.assignments["G4"]
    assert plan.assignments["G3"] != plan.assignments["G5"]


def test_soft_preferences_guide_placement() -> None:
    guests = [
        Guest(guest_id="E1", name="Soft Elder", is_elderly=True, mandatory_warmth=False),
        Guest(guest_id="V1", name="VIP", is_vip=True),
    ]
    tables = [
        Table(table_id="T_COLD", name="Cold", capacity=5, zone="Entrance", warmth_rating=1, draught_exposure=DraughtExposure.HIGH, near_entrance=True),
        Table(table_id="T_WARM", name="Warm", capacity=5, zone="Indoor", warmth_rating=5, near_stage=True),
    ]
    prob = SolverProblem(event_id="evt-soft", guests=guests, tables=tables)
    plan = solve_seating(prob)
    assert plan.solver_status == SolverStatus.OPTIMAL
    assert plan.assignments["E1"] == "T_WARM"
    assert plan.assignments["V1"] == "T_WARM"
    assert plan.satisfaction_score == 100.0


def test_partial_plan_mode_seats_max_without_silently_breaking_rules() -> None:
    guests = [Guest(guest_id=f"G{i}", name=f"Guest {i}") for i in range(1, 7)]
    tables = [Table(table_id="T1", name="Small", capacity=4, zone="Indoor")]
    prob = SolverProblem(event_id="evt-partial", guests=guests, tables=tables, allow_partial=True)
    plan = solve_seating(prob)

    assert plan.solver_status in (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE)
    assert len(plan.assignments) == 4
    assert len(plan.unassigned_guests) == 2
    assert plan.mandatory_violations == 0


def test_independent_verifier_catches_invalid_assignments() -> None:
    guests = [
        Guest(guest_id="G1", name="A", requires_wheelchair=True),
        Guest(guest_id="G2", name="B", rsvp_status=RsvpStatus.CANCELLED),
        Guest(guest_id="G3", name="C"),
    ]
    tables = [
        Table(table_id="T1", name="T1", capacity=1, wheelchair_capacity=0, zone="Warm"),
    ]
    prob = SolverProblem(event_id="evt-ver", guests=guests, tables=tables)
    bad = {"G1": "T1", "G2": "T1", "G3": "T1"}
    ver = verify_solution(prob, bad, allow_partial=False)
    assert not ver.is_valid
    assert len(ver.violations) >= 3  # capacity, wheelchair, cancelled


def test_symmetry_breaking_option_and_400_guest_feasible_solve() -> None:
    # Symmetry breaking check
    prob_sym = SolverProblem(
        event_id="evt-sym",
        guests=[Guest(guest_id=f"G{i}", name=f"G{i}") for i in range(1, 7)],
        tables=[
            Table(table_id="T1", name="T1", capacity=5, zone="Warm"),
            Table(table_id="T2", name="T2", capacity=5, zone="Warm"),
        ],
    )
    plan_sym = solve_seating(prob_sym, SolveOptions(use_symmetry_breaking=True))
    assert plan_sym.solver_status == SolverStatus.OPTIMAL
    assert plan_sym.mandatory_violations == 0

    # Full 400-guest scenario
    raw_400 = json.loads((ROOT / "datasets" / "synthetic" / "winter_wedding_400.json").read_text(encoding="utf-8"))
    prob_400 = SolverProblem.model_validate(raw_400)
    prob_400.time_limit_seconds = 10.0
    plan_400 = solve_seating(prob_400)

    assert plan_400.solver_status in (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE)
    assert len(plan_400.assignments) == 400
    assert plan_400.mandatory_violations == 0
    assert plan_400.objective_value is not None
    assert plan_400.objective_bound is not None
