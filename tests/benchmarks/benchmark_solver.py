"""Reproducible benchmark comparing Greedy baseline vs. CP-SAT across dataset sizes."""

from __future__ import annotations

import json
import sys
import time
import tracemalloc
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from solver.diagnostics.verifier import verify_solution
from solver.engine import SolveOptions, solve_seating
from solver.models import RsvpStatus, SolverProblem
from solver.preprocessing.greedy_baseline import solve_greedy_baseline


def benchmark_dataset(path: Path, time_limit: float = 8.0) -> dict:
    raw = json.loads(path.read_text(encoding="utf-8"))
    problem = SolverProblem.model_validate(raw)
    problem.time_limit_seconds = time_limit
    confirmed_count = sum(1 for g in problem.guests if g.rsvp_status == RsvpStatus.CONFIRMED)

    # 1. Greedy baseline
    t0 = time.perf_counter_ns()
    greedy_assign, greedy_unassigned = solve_greedy_baseline(problem)
    greedy_ms = round((time.perf_counter_ns() - t0) / 1_000_000, 2)
    greedy_ver = verify_solution(problem, greedy_assign, allow_partial=False)

    # 2. CP-SAT with greedy hint (isolate the hint from hybrid search)
    tracemalloc.start()
    plan_hint = solve_seating(problem, SolveOptions(use_hybrid=False, use_greedy_hint=True, use_symmetry_breaking=False))
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    # 3. CP-SAT without hint (ablation check)
    plan_no_hint = solve_seating(problem, SolveOptions(use_hybrid=False, use_greedy_hint=False, use_symmetry_breaking=False))

    return {
        "dataset": path.name,
        "confirmed": confirmed_count,
        "tables": len(problem.tables),
        "greedy_ms": greedy_ms,
        "greedy_assigned": len(greedy_assign),
        "greedy_unassigned": len(greedy_unassigned),
        "greedy_violations": len(greedy_ver.violations),
        "greedy_satisfaction": greedy_ver.satisfaction_score,
        "cpsat_hint_status": plan_hint.solver_status.value,
        "cpsat_hint_ms": plan_hint.execution_ms,
        "cpsat_hint_assigned": len(plan_hint.assignments),
        "cpsat_hint_violations": plan_hint.mandatory_violations,
        "cpsat_hint_satisfaction": plan_hint.satisfaction_score,
        "cpsat_hint_obj": plan_hint.objective_value,
        "cpsat_hint_bound": plan_hint.objective_bound,
        "peak_mem_mb": round(peak_bytes / (1024 * 1024), 2),
        "cpsat_nohint_ms": plan_no_hint.execution_ms,
        "cpsat_nohint_satisfaction": plan_no_hint.satisfaction_score,
        "cpsat_nohint_status": plan_no_hint.solver_status.value,
    }


def main() -> None:
    synth_dir = ROOT / "datasets" / "synthetic"
    files = [
        synth_dir / "wedding_25.json",
        synth_dir / "wedding_50.json",
        synth_dir / "wedding_100.json",
        synth_dir / "wedding_200.json",
        synth_dir / "winter_wedding_400.json",
        synth_dir / "wedding_800.json",
    ]
    results = [benchmark_dataset(f) for f in files]
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
