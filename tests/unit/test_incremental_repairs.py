"""Safety and disruption regressions for incremental repairs."""
import pytest

from solver.diagnostics.verifier import verify_solution
from solver.incremental import reoptimizer
from solver.models import Guest, RsvpStatus, SolverProblem, SolverStatus, Table


def guest(gid, **kwargs):
    return Guest(guest_id=gid, name=gid, **kwargs)


def table(tid, capacity=1, **kwargs):
    return Table(table_id=tid, name=tid, capacity=capacity, zone="Warm", **kwargs)


@pytest.mark.parametrize("change", ["unchanged", "cancel", "arrival"])
def test_direct_paths_do_not_launch_cp_or_mutate_input(monkeypatch, change):
    guests = [guest("A"), guest("B")]
    if change == "cancel":
        guests[1].rsvp_status = RsvpStatus.CANCELLED
    elif change == "arrival":
        guests.append(guest("C", avoid_guest_ids=["A"], preferred_table_id="X"))
    problem = SolverProblem(event_id="direct", guests=guests,
                            tables=[table("X", 2), table("Y", 2)],
                            previous_assignments={"A": "X", "B": "Y"})
    before = problem.model_dump()
    monkeypatch.setattr(reoptimizer, "solve_seating", lambda *a, **kw: pytest.fail("unexpected CP"))
    plan = reoptimizer.solve_incremental(problem)
    assert problem.model_dump() == before
    assert verify_solution(problem, plan.assignments).is_valid
    assert plan.disruption_metrics.moved_guests == 0
    if change == "arrival":
        assert plan.assignments["C"] == "Y"
        assert plan.satisfaction_before is not None
    elif change == "cancel":
        assert plan.disruption_metrics.removed_guests == 1


def test_vip_transfer_opens_one_seat_and_preserves_locked_guest():
    problem = SolverProblem(
        event_id="transfer", guests=[guest("V", is_vip=True), guest("A"),
                                     guest("L", is_locked=True, assigned_table_id="X")],
        tables=[table("X", 2), table("VIP", is_vip_only=True)],
        previous_assignments={"V": "X", "L": "X"},
    )
    plan = reoptimizer.solve_incremental(problem)
    assert plan.assignments == {"V": "VIP", "A": "X", "L": "X"}
    assert plan.solver_status == SolverStatus.FEASIBLE
    assert plan.objective_bound is None
    assert plan.disruption_metrics.moved_guests == 1


def test_locked_vip_cannot_free_seat(monkeypatch):
    problem = SolverProblem(
        event_id="shortage", guests=[guest("V", is_vip=True, is_locked=True, assigned_table_id="X"),
                                     guest("A")],
        tables=[table("X"), table("VIP", is_vip_only=True)], previous_assignments={"V": "X"},
    )
    monkeypatch.setattr(reoptimizer, "solve_seating", lambda *a, **kw: pytest.fail("unexpected CP"))
    plan = reoptimizer.solve_incremental(problem)
    assert plan.solver_status == SolverStatus.INFEASIBLE
    assert "general seats" in plan.diagnostics[0]


def test_expired_repair_budget_does_not_restart_full_search(monkeypatch):
    problem = SolverProblem(event_id="expired", guests=[guest("A"), guest("B"), guest("C")],
                            tables=[table("X", 3)], previous_assignments={"A": "X"},
                            time_limit_seconds=1e-9)
    monkeypatch.setattr(reoptimizer, "solve_seating", lambda *a, **kw: pytest.fail("unexpected CP"))
    assert reoptimizer.solve_incremental(problem).solver_status == SolverStatus.UNKNOWN


def test_two_hop_repair_uses_complete_fallback():
    # The arriving guest needs X. A can only move to Y, B can move from Y to Z.
    problem = SolverProblem(
        event_id="chain", guests=[guest("A", family_id="a"), guest("B", family_id="b"),
                                  guest("C", family_id="c")],
        tables=[table("X", allowed_group_ids=["a", "c"]),
                table("Y", allowed_group_ids=["a", "b"]), table("Z", allowed_group_ids=["b"])],
        previous_assignments={"A": "X", "B": "Y"},
    )
    plan = reoptimizer.solve_incremental(problem)
    assert plan.reoptimization_tier == "TIER_3_FULL_FALLBACK"
    assert plan.assignments == {"C": "X", "A": "Y", "B": "Z"}
