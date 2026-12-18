"""Access-pattern-driven DynamoDB key builders and item serialization helpers."""

from __future__ import annotations

import base64
import json
from datetime import datetime
from decimal import Decimal
from typing import Any

from backend.models.domain import (
    SCHEMA_VERSION,
    AuditRecord,
    Event,
    Guest,
    GuestRelationship,
    IdempotencyRecord,
    InvitationRecord,
    OptimizationJob,
    Organizer,
    SeatingAssignment,
    SeatingConstraint,
    SeatingPlan,
    Table,
)


def zero_pad_version(version: int) -> str:
    """Zero-pad version numbers so lexicographic DynamoDB sort order matches numeric order."""
    if version < 0:
        raise ValueError("Version must be non-negative")
    return f"{version:06d}"


def iso_ts(dt: datetime) -> str:
    return dt.isoformat()


def encode_cursor(last_evaluated_key: dict[str, Any] | None) -> str | None:
    if not last_evaluated_key:
        return None
    raw = json.dumps(last_evaluated_key, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def decode_cursor(cursor: str | None) -> dict[str, Any] | None:
    if not cursor:
        return None
    raw = base64.urlsafe_b64decode(cursor.encode("ascii"))
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Invalid pagination cursor")
    return data


# Exact types that never need conversion. Checked with ``type(x) in ...`` (not isinstance) so
# subclasses such as float/datetime/dict subclasses still take the original conversion path.
_PASSTHROUGH = frozenset({str, int, bool, type(None)})


def to_dynamodb_safe(obj: Any) -> Any:
    """Recursively convert floats to Decimal and datetimes to ISO strings for boto3 DynamoDB."""
    if type(obj) in _PASSTHROUGH:
        return obj
    if isinstance(obj, float):
        return Decimal(str(obj))
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, dict):
        return {
            k: (v if type(v) in _PASSTHROUGH else to_dynamodb_safe(v))
            for k, v in obj.items()
            if v is not None
        }
    if isinstance(obj, list):
        return [v if type(v) in _PASSTHROUGH else to_dynamodb_safe(v) for v in obj]
    return obj


def from_dynamodb_safe(obj: Any) -> Any:
    """Recursively convert Decimal back to int or float when deserializing DynamoDB items."""
    if type(obj) in _PASSTHROUGH:
        return obj
    if isinstance(obj, Decimal):
        return int(obj) if obj % 1 == 0 else float(obj)
    if isinstance(obj, dict):
        return {k: (v if type(v) in _PASSTHROUGH else from_dynamodb_safe(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [v if type(v) in _PASSTHROUGH else from_dynamodb_safe(v) for v in obj]
    return obj


# --- Key Builders ---

def organizer_key(organizer_id: str) -> dict[str, str]:
    return {"PK": f"ORG#{organizer_id}", "SK": "PROFILE"}


def event_key(event_id: str) -> dict[str, str]:
    return {"PK": f"EVENT#{event_id}", "SK": "META"}


def guest_key(event_id: str, guest_id: str) -> dict[str, str]:
    return {"PK": f"EVENT#{event_id}", "SK": f"GUEST#{guest_id}"}


def relationship_key(event_id: str, rel_id: str) -> dict[str, str]:
    return {"PK": f"EVENT#{event_id}", "SK": f"REL#{rel_id}"}


def table_key(event_id: str, table_id: str) -> dict[str, str]:
    return {"PK": f"EVENT#{event_id}", "SK": f"TABLE#{table_id}"}


def constraint_key(event_id: str, constraint_id: str) -> dict[str, str]:
    return {"PK": f"EVENT#{event_id}", "SK": f"CONSTRAINT#{constraint_id}"}


def plan_key(event_id: str, plan_version: int) -> dict[str, str]:
    return {"PK": f"EVENT#{event_id}", "SK": f"PLAN#{zero_pad_version(plan_version)}"}


def assignment_key(event_id: str, plan_version: int, guest_id: str) -> dict[str, str]:
    return {
        "PK": f"EVENT#{event_id}",
        "SK": f"ASSIGN#{zero_pad_version(plan_version)}#{guest_id}",
    }


def job_key(job_id: str) -> dict[str, str]:
    return {"PK": f"JOB#{job_id}", "SK": "META"}


def audit_key(event_id: str, timestamp: datetime, audit_id: str) -> dict[str, str]:
    return {"PK": f"EVENT#{event_id}", "SK": f"AUDIT#{iso_ts(timestamp)}#{audit_id}"}


def idempotency_key_pk(organizer_id: str, key: str) -> dict[str, str]:
    return {"PK": f"IDEMP#{organizer_id}#{key}", "SK": "META"}


def email_idempotency_key_pk(idempotency_key: str) -> dict[str, str]:
    return {"PK": f"EMAIL_IDEMP#{idempotency_key}", "SK": "META"}


def rate_limit_key_pk(scope: str, key: str, bucket: int) -> dict[str, str]:
    return {"PK": f"RATELIMIT#{scope}#{key}", "SK": f"BUCKET#{bucket}"}


def invitation_key(event_id: str, plan_version: int, target_key: str) -> dict[str, str]:
    return {
        "PK": f"EVENT#{event_id}",
        "SK": f"INVITE#{zero_pad_version(plan_version)}#{target_key}",
    }


# --- Item Serializers ---

def serialize_organizer(org: Organizer) -> dict[str, Any]:
    item = to_dynamodb_safe(org.model_dump(mode="json"))
    item.update(organizer_key(org.organizer_id))
    item["entity_type"] = "ORGANIZER"
    return item


def serialize_event(event: Event) -> dict[str, Any]:
    item = to_dynamodb_safe(event.model_dump(mode="json"))
    item.update(event_key(event.event_id))
    item["GSI1PK"] = f"ORG#{event.organizer_id}"
    item["GSI1SK"] = f"EVENT#{iso_ts(event.updated_at)}#{event.event_id}"
    item["entity_type"] = "EVENT"
    return item


def serialize_guest(event_id: str, guest: Guest) -> dict[str, Any]:
    item = to_dynamodb_safe(guest.model_dump(mode="json"))
    item.update(guest_key(event_id, guest.guest_id))
    item["event_id"] = event_id
    item["schema_version"] = SCHEMA_VERSION
    item["entity_type"] = "GUEST"
    return item


def serialize_relationship(event_id: str, rel: GuestRelationship) -> dict[str, Any]:
    item = to_dynamodb_safe(rel.model_dump(mode="json"))
    item.update(relationship_key(event_id, rel.rel_id))
    item["event_id"] = event_id
    item["schema_version"] = SCHEMA_VERSION
    item["entity_type"] = "RELATIONSHIP"
    return item


def serialize_table(event_id: str, table: Table) -> dict[str, Any]:
    item = to_dynamodb_safe(table.model_dump(mode="json"))
    item.update(table_key(event_id, table.table_id))
    item["event_id"] = event_id
    item["schema_version"] = SCHEMA_VERSION
    item["entity_type"] = "TABLE"
    return item


def serialize_constraint(event_id: str, constraint: SeatingConstraint) -> dict[str, Any]:
    item = to_dynamodb_safe(constraint.model_dump(mode="json"))
    item.update(constraint_key(event_id, constraint.constraint_id))
    item["event_id"] = event_id
    item["schema_version"] = SCHEMA_VERSION
    item["entity_type"] = "CONSTRAINT"
    return item


def serialize_plan(event_id: str, plan: SeatingPlan) -> dict[str, Any]:
    item = to_dynamodb_safe(plan.model_dump(mode="json"))
    item.update(plan_key(event_id, plan.plan_version))
    item["event_id"] = event_id
    item["schema_version"] = SCHEMA_VERSION
    item["entity_type"] = "PLAN"
    return item


def serialize_assignment(event_id: str, assignment: SeatingAssignment) -> dict[str, Any]:
    item = to_dynamodb_safe(assignment.model_dump(mode="json"))
    item.update(assignment_key(event_id, assignment.plan_version, assignment.guest_id))
    item["event_id"] = event_id
    item["GSI1PK"] = f"EVENT#{event_id}#PLAN#{zero_pad_version(assignment.plan_version)}"
    table_part = assignment.table_id or "UNASSIGNED"
    item["GSI1SK"] = f"TABLE#{table_part}#{assignment.guest_id}"
    item["schema_version"] = SCHEMA_VERSION
    item["entity_type"] = "ASSIGNMENT"
    return item


def serialize_job(job: OptimizationJob) -> dict[str, Any]:
    item = to_dynamodb_safe(job.model_dump(mode="json"))
    item.update(job_key(job.job_id))
    item["GSI1PK"] = f"JOB#{job.job_id}"
    item["GSI1SK"] = "META"
    item["entity_type"] = "JOB"
    return item


def serialize_audit(audit: AuditRecord) -> dict[str, Any]:
    item = to_dynamodb_safe(audit.model_dump(mode="json"))
    item.update(audit_key(audit.event_id, audit.timestamp, audit.audit_id))
    item["entity_type"] = "AUDIT"
    return item


def serialize_idempotency(record: IdempotencyRecord) -> dict[str, Any]:
    item = to_dynamodb_safe(record.model_dump(mode="json"))
    item.update(idempotency_key_pk(record.organizer_id, record.idempotency_key))
    item["entity_type"] = "IDEMPOTENCY"
    return item


def serialize_invitation(record: InvitationRecord) -> dict[str, Any]:
    item = to_dynamodb_safe(record.model_dump(mode="json"))
    item.update(invitation_key(record.event_id, record.plan_version, record.target_key))
    item["entity_type"] = "INVITATION"
    return item
