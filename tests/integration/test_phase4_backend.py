"""Phase 4 regressions using the real backend models with offline transports."""
import json
from types import SimpleNamespace
from unittest.mock import Mock

import boto3
import pytest
from botocore.awsrequest import AWSResponse

from backend.handlers.api_handler import handle_api_request
from backend.models.domain import Event, Organizer
from backend.repositories.dynamodb_repo import (
    DynamoEventStore, ForbiddenError, InMemoryEventStore, ValidationError,
)
from backend.services.email_service import EmailService
from backend.services.event_service import EventService
from backend.services.firebase_auth import VerifiedFirebaseUser
from backend.services.optimization_service import OptimizationService
from backend.validators.input_validator import evaluate_event_invitation_readiness
from solver.models import Guest, GuestRelationship, PlanMode, SeatingPlan, SolverProblem, SolverStatus, Table


@pytest.fixture
def store():
    repo = InMemoryEventStore()
    repo.create_event(Event(event_id="e", organizer_id="o", name="Local", event_date="2026-12-18"))
    repo.upsert_organizer(Organizer(organizer_id="o", email="o@example.com", display_name="Local",
                                    onboarding_completed=True))
    repo.put_guest("e", Guest(guest_id="a", name="Alice", family_id="F"))
    repo.put_table("e", Table(table_id="t", name="Main", zone="Z", capacity=8))
    return repo


def request(store, method, path, body, compact=False):
    user = VerifiedFirebaseUser(uid="o", email="o@example.com", email_verified=True, display_name="Local",
                                photo_url=None, sign_in_provider="google.com", providers=["google.com", "password"])
    auth = SimpleNamespace(verify_id_token=lambda _: user, get_user_record=lambda _: user)
    req = {"requestContext": {"http": {"method": method, "path": "/events/e/" + path}},
           "headers": {"Authorization": "Bearer local"},
           "queryStringParameters": {"include_readiness": "false"} if compact else {},
           "body": json.dumps(body)}
    res = handle_api_request(req, store=store, firebase_auth=auth, email_service=EmailService(store, enabled=False))
    assert res["statusCode"] == 200, res
    return json.loads(res["body"])


def test_compact_patch_and_table_edit_do_not_list_partitions(store, monkeypatch):
    for fn in ("list_all_guests", "list_tables"):
        monkeypatch.setattr(store, fn, Mock(side_effect=AssertionError("unexpected partition read")))
    result = request(store, "PATCH", "guests/a", {"name": "Updated"}, compact=True)
    assert "invitation_readiness" not in result
    assert result["guest"]["family_id"] == "F"
    assert request(store, "PATCH", "tables/t", {"x": 5})["table"]["capacity"] == 8


def test_standard_patch_uses_one_list_and_keeps_representatives_consistent(store):
    store.put_guest("e", Guest(guest_id="b", name="B", family_id="F", email="b@example.com",
                               is_family_representative=True))
    store.list_all_guests = Mock(wraps=store.list_all_guests)
    result = request(store, "PATCH", "guests/a", {"is_family_representative": True,
                     "email": "a@example.com", "enforce_email_validation": True})
    store.list_all_guests.assert_called_once_with("e")
    assert not store.get_guest("e", "b").is_family_representative
    assert result["invitation_readiness"] == evaluate_event_invitation_readiness(store.list_all_guests("e"))
    with pytest.raises(ValidationError):
        EventService(store).upsert_guest("e", "o", {"guest_id": "a", "email": None}, True, True)


def test_grid_one_revision_noop_conflict_and_ownership(store):
    for i in range(7):
        store.put_table("e", Table(table_id=str(i), name="Side", zone="Z", capacity=4))
    ids = [str(i) for i in range(7)] + ["t"]
    result = request(store, "POST", "tables/arrange", {"table_ids": ids})
    assert result == {"moved": 8, "event_version": 2}
    table = store.get_table("e", "t")
    assert (table.x, table.y, table.capacity) == (100, 270, 8)
    service = EventService(store)
    assert service.arrange_tables("e", "o", ids) == {"moved": 0, "event_version": 2}
    for bad in (ids[:-1], ids + ["t"], ids[:-1] + ["unknown"], None):
        with pytest.raises(ValidationError):
            service.arrange_tables("e", "o", bad)
    with pytest.raises(ForbiddenError):
        service.arrange_tables("e", "other", ids)
    assert store.get_event("e").event_version == 2


def test_delete_only_removes_related_edges(store):
    for i, (a, b) in enumerate([("a", "b"), ("c", "a"), ("c", "b")]):
        store.put_relationship("e", GuestRelationship(rel_id=str(i), guest_a_id=a, guest_b_id=b,
                                                      relation_type="PREFER_TOGETHER"))
    assert EventService(store).delete_guest("e", "o", "a") == 2
    assert store.get_guest("e", "a") is None
    assert [rel.rel_id for rel in store.list_relationships("e")] == ["2"]


def test_finalized_launch_reads_each_collection_once_and_protects_snapshot(store):
    store.put_plan("e", SeatingPlan(plan_version=1, base_event_version=1, solver_status=SolverStatus.FEASIBLE,
                                    assignments={"a": "t"}))
    store.bump_event_version("e", 1, {"accepted_plan_version": 1, "finalized_seating_fingerprint": "older"})
    methods = ("list_all_guests", "list_tables", "list_relationships", "list_constraints")
    for key in methods:
        setattr(store, key, Mock(wraps=getattr(store, key)))
    svc = OptimizationService(store, workflow_starter=lambda *_: "local", state_machine_arn="local",
                              email_service=EmailService(store, enabled=False))
    job, _ = svc.start_optimization("e", "o", "phase4", PlanMode.INCREMENTAL)
    for key in methods:
        getattr(store, key).assert_called_once_with("e")
    raw = store.load_snapshot(job.input_snapshot_ref)
    raw["guests"].clear()
    saved = SolverProblem.model_validate_json(store.load_snapshot_json(job.input_snapshot_ref))
    assert saved.guests[0].name == "Alice"
    assert saved.previous_assignments == {"a": "t"}
    ref = store.save_snapshot("e", "legacy", "input", saved.model_dump(mode="json"))
    assert SolverProblem.model_validate_json(store.load_snapshot_json(ref)) == saved


def test_dynamo_batches_coordinates_and_relationship_deletes(store, monkeypatch):
    resource = boto3.resource("dynamodb", region_name="us-east-1", endpoint_url="http://127.0.0.1:1",
                              aws_access_key_id="local", aws_secret_access_key="local")
    repo = DynamoEventStore("local-table", dynamodb_resource=resource, s3_client=object())
    calls = []

    class Raw:
        def stream(self, **kw):
            yield b"{}"

    def capture(req, **kw):
        calls.append(json.loads(req.body)["TransactItems"])
        return AWSResponse(req.url, 200, {}, Raw())

    monkeypatch.setattr(resource.meta.client._endpoint.http_session, "send", capture)
    ev = store.get_event("e")
    repo.commit_edit(ev, [], delete_guest_id="a", delete_rel_ids=tuple(str(i) for i in range(130)))
    assert [len(batch) for batch in calls] == [100, 33]
    assert calls[-1][-1]["Delete"]["Key"]["SK"]["S"] == "GUEST#a"
    assert "ConditionCheck" in calls[-1][0]
    calls.clear()
    repo.commit_edit(ev, [], tables=[Table(table_id=str(i), name="T", zone="Z", capacity=4, x=100.5)
                                     for i in range(84)])
    assert len(calls) == 1 and len(calls[0]) == 85
    assert calls[0][-1]["Put"]["Item"]["x"] == {"N": "100.5"}


def test_csv_duplicate_headers_extra_cells_and_spreadsheet_escaping():
    from backend.validators.input_validator import export_guests_csv, parse_guests_csv
    guests, errors = parse_guests_csv(
        "Guest_ID,Name,Name,notes\na,Old,Alice,=SUM(A1),extra\nb,Old,+Bad,name\n"
    )
    assert len(guests) == 1 and guests[0].name == "Alice"
    assert len(errors) == 1 and "formula" in errors[0]
    assert "'=SUM(A1)" in export_guests_csv(guests)


def test_snapshot_inline_and_overflow_json_compatibility(monkeypatch):
    from io import BytesIO
    from backend.repositories import dynamodb_repo
    table = Mock()
    s3 = Mock()
    repo = DynamoEventStore("local", "offline", SimpleNamespace(Table=lambda _: table), s3)
    payload = {"text": "winter", "values": [1, None, 3.25]}
    raw = json.dumps(payload)
    ref = repo.save_snapshot_json("e", "j", "input", raw)
    table.get_item.return_value = {"Item": table.put_item.call_args.kwargs["Item"]}
    assert json.loads(repo.load_snapshot_json(ref)) == payload
    assert repo.load_snapshot(ref) == payload
    monkeypatch.setattr(dynamodb_repo, "INLINE_SNAPSHOT_MAX_BYTES", 2)
    ref = repo.save_snapshot("e", "j", "input", payload)
    s3.get_object.return_value = {"Body": BytesIO(s3.put_object.call_args.kwargs["Body"])}
    assert json.loads(repo.load_snapshot_json(ref)) == payload


def test_summary_without_finalization_skips_unused_lists(store, monkeypatch):
    for fn in ("list_relationships", "list_constraints"):
        monkeypatch.setattr(store, fn, Mock(side_effect=AssertionError("unexpected list read")))
    summary = EventService(store).get_event_summary("e", "o")
    assert summary["seating_lifecycle"]["state"] == "NO_PLAN"


def test_dashboard_reuses_latest_and_keeps_older_accepted_plan(store):
    accepted = SeatingPlan(plan_version=1, base_event_version=1, solver_status=SolverStatus.FEASIBLE,
                           assignments={"a": "t"})
    store.put_plan("e", accepted)
    store.bump_event_version("e", 1, {"accepted_plan_version": 1})
    store.get_plan = Mock(wraps=store.get_plan)
    service = EventService(store)
    assert service.get_event_summary("e", "o")["active_plan"]["assignments"] == {"a": "t"}
    store.get_plan.assert_not_called()
    store.put_plan("e", accepted.model_copy(update={"plan_version": 2, "assignments": {}}))
    summary = service.get_event_summary("e", "o")
    store.get_plan.assert_called_once_with("e", 1)
    assert summary["active_plan"]["plan_version"] == 1
    assert summary["latest_plan_version"] == 2


def test_dynamo_history_skips_archived_pages_before_applying_limit():
    from backend.repositories.dynamodb_keys import serialize_plan
    table = Mock()
    repo = DynamoEventStore("local", "offline", SimpleNamespace(Table=lambda _: table), s3_client=object())
    current = SeatingPlan(plan_version=1, base_event_version=1, solver_status=SolverStatus.FEASIBLE)
    deleted = current.model_copy(update={"plan_version": 2, "is_deleted": True})
    cursor = {"PK": "EVENT#e", "SK": "PLAN#000002"}
    table.query.side_effect = [
        {"Items": [serialize_plan("e", deleted)], "LastEvaluatedKey": cursor},
        {"Items": [serialize_plan("e", current)]},
    ]
    assert repo.list_plans("e", limit=1)[0].plan_version == 1
    assert table.query.call_args.kwargs["ExclusiveStartKey"] == cursor
    assert table.query.call_args.kwargs["Limit"] == 1


def test_table_creation_drag_append_and_delete(store):
    service = EventService(store)
    def create(tid):
        service.upsert_table("e", "o", dict(table_id=tid, name=tid, zone="Z", capacity=4, grid_order=0))

    def cards():
        return request(store, "GET", "tables", {})["items"]

    for tid in ["Z", "A", "T-10", "T-02", "F", "G", "H"]:
        create(tid)
    original = cards()
    assert [t["table_id"] for t in original] == ["t", "Z", "A", "T-10", "T-02", "F", "G", "H"]
    assert (original[7]["x"], original[7]["y"]) == (100, 270)
    ids = ["H"] + [t["table_id"] for t in original[:-1]]
    service.arrange_tables("e", "o", ids)
    service.upsert_table("e", "o", {"table_id": "Z", "name": "New", "grid_order": 99}, True)
    create("B")
    assert [t["table_id"] for t in cards()] == ids + ["B"]
    assert sorted(cards(), key=lambda t: t["creation_order"])[0]["table_id"] == "t"
    service.delete_table("e", "o", "Z")
    assert [t["table_id"] for t in cards()] == [i for i in ids if i != "Z"] + ["B"]
    assert [(t["x"], t["y"]) for t in cards()] == [(t["x"], t["y"]) for t in original]
