"""Offline comparison. Run with --before against the saved pre-change tree."""
import csv
import json
import os
import statistics
import sys
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[2]
before = "--before" in sys.argv
source = ROOT / ".pytest_cache/phase3-before" if before else ROOT
if before and not (source / "backend").is_dir():
    # Phase 2 changed the solver but left this backend revision intact.
    revision = "eb9871d6aa5608cd37b68e06a3de0c50e0d96941"
    paths = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", revision, "backend"],
                                    cwd=ROOT, text=True).splitlines()
    for name in paths:
        if name.endswith(".py"):
            target = source / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(subprocess.check_output(["git", "show", f"{revision}:{name}"], cwd=ROOT))
if before and not (source / "solver").exists():
    import shutil
    shutil.copytree(ROOT / "solver", source / "solver", ignore=shutil.ignore_patterns("__pycache__"))
assert (source / "backend").is_dir()
sys.path.insert(0, str(source))
os.environ.update(AWS_EC2_METADATA_DISABLED="true", STATE_MACHINE_ARN="", LOG_LEVEL="CRITICAL")
start = time.perf_counter()
from backend.handlers.api_handler import handle_api_request
from backend.handlers.workflow_handler import handle_workflow_step
import_ms = (time.perf_counter() - start) * 1000
from backend.models.domain import Event, PlanMode, SeatingPlan, SolverStatus
from backend.repositories.dynamodb_repo import DynamoEventStore, InMemoryEventStore
from backend.services.optimization_service import OptimizationService
from solver.models import SolverProblem
from solver.diagnostics.verifier import verify_solution

rows = []


def record(size, name, values, unit="ms"):
    print(size, name, round(statistics.median(values), 3), unit, flush=True)
    rows.extend((size, name, run, round(v, 4), unit) for run, v in enumerate(values, 1))


def measure(size, name, fn, repeats=15):
    times = []
    for i in range(repeats):
        t = time.perf_counter()
        fn(i)
        times.append(1000 * (time.perf_counter() - t))
    record(size, name, times)


def bench(size, filename):
    problem = SolverProblem.model_validate_json((ROOT / f"datasets/synthetic/{filename}.json").read_bytes())
    seed = json.loads((ROOT / f"docs/phase2-seed-{size}.json").read_text())
    store = InMemoryEventStore()
    store.create_event(Event(event_id="e", organizer_id="o", name="Local", event_date="2026", accepted_plan_version=1))
    for g in problem.guests:
        g.assigned_table_id = seed.get(g.guest_id)
    store.batch_put_guests("e", problem.guests)
    for t in problem.tables:
        store.put_table("e", t)
    for r in problem.relationships:
        store.put_relationship("e", r)
    plan = SeatingPlan(plan_version=1, base_event_version=1, mode=PlanMode.INITIAL,
                       solver_status=SolverStatus.FEASIBLE, assignments=seed, status="ACCEPTED")
    store.put_plan("e", plan)
    fake = MagicMock()
    ddb = DynamoEventStore("test", dynamodb_resource=fake, s3_client=MagicMock())
    ddb.put_plan("e", plan)
    table = fake.Table.return_value
    record(size, "plan_items", [table.put_item.call_count +
           table.batch_writer.return_value.__enter__.return_value.put_item.call_count], "items")
    def api(method, path, body=None):
        req = {"rawPath": "/events/e" + path, "headers": {}, "body": json.dumps(body or {}),
               "requestContext": {"http": {"method": method}, "authorizer": {"jwt": {"claims": {"sub": "o"}}}}}
        r = handle_api_request(req, store=store)
        assert r["statusCode"] == 200, str(r)[:200]
    measure(size, "guest_patch", lambda i: api("PATCH", "/guests/G-0001", {"notes": str(i)}))
    measure(size, "guest_page", lambda i: api("GET", "/guests"))
    measure(size, "summary", lambda i: api("GET", ""))
    measure(size, "plan_get", lambda i: api("GET", "/plans/1"))
    svc = OptimizationService(store)
    api("PATCH", "/guests/G-0011", {"rsvp_status": "CANCELLED"})
    def workflow(i):
        job, _ = svc.start_optimization("e", "o", f"job{i}", PlanMode.INCREMENTAL)
        payload = dict(job_id=job.job_id, snapshot_ref=job.input_snapshot_ref, event_id="e", mode="INCREMENTAL")
        for task in ["validate_precheck", "solve", "verify_persist"]:
            payload = handle_workflow_step({**payload, "task": task}, store=store)
        assert payload["outcome"] == "SUCCEEDED", payload
        return payload["plan_version"]
    measure(size, "incremental_workflow", workflow, 5)
    problem.guests[10].rsvp_status = type(problem.guests[10].rsvp_status).CANCELLED
    for candidate in store.list_plans("e"):
        if candidate.plan_version != 1:
            assert verify_solution(problem, candidate.assignments).is_valid
    measure(size, "accept", lambda i: svc.accept_plan("e", "o", 2 + i), 5)
    for count in (10, 50):
        barrier = threading.Barrier(count)
        def race(i):
            barrier.wait()
            try:
                return svc.start_optimization("e", "o", f"shared{count}", PlanMode.INCREMENTAL)[0].job_id
            except Exception:
                return None
        with ThreadPoolExecutor(count) as pool:
            jobs = list(pool.map(race, range(count)))
        record(size, f"replays_{count}", [sum(j is not None for j in jobs)], "successful")
        assert len(set(jobs) - {None}) == 1
        barrier = threading.Barrier(count)
        def allocate(_):
            v = store.next_plan_version("e")
            barrier.wait()
            store.put_plan("e", plan.model_copy(update={"plan_version": v}))
            return v
        with ThreadPoolExecutor(count) as pool:
            record(size, f"unique_{count}", [len(set(pool.map(allocate, range(count))))], "versions")


    api("PATCH", "/guests/G-0026", {"rsvp_status": "CANCELLED"})
    problem.guests[25].rsvp_status = type(problem.guests[25].rsvp_status).CANCELLED
    for count in (10, 50):
        barrier = threading.Barrier(count)
        def concurrent(i):
            barrier.wait()
            return workflow(f"batch-{count}-{i}")
        with ThreadPoolExecutor(count) as pool:
            start = time.perf_counter()
            versions = list(pool.map(concurrent, range(count)))
            elapsed = 1000 * (time.perf_counter() - start)
        record(size, f"workflows_{count}", [elapsed])
        record(size, f"published_{count}", [len(set(versions))], "versions")
        for v in set(versions):
            assert verify_solution(problem, store.get_plan("e", v).assignments).is_valid


imports = [import_ms]
for _ in range(4):
    output = subprocess.check_output([sys.executable, "-c",
        "import time;t=time.perf_counter();import backend.handlers.api_handler,backend.handlers.workflow_handler;"
        "print(1000*(time.perf_counter()-t))"], cwd=source, text=True)
    imports.append(float(output.splitlines()[-1]))
record(0, "handler_import", imports)
bench(400, "winter_wedding_400")
bench(800, "wedding_800")
with (ROOT / "docs" / ("phase3-before.csv" if before else "phase3-after.csv")).open("w", newline="") as out:
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["size", "metric", "iteration", "value", "unit"])
    writer.writerows(rows)
