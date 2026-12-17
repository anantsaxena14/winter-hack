"""Time complete local workflow calls for initial plans and late arrivals."""
import csv
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
before = "--before" in sys.argv
sys.path.insert(0, str(ROOT / ".pytest_cache/phase3-before" if before else ROOT))
sys.path.append(str(ROOT / "tests/benchmarks"))
os.environ.update(AWS_EC2_METADATA_DISABLED="true", STATE_MACHINE_ARN="", LOG_LEVEL="CRITICAL")

import json
from compare_phase2 import cases
from backend.handlers.workflow_handler import handle_workflow_step
from backend.models.domain import Event, PlanMode, SeatingPlan, SolverStatus
from backend.repositories.dynamodb_repo import InMemoryEventStore
from backend.services.optimization_service import OptimizationService
from solver.diagnostics.verifier import verify_solution
from solver.models import SolverProblem


def run(problem, mode):
    store = InMemoryEventStore()
    store.create_event(Event(event_id="e", organizer_id="o", name="Offline", event_date="2026",
                             accepted_plan_version=1 if problem.previous_assignments else None))
    if problem.previous_assignments:
        store.put_plan("e", SeatingPlan(plan_version=1, base_event_version=1, mode=PlanMode.INITIAL,
                       solver_status=SolverStatus.FEASIBLE, assignments=problem.previous_assignments))
    store.batch_put_guests("e", problem.guests)
    for table in problem.tables:
        store.put_table("e", table)
    for rel in problem.relationships:
        store.put_relationship("e", rel)
    for rule in problem.constraints:
        store.put_constraint("e", rule)
    service = OptimizationService(store)
    t = time.perf_counter()
    job, _ = service.start_optimization("e", "o", "key", mode, time_limit_seconds=10)
    payload = dict(job_id=job.job_id, snapshot_ref=job.input_snapshot_ref, event_id="e", mode=mode.value)
    for task in ["validate_precheck", "solve", "verify_persist"]:
        payload = handle_workflow_step({**payload, "task": task}, store=store)
    ms = (time.perf_counter() - t) * 1000
    assert payload["outcome"] == "SUCCEEDED", payload
    plan = store.get_plan("e", payload["plan_version"])
    check = verify_solution(problem, plan.assignments, allow_partial=False)
    assert check.is_valid
    return round(ms, 3), plan.execution_ms, len(plan.assignments), check.satisfaction_score, plan.disruption_metrics.moved_guests


if __name__ == "__main__":
    version = "before" if before else "after"
    with (ROOT / f"docs/phase3-workflows-{version}.csv").open("w", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["size", "case", "run", "workflow_ms", "solver_ms", "assigned", "satisfaction", "moved"])
        for size, name in [(400, "winter_wedding_400"), (800, "wedding_800")]:
            base = SolverProblem.model_validate_json((ROOT / f"datasets/synthetic/{name}.json").read_bytes())
            previous = base.model_copy(deep=True)
            previous.previous_assignments = json.loads((ROOT / f"docs/phase2-seed-{size}.json").read_text())
            mixed = dict(cases(previous))["late_family_cancel_two"]
            for problem, mode in [(base, PlanMode.INITIAL), (mixed, PlanMode.INCREMENTAL)]:
                for i in range(3):
                    row = [size, mode.value, i + 1, *run(problem, mode)]
                    writer.writerow(row)
                    print(row, flush=True)
