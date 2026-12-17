"""Offline regression checks for Phase 3. No AWS credentials or endpoints are used."""
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import boto3
import pytest
from botocore.awsrequest import AWSResponse

from backend.models.domain import Event, Guest, JobStatus, OptimizationJob, PlanMode, SeatingPlan, SolverStatus, Table
from backend.repositories.dynamodb_repo import ConflictError, DynamoEventStore, InMemoryEventStore
from backend.services.optimization_service import OptimizationService
from infrastructure.package_function import stage

ROOT = Path(__file__).resolve().parents[2]


def setup_store():
    store = InMemoryEventStore()
    store.create_event(Event(event_id="e", organizer_id="o", name="Test", event_date="2026"))
    store.put_guest("e", Guest(guest_id="a", name="A"))
    store.put_table("e", Table(table_id="t", name="T", zone="Z", capacity=2))
    return store


def test_finished_job_survives_launcher_and_replayed_tasks():
    store = setup_store()
    steps = []

    def launch(arn, payload):
        steps.append(payload)
        checked = svc.step_validate_and_precheck(payload)
        result = svc.step_run_solver(checked)
        steps.append(result)
        assert svc.step_verify_and_persist(result)["outcome"] == "SUCCEEDED"
        return "local-execution"

    svc = OptimizationService(store, launch, "local")
    job, replay = svc.start_optimization("e", "o", "key")
    assert not replay and job.status == JobStatus.SUCCEEDED
    assert job.execution_arn == "local-execution"
    assert svc.step_verify_and_persist(steps[1])["plan_version"] == 1
    assert svc.step_mark_failed(steps[0])["outcome"] == "SUCCEEDED"
    assert len(store.list_plans("e")) == 1
    plan = store.get_plan("e", 1)
    plan.assignments.clear()
    plan.disruption_metrics.affected_table_ids.append("other")
    assert store.get_plan("e", 1).assignments == {"a": "t"}
    assert "other" not in store.get_plan("e", 1).disruption_metrics.affected_table_ids


def test_failed_launch_is_visible_and_safe_to_replay():
    store = setup_store()
    def fail(*args):
        raise RuntimeError("local failure")
    svc = OptimizationService(store, fail, "local")
    with pytest.raises(RuntimeError):
        svc.start_optimization("e", "o", "k")
    job, replay = svc.start_optimization("e", "o", "k")
    assert replay and job.status == JobStatus.FAILED


def test_stale_edit_and_stale_publication_do_not_write():
    store = setup_store()
    original = store.get_event("e")
    svc = OptimizationService(store, state_machine_arn="")
    job, _ = svc.start_optimization("e", "o", "k")
    store.bump_event_version("e", 1)
    with pytest.raises(ConflictError):
        store.commit_edit(original, [Guest(guest_id="a", name="Changed")])
    assert store.get_guest("e", "a").name == "A"
    plan = SeatingPlan(plan_version=1, base_event_version=1, solver_status=SolverStatus.FEASIBLE)
    assert store.publish(job, plan).status == JobStatus.STALE
    assert not store.list_plans("e")


def test_concurrent_reservations_and_duplicate_requests():
    store = setup_store()
    svc = OptimizationService(store, lambda *_: "local", "local")
    barrier = Barrier(50)
    def run(i):
        version = store.next_plan_version("e")
        barrier.wait(timeout=10)
        job, replay = svc.start_optimization("e", "o", "one-key")
        return version, job.job_id, replay
    with ThreadPoolExecutor(50) as pool:
        versions, ids, replay = zip(*pool.map(run, range(50)))
    assert len(set(versions)) == 50 and len(set(ids)) == 1 and sum(replay) == 49


def test_dynamo_wire_transactions_and_counter(monkeypatch):
    # Capture the SDK's serialized requests before transport. All responses are synthetic.
    resource = boto3.resource("dynamodb", region_name="us-east-1", endpoint_url="http://127.0.0.1:1",
                              aws_access_key_id="local", aws_secret_access_key="local")
    repo = DynamoEventStore("local-table", dynamodb_resource=resource, s3_client=object())
    calls = []
    class Raw:
        def stream(self, **kw):
            yield b'{"Attributes":{"last_version":{"N":"2"}}}'
    def capture(request, **kwargs):
        calls.append(json.loads(request.body))
        return AWSResponse(request.url, 200, {}, Raw())
    monkeypatch.setattr(resource.meta.client._endpoint.http_session, "send", capture)
    job = OptimizationJob(event_id="e", organizer_id="o", snapshot_event_version=1, job_id="j", mode=PlanMode.INITIAL)
    assert repo.claim_job("key", job) == "j"
    assert len(calls[-1]["TransactItems"]) == 2
    repo.update_job(job, JobStatus.VERIFYING, "Checking")
    assert calls[-1]["ExpressionAttributeValues"][":v0"] == {"S": "VERIFYING"}
    assert repo.next_plan_version("e") == 2
    plan = SeatingPlan(plan_version=2, base_event_version=1, solver_status=SolverStatus.FEASIBLE,
                       assignments={"a": "t"})
    job.status = JobStatus.SUCCEEDED
    job.resulting_plan_version = 2
    repo.publish(job, plan)
    guard, put, update = calls[-1]["TransactItems"]
    assert guard["ConditionCheck"]["ExpressionAttributeValues"][":expected"] == {"N": "1"}
    assert put["Put"]["Item"]["assignments"] == {"M": {"a": {"S": "t"}}}
    assert update["Update"]["Key"]["PK"]["S"] == "JOB#j"
    event = setup_store().get_event("e")
    repo.commit_edit(event, [Guest(guest_id=str(i), name="A") for i in range(205)], plan)
    assert [len(c["TransactItems"]) for c in calls[-3:]] == [100, 100, 9]
    assert "ConditionCheck" in calls[-1]["TransactItems"][0]


def test_workflow_and_staged_handlers(tmp_path):
    definition = json.loads((ROOT / "infrastructure/workflows/optimization_workflow.asl.json").read_text())
    states = definition["States"]
    assert definition["StartAt"] in states
    for state in states.values():
        for key in ("Default", "Next"):
            if key in state:
                assert state[key] in states
        for branch in state.get("Choices", []) + state.get("Catch", []):
            assert branch["Next"] in states
    for solver in (False, True):
        directory = tmp_path / str(solver)
        stage(directory, solver)
        script = ("import sys; sys.path.insert(0, '.'); import backend.handlers.api_handler, "
                  "backend.handlers.workflow_handler; assert 'ortools' not in sys.modules")
        if solver:
            script += "; import solver.engine"
        else:
            assert not (directory / "solver/engine.py").exists()
        subprocess.run([sys.executable, "-I", "-c", script], cwd=directory, check=True)
