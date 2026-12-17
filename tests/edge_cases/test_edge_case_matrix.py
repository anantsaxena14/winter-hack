"""Phase 5 dedicated edge-case matrix tests covering capacity, winter/accessibility, relationships, and solver failures."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.validators.input_validator import validate_problem_input
from solver.engine import SolveOptions, solve_seating
from solver.models import (
    DraughtExposure,
    Guest,
    GuestRelationship,
    RelationType,
    SolverProblem,
    SolverStatus,
    Table,
)

ROOT = Path(__file__).resolve().parents[2]
SYNTH = ROOT / "datasets" / "synthetic"


def _t(tid: str, cap: int = 10, wc: int = 0, warmth: int = 4, zone: str = "Indoor", avail: bool = True) -> Table:
    return Table(
        table_id=tid,
        name=f"Table {tid}",
        capacity=cap,
        wheelchair_capacity=wc,
        warmth_rating=warmth,
        zone=zone,
        is_available=avail,
        draught_exposure=DraughtExposure.HIGH if warmth <= 2 else DraughtExposure.LOW,
    )


# --- 1. Guest & Capacity Edge Cases ---

def test_zero_guests_and_zero_tables_and_one_guest() -> None:
    # Zero guests -> OPTIMAL
    p_zero_g = SolverProblem(event_id="e1", guests=[], tables=[_t("T1")])
    assert solve_seating(p_zero_g).solver_status == SolverStatus.OPTIMAL

    # Zero tables with confirmed guest -> INFEASIBLE + suggestion
    p_zero_t = SolverProblem(event_id="e2", guests=[Guest(guest_id="G1", name="One")], tables=[])
    res_zero_t = solve_seating(p_zero_t)
    assert res_zero_t.solver_status == SolverStatus.INFEASIBLE
    assert any("0 available tables" in d for d in res_zero_t.diagnostics)
    assert res_zero_t.suggested_resolutions

    # One guest -> OPTIMAL
    p_one = SolverProblem(event_id="e3", guests=[Guest(guest_id="G1", name="Solo")], tables=[_t("T1")])
    res_one = solve_seating(p_one)
    assert res_one.solver_status == SolverStatus.OPTIMAL
    assert res_one.assignments == {"G1": "T1"}


def test_exact_insufficient_and_excess_capacity() -> None:
    # Exact 40 in 4x10
    p_exact = SolverProblem(
        event_id="e-exact",
        guests=[Guest(guest_id=f"G{i}", name=f"Guest {i}") for i in range(40)],
        tables=[_t(f"T{j}", cap=10) for j in range(4)],
    )
    res_exact = solve_seating(p_exact)
    assert res_exact.solver_status in (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE)
    assert len(res_exact.assignments) == 40
    assert res_exact.mandatory_violations == 0

    # Insufficient (400 in 390 seats)
    inf_cap = SolverProblem.model_validate(
        json.loads((SYNTH / "infeasible_capacity.json").read_text(encoding="utf-8"))
    )
    res_inf = solve_seating(inf_cap)
    assert res_inf.solver_status == SolverStatus.INFEASIBLE
    assert any("short by 10" in d for d in res_inf.diagnostics)
    assert res_inf.suggested_resolutions

    # Excess capacity (5 guests in 100 seats)
    p_excess = SolverProblem(
        event_id="e-excess",
        guests=[Guest(guest_id=f"G{i}", name=f"G{i}") for i in range(5)],
        tables=[_t(f"T{j}", cap=10) for j in range(10)],
    )
    res_excess = solve_seating(p_excess)
    assert res_excess.solver_status in (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE)
    assert len(res_excess.assignments) == 5


def test_duplicates_missing_fields_invalid_capacities_large_family_same_table() -> None:
    # Invalid table capacities rejected by Pydantic
    with pytest.raises(ValueError):
        Table(table_id="Bad0", name="Zero Cap", capacity=0, zone="Warm")
    with pytest.raises(ValueError):
        Table(table_id="BadWC", name="WC > Cap", capacity=4, wheelchair_capacity=5, zone="Warm")

    # Duplicate guest IDs & duplicate display names caught by validator
    dup_prob = SolverProblem(
        event_id="e-dup",
        guests=[Guest(guest_id="G1", name="Asha"), Guest(guest_id="G1", name="Asha")],
        tables=[_t("T1")],
    )
    rep = validate_problem_input(dup_prob)
    assert not rep.is_valid
    assert len(rep.warnings) == 1

    # Extremely large family (24 guests, 10-seat tables) + all requesting T1 + minimal guest fields
    big_fam = [
        Guest(guest_id=f"G{i}", name=f"Clan {i}", family_id="MEGA-CLAN", preferred_table_id="T1")
        for i in range(24)
    ]
    tables = [_t("T1", cap=10), _t("T2", cap=10), _t("T3", cap=10)]
    res = solve_seating(SolverProblem(event_id="e-clan", guests=big_fam, tables=tables))
    assert res.solver_status in (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE)
    assert len(res.assignments) == 24
    assert res.mandatory_violations == 0


# --- 2. Accessibility & Winter-Specific Cases ---

def test_wheelchair_shortage_warm_tables_unavailable_and_cold_accessible_conflict() -> None:
    # Insufficient wheelchair capacity
    inf_wc = SolverProblem.model_validate(
        json.loads((SYNTH / "infeasible_wheelchair.json").read_text(encoding="utf-8"))
    )
    res_wc = solve_seating(inf_wc)
    assert res_wc.solver_status == SolverStatus.INFEASIBLE
    assert any("wheelchair" in d.lower() for d in res_wc.diagnostics)

    # Accessible table in cold zone + guest requires BOTH wheelchair & mandatory warmth -> INFEASIBLE
    conflict_prob = SolverProblem(
        event_id="e-wc-warm",
        guests=[
            Guest(
                guest_id="G1",
                name="Dadi",
                is_elderly=True,
                requires_wheelchair=True,
                mandatory_warmth=True,
            )
        ],
        tables=[
            _t("T_COLD_WC", cap=10, wc=2, warmth=2, zone="Gate"),
            _t("T_WARM_NOWC", cap=10, wc=0, warmth=5, zone="Pavilion"),
        ],
    )
    res_conf = solve_seating(conflict_prob)
    assert res_conf.solver_status == SolverStatus.INFEASIBLE
    assert any("BOTH wheelchair" in d for d in res_conf.diagnostics)

    # Soft elderly guest CAN fall back to cold accessible table if warm tables are unavailable
    fallback_prob = SolverProblem(
        event_id="e-soft-fallback",
        guests=[
            Guest(guest_id="G1", name="Nana", is_elderly=True, requires_wheelchair=True, mandatory_warmth=False)
        ],
        tables=[
            _t("T_COLD_WC", cap=10, wc=2, warmth=2, zone="Gate"),
            _t("T_WARM_OFF", cap=10, wc=2, warmth=5, zone="Pavilion", avail=False),
        ],
    )
    res_fb = solve_seating(fallback_prob)
    assert res_fb.solver_status == SolverStatus.OPTIMAL
    assert res_fb.assignments["G1"] == "T_COLD_WC"
    assert res_fb.mandatory_violations == 0

    # Multiple wheelchair users in same family
    fam_wc = [
        Guest(guest_id=f"W{i}", name=f"WC {i}", family_id="FAM-WC", requires_wheelchair=True)
        for i in range(4)
    ]
    res_fam_wc = solve_seating(
        SolverProblem(
            event_id="e-fam-wc",
            guests=fam_wc,
            tables=[_t("T1", cap=10, wc=2), _t("T2", cap=10, wc=2)],
        )
    )
    assert res_fam_wc.solver_status in (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE)
    assert res_fam_wc.mandatory_violations == 0


# --- 3. Relationship & Combinatorial Conflict Cases ---

def test_relationship_contradictions_oversized_group_and_pigeonhole_conflict() -> None:
    # Direct contradiction
    inf_contra = SolverProblem.model_validate(
        json.loads((SYNTH / "infeasible_contradiction.json").read_text(encoding="utf-8"))
    )
    res_c = solve_seating(inf_contra)
    assert res_c.solver_status == SolverStatus.INFEASIBLE
    assert any("Contradictory" in d for d in res_c.diagnostics)

    # Mandatory group larger than max table capacity
    inf_grp = SolverProblem.model_validate(
        json.loads((SYNTH / "infeasible_group_too_large.json").read_text(encoding="utf-8"))
    )
    res_g = solve_seating(inf_grp)
    assert res_g.solver_status == SolverStatus.INFEASIBLE
    assert any("exceeds maximum table capacity" in d for d in res_g.diagnostics)

    # Combinatorial pigeonhole infeasibility: 3 mandatory groups of size 3 (total 9 <= 10 seats)
    # cannot pack into 2 tables of capacity 5 (3 + 3 = 6 > 5)! Preliminary sums PASS, CP-SAT + assumption diagnostics catch it!
    guests = [
        Guest(guest_id=f"A{i}", name=f"A{i}", mandatory_group_id="GRP-A") for i in range(3)
    ] + [
        Guest(guest_id=f"B{i}", name=f"B{i}", mandatory_group_id="GRP-B") for i in range(3)
    ] + [
        Guest(guest_id=f"C{i}", name=f"C{i}", mandatory_group_id="GRP-C") for i in range(3)
    ]
    tables = [_t("T1", cap=5), _t("T2", cap=5)]
    res_pigeon = solve_seating(SolverProblem(event_id="e-pigeon", guests=guests, tables=tables))
    assert res_pigeon.solver_status == SolverStatus.INFEASIBLE
    assert res_pigeon.diagnostics
    assert any("sufficient conflicting subset" in d.lower() for d in res_pigeon.diagnostics)
    assert res_pigeon.suggested_resolutions


# --- 4. Dynamic Lock & Solver Timeout Edge Cases ---

def test_invalid_locks_and_timeout_status_distinction() -> None:
    # Locked guests exceeding reduced table capacity
    prob_lock = SolverProblem(
        event_id="e-lock",
        guests=[
            Guest(guest_id="G1", name="L1", is_locked=True, assigned_table_id="T1"),
            Guest(guest_id="G2", name="L2", is_locked=True, assigned_table_id="T1"),
        ],
        tables=[_t("T1", cap=1), _t("T2", cap=5)],
    )
    res_lock = solve_seating(prob_lock)
    assert res_lock.solver_status == SolverStatus.INFEASIBLE
    assert any("exceed table" in d.lower() for d in res_lock.diagnostics)

    # Timeout with ultra-tiny limit on 200-guest problem (without hint) -> UNKNOWN (not INFEASIBLE)
    p200 = SolverProblem.model_validate(
        json.loads((SYNTH / "wedding_200.json").read_text(encoding="utf-8"))
    )
    p200.time_limit_seconds = 1e-6
    res_to = solve_seating(p200, SolveOptions(use_greedy_hint=False))
    assert res_to.solver_status in (SolverStatus.UNKNOWN, SolverStatus.FEASIBLE, SolverStatus.OPTIMAL)
    if res_to.solver_status == SolverStatus.UNKNOWN:
        assert any("not proof of infeasibility" in d for d in res_to.diagnostics)
