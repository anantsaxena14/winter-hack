"""Phase 3 unit tests for domain models, DynamoDB keys, validation, graph, and datasets."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from backend.models.domain import (
    AuditRecord,
    Event,
    Guest,
    GuestRelationship,
    IdempotencyRecord,
    OptimizationJob,
    Organizer,
    SeatingAssignment,
    SeatingConstraint,
    SeatingPlan,
    Table,
)
from backend.repositories.dynamodb_keys import (
    decode_cursor,
    encode_cursor,
    from_dynamodb_safe,
    serialize_audit,
    serialize_assignment,
    serialize_constraint,
    serialize_event,
    serialize_guest,
    serialize_idempotency,
    serialize_job,
    serialize_organizer,
    serialize_plan,
    serialize_relationship,
    serialize_table,
    to_dynamodb_safe,
    zero_pad_version,
)
from backend.validators.input_validator import (
    export_guests_csv,
    parse_guests_csv,
    sanitize_csv_cell,
    validate_problem_input,
)
from solver.constraints.spec import (
    HARD_CONSTRAINTS,
    is_guest_compatible_with_table,
)
from solver.models import (
    AgeCategory,
    ConstraintRuleType,
    DraughtExposure,
    RelationType,
    RsvpStatus,
    SolverProblem,
    SolverStatus,
    SolverWeights,
)
from solver.objectives.weights import (
    guest_table_affinity_score,
    normalized_family_pair_weight,
)
from solver.preprocessing.relationship_graph import build_relationship_graph

ROOT = Path(__file__).resolve().parents[2]


def test_domain_models_and_guards() -> None:
    elder = Guest(guest_id="G1", name="Dadi", age_category=AgeCategory.ELDER)
    assert elder.is_elderly is True

    with pytest.raises(ValueError):
        Table(table_id="T1", name="Bad", capacity=4, wheelchair_capacity=5, zone="Warm")

    with pytest.raises(ValueError):
        GuestRelationship(
            rel_id="R1",
            guest_a_id="G1",
            guest_b_id="G1",
            relation_type=RelationType.MUST_SEPARATE,
        )


def test_dynamodb_keys_and_serialization_for_all_entities() -> None:
    now = datetime(2026, 12, 17, 7, 30, tzinfo=timezone.utc)
    org = Organizer(organizer_id="sub-1", email="a@example.com", display_name="Anant", created_at=now)
    ev = Event(event_id="evt-1", organizer_id="sub-1", name="Wedding", event_date="2026-12-21", created_at=now, updated_at=now)
    g = Guest(guest_id="G1", name="Guest One", family_id="F1")
    t = Table(table_id="T1", name="Table 1", capacity=10, wheelchair_capacity=2, zone="Warm", x=10.5, y=20.25)
    rel = GuestRelationship(rel_id="R1", guest_a_id="G1", guest_b_id="G2", relation_type=RelationType.PREFER_TOGETHER)
    con = SeatingConstraint(constraint_id="C1", rule_type=ConstraintRuleType.ELDER_WARMTH, weight=90)
    plan = SeatingPlan(plan_version=3, base_event_version=2, solver_status=SolverStatus.OPTIMAL, satisfaction_score=93.5, created_at=now)
    assign = SeatingAssignment(plan_version=3, guest_id="G1", table_id="T1", is_locked=True)
    job = OptimizationJob(job_id="J1", event_id="evt-1", organizer_id="sub-1", snapshot_event_version=2, created_at=now, updated_at=now)
    audit = AuditRecord(audit_id="A1", event_id="evt-1", actor_id="sub-1", action="CREATE", summary="Init", event_version_before=1, event_version_after=2, timestamp=now)
    idemp = IdempotencyRecord(organizer_id="sub-1", idempotency_key="k1", job_id="J1", expires_at=1900000000)

    assert serialize_organizer(org)["PK"] == "ORG#sub-1"
    ev_item = serialize_event(ev)
    assert ev_item["PK"] == "EVENT#evt-1" and ev_item["GSI1PK"] == "ORG#sub-1"
    assert serialize_guest("evt-1", g)["SK"] == "GUEST#G1"
    t_item = serialize_table("evt-1", t)
    assert isinstance(t_item["x"], Decimal)
    assert from_dynamodb_safe(to_dynamodb_safe({"x": 10.5, "n": 4})) == {"x": 10.5, "n": 4}
    assert serialize_relationship("evt-1", rel)["SK"] == "REL#R1"
    assert serialize_constraint("evt-1", con)["SK"] == "CONSTRAINT#C1"
    assert serialize_plan("evt-1", plan)["SK"] == f"PLAN#{zero_pad_version(3)}"
    assert serialize_assignment("evt-1", assign)["GSI1PK"] == "EVENT#evt-1#PLAN#000003"
    assert serialize_job(job)["GSI1PK"] == "JOB#J1"
    assert serialize_audit(audit)["SK"].startswith("AUDIT#")
    assert serialize_idempotency(idemp)["PK"] == "IDEMP#sub-1#k1"

    cursor = encode_cursor({"PK": "EVENT#evt-1", "SK": "GUEST#G1"})
    assert decode_cursor(cursor) == {"PK": "EVENT#evt-1", "SK": "GUEST#G1"}


def test_csv_import_export_and_formula_injection_protection() -> None:
    assert sanitize_csv_cell("=CMD|' /C calc'!A0") == "'=CMD|' /C calc'!A0"
    assert sanitize_csv_cell("+1+1") == "'+1+1"
    assert sanitize_csv_cell("-2+3") == "'-2+3"
    assert sanitize_csv_cell("@SUM(A1)") == "'@SUM(A1)"
    assert sanitize_csv_cell("Meera Kapoor") == "Meera Kapoor"

    sample_csv = (ROOT / "datasets" / "samples" / "sample_guests.csv").read_text(encoding="utf-8")
    guests, errors = parse_guests_csv(sample_csv)
    assert errors == []
    assert len(guests) == 25

    malicious_csv = "guest_id,name\nG1,=1+1\nG1,Valid Name\n"
    parsed, bad_errors = parse_guests_csv(malicious_csv)
    assert len(parsed) == 0
    assert len(bad_errors) == 2

    exported = export_guests_csv([Guest(guest_id="G9", name="Asha", notes="=HYPERLINK()")])
    assert "'=HYPERLINK()" in exported


def test_input_validator_detects_duplicates_dangling_and_bad_locks() -> None:
    problem = SolverProblem(
        event_id="evt-bad",
        guests=[
            Guest(guest_id="G1", name="Same Name", is_locked=True, assigned_table_id="T99"),
            Guest(guest_id="G1", name="Same Name"),
        ],
        tables=[Table(table_id="T1", name="T1", capacity=10, zone="Warm")],
        relationships=[
            GuestRelationship(
                rel_id="R1",
                guest_a_id="G1",
                guest_b_id="MISSING",
                relation_type=RelationType.MUST_SEPARATE,
            )
        ],
    )
    rep = validate_problem_input(problem)
    assert not rep.is_valid
    assert any("Duplicate guest IDs" in e for e in rep.errors)
    assert any("unknown guest_b_id" in e for e in rep.errors)
    assert any("unknown table 'T99'" in e for e in rep.errors)
    assert len(rep.warnings) == 1


def test_relationship_graph_cycles_deduplication_and_contradictions() -> None:
    guests = [
        Guest(guest_id="A", name="A", prefer_with_guest_ids=["B"]),
        Guest(guest_id="B", name="B", prefer_with_guest_ids=["A"]),
        Guest(guest_id="C", name="C"),
        Guest(guest_id="D", name="D", rsvp_status=RsvpStatus.CANCELLED),
    ]
    rels = [
        GuestRelationship(rel_id="R1", guest_a_id="A", guest_b_id="B", relation_type=RelationType.MUST_SIT_TOGETHER),
        GuestRelationship(rel_id="R2", guest_a_id="B", guest_b_id="C", relation_type=RelationType.MUST_SIT_TOGETHER),
        GuestRelationship(rel_id="R3", guest_a_id="C", guest_b_id="A", relation_type=RelationType.MUST_SIT_TOGETHER),
        GuestRelationship(rel_id="R4", guest_a_id="A", guest_b_id="C", relation_type=RelationType.MUST_SEPARATE),
        GuestRelationship(rel_id="R5", guest_a_id="A", guest_b_id="D", relation_type=RelationType.MUST_SEPARATE),
    ]
    graph = build_relationship_graph(guests, rels)
    assert "D" not in graph.confirmed_ids
    assert graph.together_components == [["A", "B", "C"]]
    assert ("A", "D") not in graph.must_separate_pairs
    assert len(graph.contradictions) == 1
    assert ("A", "B") not in graph.prefer_together_pairs  # redundant with mandatory together

    # Verify non-mandatory friend preference deduplication
    g2 = [
        Guest(guest_id="X", name="X", prefer_with_guest_ids=["Y"]),
        Guest(guest_id="Y", name="Y", prefer_with_guest_ids=["X"]),
    ]
    graph2 = build_relationship_graph(g2, [])
    assert list(graph2.prefer_together_pairs.keys()) == [("X", "Y")]


def test_constraints_and_normalized_weights() -> None:
    assert len(HARD_CONSTRAINTS) == 11

    wc_elder = Guest(
        guest_id="G1",
        name="Dadi",
        is_elderly=True,
        requires_wheelchair=True,
        mandatory_warmth=True,
    )
    soft_elder = Guest(guest_id="G2", name="Nana", is_elderly=True, mandatory_warmth=False)

    cold_no_wc = Table(
        table_id="T_COLD",
        name="Gate",
        capacity=10,
        wheelchair_capacity=0,
        zone="Entrance",
        warmth_rating=2,
        draught_exposure=DraughtExposure.HIGH,
        near_entrance=True,
    )
    warm_wc = Table(
        table_id="T_WARM",
        name="Heated",
        capacity=10,
        wheelchair_capacity=2,
        zone="Accessible",
        warmth_rating=5,
        draught_exposure=DraughtExposure.LOW,
    )

    assert not is_guest_compatible_with_table(wc_elder, cold_no_wc)
    assert is_guest_compatible_with_table(wc_elder, warm_wc)
    # Soft elder prefers warm table, but is not hard-blocked from general/cold tables
    assert is_guest_compatible_with_table(soft_elder, cold_no_wc)

    weights = SolverWeights()
    assert guest_table_affinity_score(soft_elder, warm_wc, weights) > guest_table_affinity_score(
        soft_elder, cold_no_wc, weights
    )
    assert normalized_family_pair_weight(2, 85) > normalized_family_pair_weight(12, 85)


def test_synthetic_datasets_integrity() -> None:
    raw_400 = json.loads((ROOT / "datasets" / "synthetic" / "winter_wedding_400.json").read_text(encoding="utf-8"))
    prob_400 = SolverProblem.model_validate(raw_400)

    confirmed = [g for g in prob_400.guests if g.rsvp_status == RsvpStatus.CONFIRMED]
    assert len(confirmed) == 400
    assert len(prob_400.tables) == 42
    assert sum(t.capacity for t in prob_400.tables) == 420
    assert sum(t.wheelchair_capacity for t in prob_400.tables) >= sum(
        1 for g in confirmed if g.requires_wheelchair
    )
    assert sum(t.capacity for t in prob_400.tables if t.is_vip_only) >= sum(
        1 for g in confirmed if g.is_vip
    )

    rep = validate_problem_input(prob_400)
    assert rep.is_valid, rep.errors

    graph = build_relationship_graph(prob_400.guests, prob_400.relationships)
    assert graph.contradictions == []
