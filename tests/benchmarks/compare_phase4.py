"""Alternate real Phase 4 backend and pinned baseline in isolated offline processes."""
import argparse
import csv
import io
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from types import SimpleNamespace
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
BASE = "3c76019a7d139f196fa4f4392ef683371c28f9fe"


def worker(source, version, output, quick):
    def offline(event, args):
        if event == "socket.connect":
            raise RuntimeError("No network allowed in benchmark")
    sys.addaudithook(offline)
    os.environ.update(AWS_EC2_METADATA_DISABLED="true", STATE_MACHINE_ARN="", LOG_LEVEL="CRITICAL")
    sys.path.insert(0, str(source))
    from backend.handlers.api_handler import handle_api_request
    from backend.models.domain import Event, Organizer
    from backend.repositories.dynamodb_repo import InMemoryEventStore, _strip_dynamo_keys
    from backend.repositories.dynamodb_keys import serialize_guest
    from backend.services.email_service import EmailService
    from backend.services.event_service import EventService
    from backend.services.firebase_auth import VerifiedFirebaseUser
    from backend.services.optimization_service import OptimizationService
    from backend.validators.input_validator import (
        compute_seating_input_fingerprint, evaluate_event_invitation_readiness,
        export_guests_csv, parse_guests_csv,
    )
    from solver import engine  # Load native libraries outside the timed region.
    from solver.diagnostics.verifier import verify_solution
    from solver.models import Guest, PlanMode, RsvpStatus, SeatingPlan, SolverProblem, SolverStatus

    assert Path(engine.__file__).resolve().is_relative_to(source)
    user = VerifiedFirebaseUser(uid="o", email="local@example.com", email_verified=True,
                                display_name="Local", photo_url=None, sign_in_provider="google.com",
                                providers=["google.com", "password"])
    auth = SimpleNamespace(verify_id_token=lambda _: user, get_user_record=lambda _: user)
    rows, checks = [], {}

    def record(metric, ms, **extra):
        rows.append(dict(size=size, metric=metric, ms=round(ms, 4), **extra))

    def measure(metric, fn, count=7):
        samples = []
        for _ in range(count):
            t = perf_counter_ns()
            result = fn()
            samples.append((perf_counter_ns() - t) / 1e6)
        record(metric, statistics.median(samples))
        return result

    def setup(problem):
        store = InMemoryEventStore()
        store.upsert_organizer(Organizer(organizer_id="o", email=user.email, display_name="Local",
                                         auth_providers=user.providers, onboarding_completed=True))
        store.create_event(Event(event_id="e", organizer_id="o", name="Test", event_date="2026-12-20",
                                 weights=problem.weights))
        store.batch_put_guests("e", problem.guests)
        for table in problem.tables:
            store.put_table("e", table)
        for r in problem.relationships:
            store.put_relationship("e", r)
        for c in problem.constraints:
            store.put_constraint("e", c)
        email = EmailService(store=store, enabled=False)
        return store, email, OptimizationService(store, email_service=email)

    def api(method, path, body=None, compact=False):
        req = {"requestContext": {"http": {"method": method, "path": "/events/e" + path}},
               "headers": {"Authorization": "Bearer local"},
               "queryStringParameters": {"include_readiness": "false"} if compact else {},
               "body": json.dumps(body or {})}
        response = handle_api_request(req, store=store, firebase_auth=auth, opt_service=opt, email_service=email)
        assert response["statusCode"] == 200, str(response)[:400]
        return json.loads(response["body"])

    def fingerprint(p):
        return compute_seating_input_fingerprint(p.guests, p.tables, p.relationships, p.constraints, p.weights)

    def workflow(problem, mode):
        key = str(len(store.jobs))
        start = perf_counter_ns()
        job, replay = opt.start_optimization("e", "o", key, mode, time_limit_seconds=10)
        assert not replay
        launch_ms = (perf_counter_ns() - start) / 1e6
        payload = dict(job_id=job.job_id, snapshot_ref=job.input_snapshot_ref, event_id="e", mode=mode.value)
        durations = {}
        for step in (opt.step_validate_and_precheck, opt.step_run_solver, opt.step_verify_and_persist):
            t = perf_counter_ns()
            payload = step(payload)
            durations[step.__name__] = (perf_counter_ns() - t) / 1e6
        ms = (perf_counter_ns() - start) / 1e6
        assert payload["outcome"] == "SUCCEEDED", payload
        plan = store.get_plan("e", payload["plan_version"])
        check = verify_solution(problem, plan.assignments, allow_partial=False)
        assert check.is_valid, check.violations
        if mode == PlanMode.INCREMENTAL:
            record("launch", launch_ms)
            for name, duration in durations.items():
                record(name, duration)
            record("solver", plan.execution_ms)
        record(mode.value.lower(), ms, assigned=len(plan.assignments), satisfaction=check.satisfaction_score,
               moved=plan.disruption_metrics.moved_guests, violations=len(check.violations))

    for size, filename in [(400, "winter_wedding_400"), (800, "wedding_800")]:
        base = SolverProblem.model_validate_json((ROOT / f"datasets/synthetic/{filename}.json").read_bytes())
        store, email, opt = setup(base)
        guests = base.guests
        exported = measure("csv_export", lambda: export_guests_csv(guests))
        imported, errors = measure("csv_import", lambda: parse_guests_csv(exported))
        items = measure("serialize", lambda: [serialize_guest("e", g) for g in guests])
        decoded = measure("deserialize", lambda: [Guest.model_validate(_strip_dynamo_keys(i)) for i in items])
        assert decoded == guests
        fp = measure("fingerprint", lambda: fingerprint(base))
        readiness = measure("readiness", lambda: evaluate_event_invitation_readiness(guests))
        with_email = [g.model_copy(update={"email": f"guest{i//2}@example.com" if i % 5 else None,
                                          "invite_individually": i % 7 == 0,
                                          "is_family_representative": i % 11 == 0})
                      for i, g in enumerate(guests)]
        rich = measure("readiness_mixed", lambda: evaluate_event_invitation_readiness(with_email))
        draft = measure("dashboard_draft", lambda: api("GET", ""))
        guest_path = "/guests/" + guests[0].guest_id
        patch = {"notes": "Phase 4"}
        result = measure("patch_standard", lambda: api("PATCH", guest_path, patch))
        compact = measure("patch_ui", lambda: api("PATCH", guest_path, patch, version == "after"))
        assert compact["guest"] == result["guest"]
        assert result["invitation_readiness"] == EventService(store).get_invitation_readiness("e", "o")
        def patch_and_refresh():
            api("PATCH", guest_path, patch, version == "after")
            return api("GET", "/guests/readiness")
        assert measure("patch_plus_readiness", patch_and_refresh) == result["invitation_readiness"]
        tid = base.tables[0].table_id
        measure("table_patch", lambda: api("PATCH", "/tables/" + tid, {"x": 42}))
        ids = sorted(t.table_id for t in base.tables)
        def arrange():
            if version == "before":
                for i, tid in enumerate(ids):
                    api("PATCH", "/tables/" + tid, {"x": 100 + (i % 7)*140, "y": 125 + (i // 7)*145})
            else:
                assert api("POST", "/tables/arrange", {"table_ids": ids})["moved"] == len(ids)
        for table in base.tables:
            store.put_table("e", table.model_copy(update={"x": 0, "y": 0}))
        measure("arrange", arrange, 1)
        checks[size] = dict(exported=exported, imported=[g.model_dump(mode="json") for g in imported],
                            errors=errors, fingerprint=fp, readiness=readiness, rich=rich, guest=result["guest"],
                            grid=[(t.table_id, t.x, t.y) for t in store.list_tables("e")])
        store, email, opt = setup(base)
        if not quick:
            workflow(base, PlanMode.INITIAL)
        previous = json.loads((ROOT / f"docs/phase2-seed-{size}.json").read_text())
        assert verify_solution(base, previous).is_valid
        changed = base.model_copy(deep=True)
        changed.previous_assignments = previous
        for i in (10, 25):
            changed.guests[i].rsvp_status = RsvpStatus.CANCELLED
        changed.guests.extend(Guest(guest_id=f"late{i}", name=f"Late {i}", family_id="late",
                                    preferred_zone="Warm Indoor Pavilion") for i in range(5))
        store, email, opt = setup(changed)
        store.put_plan("e", SeatingPlan(plan_version=1, base_event_version=1, mode=PlanMode.INITIAL,
                       solver_status=SolverStatus.FEASIBLE, assignments=previous, status="ACCEPTED"))
        store.bump_event_version("e", 1, {"accepted_plan_version": 1, "finalized_seating_fingerprint": fp})
        finalized = measure("dashboard_finalized", lambda: api("GET", ""))
        for key, summary in (("draft", draft), ("finalized", finalized)):
            checks[size][key] = [summary["metrics"], summary["seating_lifecycle"],
                                 (summary["active_plan"] or {}).get("assignments")]
        for attempt in range(1 if quick else 5):
            start = len(rows)
            workflow(changed, PlanMode.INCREMENTAL)
            for row in rows[start:]:
                row["attempt"] = attempt + 1
        # Compare transporting an already serialized input through the same
        # inline DynamoDB response. No simulated latency or SDK network calls.
        from backend.repositories.dynamodb_repo import DynamoEventStore
        raw = changed.model_dump_json(exclude_defaults=True)
        table = SimpleNamespace(get_item=lambda **kwargs: {"Item": {"payload_json": raw}})
        ddb = DynamoEventStore(table_name="offline", dynamodb_resource=SimpleNamespace(Table=lambda _: table),
                               s3_client=object())
        ref = "ddb://EVENT#e/SNAP#j#input"
        def restore():
            if version == "before":
                return SolverProblem.model_validate(ddb.load_snapshot(ref))
            return SolverProblem.model_validate_json(ddb.load_snapshot_json(ref))
        assert measure("restore_snapshot", restore) == changed
    output.write_text(json.dumps([rows, checks]), encoding="utf8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--worker", nargs=3)
    args = parser.parse_args()
    if args.worker:
        source, version, output = args.worker
        return worker(Path(source), version, Path(output), args.quick)
    rows = []
    with TemporaryDirectory() as temp:
        baseline = Path(temp) / "baseline"
        archive = subprocess.check_output(["git", "archive", "--format=zip", BASE, "backend", "solver"], cwd=ROOT)
        with ZipFile(io.BytesIO(archive)) as z:
            z.extractall(baseline)
        versions = [("before", baseline), ("after", ROOT)]
        for run in range(args.runs):
            reference = None
            for version, source in versions[::1 if run % 2 == 0 else -1]:
                out = Path(temp) / "results.json"
                cmd = [sys.executable, "-B", "-X", "utf8", __file__, "--worker", str(source), version, str(out)]
                subprocess.run(cmd + (["--quick"] if args.quick else []), check=True, stdout=subprocess.DEVNULL)
                metrics, outputs = json.loads(out.read_text(encoding="utf8"))
                if reference is not None:
                    assert reference == outputs, "Output mismatch"
                reference = outputs
                rows.extend(dict(version=version, run=run+1, **item) for item in metrics)
            print(f"Pair {run+1} verified", flush=True)
    if not args.quick:
        with (ROOT / "docs/phase4-results.csv").open("w", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=["version","run","size","metric","ms","attempt","assigned",
                                                       "satisfaction","moved","violations"], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    for size, metric in dict.fromkeys((r["size"], r["metric"]) for r in rows):
        print(size, metric, [round(statistics.median(r["ms"] for r in rows if r["metric"] == metric
                            and r["version"] == version and r["size"] == size), 3) for version, _ in versions])


if __name__ == "__main__":
    main()
