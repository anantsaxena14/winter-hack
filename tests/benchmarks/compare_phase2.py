"""Paired before/after benchmark using identical accepted seating snapshots."""
import argparse
import csv
import json
import statistics
import subprocess
import sys
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from solver.diagnostics.verifier import compute_disruption_metrics, verify_solution
from solver.engine import solve_seating
from solver.incremental import reoptimizer
from solver.models import Guest, RsvpStatus, SolverProblem, SolverStatus


def cases(problem):
    yield "unchanged", problem
    cancelled = problem.model_copy(deep=True)
    for i in (10, 25):
        cancelled.guests[i].rsvp_status = RsvpStatus.CANCELLED
    yield "cancel_two", cancelled
    arrival = problem.model_copy(deep=True)
    arrival.guests.append(Guest(guest_id="new", name="New guest", preferred_zone="Warm Indoor Pavilion"))
    yield "arrival", arrival
    mixed = cancelled.model_copy(deep=True)
    mixed.guests.extend(Guest(guest_id=f"late{i}", name=f"Late {i}", family_id="late",
                              preferred_zone="Warm Indoor Pavilion") for i in range(5))
    yield "late_family_cancel_two", mixed
    reduced = problem.model_copy(deep=True)
    table = next(t for t in reduced.tables if t.table_id == "T-30")
    table.capacity = 5
    reduced.guests[49].is_elderly = True
    reduced.guests[49].mandatory_warmth = True
    yield "capacity_warmth", reduced
    outage = problem.model_copy(deep=True)
    next(t for t in outage.tables if t.table_id == "T-30").is_available = False
    yield "outage", outage


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--version", choices=["original", "phase2", "both"], default="both")
    parser.add_argument("--seconds", type=float, default=10)
    parser.add_argument("--output", type=Path, default=ROOT / "docs/phase2-results.csv")
    args = parser.parse_args()
    original = types.ModuleType("original_incremental")
    code = subprocess.check_output(["git", "show",
        "eb9871d6aa5608cd37b68e06a3de0c50e0d96941:solver/incremental/reoptimizer.py"], cwd=ROOT)
    exec(compile(code, "original_incremental.py", "exec"), original.__dict__)
    versions = [("original", original.solve_incremental), ("phase2", reoptimizer.solve_incremental)]
    if args.version != "both":
        versions = [v for v in versions if v[0] == args.version]
    rows = []
    for size, name in [(400, "winter_wedding_400"), (800, "wedding_800")]:
        base = SolverProblem.model_validate_json((ROOT / f"datasets/synthetic/{name}.json").read_bytes())
        base.time_limit_seconds = args.seconds
        snapshot = ROOT / f"docs/phase2-seed-{size}.json"
        if not snapshot.exists():
            snapshot.write_text(json.dumps(solve_seating(base).assignments, sort_keys=True))
        base.previous_assignments = json.loads(snapshot.read_text())
        assert verify_solution(base, base.previous_assignments, allow_partial=False).is_valid
        base.event_version += 1
        for case, problem in cases(base):
            times = {key: [] for key, _ in versions}
            for run in range(args.runs):
                for key, solve in versions[::1 if run % 2 == 0 else -1]:
                    copy = problem.model_copy(deep=True)
                    start = time.perf_counter()
                    plan = solve(copy)
                    ms = (time.perf_counter() - start) * 1000
                    times[key].append(ms)
                    check = verify_solution(problem, plan.assignments, allow_partial=False)
                    dm = compute_disruption_metrics(problem.previous_assignments, plan.assignments)
                    valid = check.is_valid and plan.solver_status in (SolverStatus.FEASIBLE, SolverStatus.OPTIMAL)
                    rows.append(dict(size=size, case=case, run=run+1, version=key, ms=round(ms, 3),
                                     status=plan.solver_status.value, tier=plan.reoptimization_tier,
                                     assigned=len(plan.assignments), violations=len(check.violations),
                                     moved=dm.moved_guests if valid else None,
                                     satisfaction=check.satisfaction_score if valid else None))
            print(size, case, [round(statistics.median(t), 2) for t in times.values()], flush=True)
    with args.output.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
