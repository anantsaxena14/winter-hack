"""Compare initial plans against the original engine with shared, unchanged dependencies."""
import argparse
import json
import subprocess
import sys
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from solver import engine
from solver.diagnostics.verifier import verify_solution
from solver.models import SolverProblem


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("version", choices=["baseline", "hybrid"])
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--seconds", type=float, default=8)
    args = parser.parse_args()
    module = engine
    if args.version == "baseline":
        source = subprocess.check_output(
            ["git", "show", "eb9871d6aa5608cd37b68e06a3de0c50e0d96941:solver/engine.py"], cwd=ROOT
        )
        module = types.ModuleType("baseline_engine")
        sys.modules[module.__name__] = module
        exec(compile(source, "baseline_engine.py", "exec"), module.__dict__)

    for run in range(args.runs):
        for size in [25, 50, 100, 200, 400, 800]:
            name = "winter_wedding_400" if size == 400 else f"wedding_{size}"
            problem = SolverProblem.model_validate_json((ROOT / "datasets/synthetic" / f"{name}.json").read_bytes())
            problem.time_limit_seconds = args.seconds
            start = time.perf_counter()
            plan = module.solve_seating(problem)
            ms = round(1000 * (time.perf_counter() - start), 2)
            check = verify_solution(problem, plan.assignments, allow_partial=False)
            print(json.dumps(dict(version=args.version, run=run+1, size=size, ms=ms,
                status=plan.solver_status.value, assigned=len(plan.assignments),
                violations=len(check.violations), satisfaction=check.satisfaction_score,
                objective=plan.objective_value)), flush=True)


if __name__ == "__main__":
    main()
