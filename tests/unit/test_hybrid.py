"""Hybrid initial-plan regressions."""
from pathlib import Path

import pytest

from solver import engine
from solver.diagnostics.verifier import verify_solution
from solver.models import Guest, SolverProblem, SolverStatus, Table


def example():
    return SolverProblem(
        event_id="hybrid",
        guests=[Guest(guest_id=str(i), name=str(i), preferred_table_id="A" if i < 2 else "B")
                for i in range(4)],
        tables=[Table(table_id=t, name=t, capacity=2, zone="Warm") for t in "AB"],
    )


def test_timeout_keeps_verified_local_swaps(monkeypatch):
    problem = example()
    seed = {"0": "B", "1": "B", "2": "A", "3": "A"}
    monkeypatch.setattr(engine, "solve_greedy_baseline", lambda *a, **kw: (seed, {}))
    monkeypatch.setattr(engine.cp_model.CpSolver, "solve", lambda *a: engine.cp_model.UNKNOWN)
    plan = engine.solve_seating(problem)
    assert plan.solver_status == SolverStatus.FEASIBLE
    assert plan.satisfaction_score == 100
    assert plan.objective_value == plan.objective_bound
    assert verify_solution(problem, plan.assignments).is_valid


def test_incomplete_seed_uses_full_model(monkeypatch):
    monkeypatch.setattr(engine, "solve_greedy_baseline", lambda *a, **kw: ({}, {}))
    plan = engine.solve_seating(example())
    assert plan.solver_status == SolverStatus.OPTIMAL
    assert len(plan.assignments) == 4


def test_large_neighborhood_does_not_claim_global_optimality():
    path = Path(__file__).resolve().parents[2] / "datasets/synthetic/wedding_200.json"
    problem = SolverProblem.model_validate_json(path.read_bytes())
    plan = engine.solve_seating(problem)
    assert plan.solver_status == SolverStatus.FEASIBLE
    assert plan.objective_value <= plan.objective_bound
    assert verify_solution(problem, plan.assignments).is_valid


def test_expired_budget_skips_cp(monkeypatch):
    problem = example()
    problem.time_limit_seconds = 1e-9
    monkeypatch.setattr(engine.cp_model.CpSolver, "solve", lambda *a: pytest.fail("expired"))
    plan = engine.solve_seating(problem)
    assert plan.solver_status == SolverStatus.FEASIBLE
    assert verify_solution(problem, plan.assignments).is_valid
