"""Backend domain models extending pure solver models with AWS/event entities."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field

from solver.models import (
    Guest,
    GuestRelationship,
    PlanMode,
    SeatingAssignment,
    SeatingConstraint,
    SeatingPlan,
    SolverStatus,
    SolverWeights,
    Table,
    utc_now,
)

SCHEMA_VERSION = 1

DEFAULT_VENUE_ZONES = [
    "Warm Indoor Pavilion",
    "Stage / VIP Front",
    "Accessible Heated Bay",
    "General Indoor Hall",
    "Courtyard Heater Perimeter",
    "Entrance Draft Zone",
]


class JobStatus(str, Enum):
    QUEUED = "QUEUED"
    VALIDATING = "VALIDATING"
    PRECHECK = "PRECHECK"
    SOLVING = "SOLVING"
    VERIFYING = "VERIFYING"
    SUCCEEDED = "SUCCEEDED"
    INFEASIBLE = "INFEASIBLE"
    STALE = "STALE"
    FAILED = "FAILED"


class Organizer(BaseModel):
    organizer_id: str = Field(min_length=1, max_length=128)
    email: str = Field(min_length=3, max_length=254)
    display_name: str = Field(min_length=1, max_length=120)
    photo_url: str | None = Field(default=None, max_length=512)
    auth_providers: list[str] = Field(default_factory=list)
    onboarding_completed: bool = False
    password_configured_at: datetime | None = None
    welcome_email_sent_at: datetime | None = None
    schema_version: int = SCHEMA_VERSION
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class InvitationTemplateConfig(BaseModel):
    mode: Literal["DEFAULT", "CUSTOM"] = "DEFAULT"
    event_time: str = Field(default="6:30 PM IST", max_length=80)
    venue_address: str = Field(default="", max_length=300)
    custom_message: str = Field(
        default="With warm blessings, we look forward to celebrating this winter evening with you and your family.",
        max_length=600,
    )
    arrival_instructions: str = Field(
        default="Doors open 30 minutes prior to the ceremony. Heated seating and step-free access are coordinated at the welcome desk.",
        max_length=500,
    )
    rsvp_instructions: str = Field(
        default="Please reach out to the organizer if your attendance or seating needs change.",
        max_length=300,
    )
    custom_template_key: str | None = Field(default=None, max_length=300)
    custom_template_filename: str | None = Field(default=None, max_length=160)
    custom_template_content_type: str | None = Field(default=None, max_length=80)
    custom_template_size_bytes: int | None = Field(default=None, ge=0)
    updated_at: datetime | None = None


class Event(BaseModel):
    event_id: str = Field(min_length=1, max_length=64)
    organizer_id: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=160)
    event_date: str = Field(min_length=4, max_length=32)
    venue: str = Field(default="Main Venue", max_length=200)
    target_capacity: int = Field(default=420, ge=1, le=5000)
    event_version: int = Field(default=1, ge=1)
    accepted_plan_version: int | None = Field(default=None, ge=1)
    finalized_seating_fingerprint: str | None = None
    invitations_sent_count: int = Field(default=0, ge=0)
    is_demo: bool = False
    invitation_config: InvitationTemplateConfig = Field(default_factory=InvitationTemplateConfig)
    zones: list[str] = Field(default_factory=lambda: list(DEFAULT_VENUE_ZONES))
    weights: SolverWeights = Field(default_factory=SolverWeights)
    schema_version: int = SCHEMA_VERSION
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class OptimizationJob(BaseModel):
    job_id: str = Field(min_length=1, max_length=64)
    event_id: str = Field(min_length=1, max_length=64)
    organizer_id: str = Field(min_length=1, max_length=128)
    snapshot_event_version: int = Field(ge=1)
    mode: PlanMode = PlanMode.INITIAL
    status: JobStatus = JobStatus.QUEUED
    stage_message: str = "Queued optimization snapshot"
    execution_arn: str | None = None
    input_snapshot_ref: str | None = None
    resulting_plan_version: int | None = Field(default=None, ge=1)
    error_message: str | None = None
    diagnostics: list[str] = Field(default_factory=list)
    schema_version: int = SCHEMA_VERSION
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class AuditRecord(BaseModel):
    audit_id: str = Field(min_length=1, max_length=64)
    event_id: str = Field(min_length=1, max_length=64)
    actor_id: str = Field(min_length=1, max_length=128)
    action: str = Field(min_length=1, max_length=80)
    summary: str = Field(min_length=1, max_length=400)
    event_version_before: int = Field(ge=1)
    event_version_after: int = Field(ge=1)
    metadata: dict[str, Any] = Field(default_factory=dict)
    schema_version: int = SCHEMA_VERSION
    timestamp: datetime = Field(default_factory=utc_now)


class InvitationRecord(BaseModel):
    event_id: str = Field(min_length=1, max_length=64)
    plan_version: int = Field(ge=1)
    target_key: str = Field(min_length=1, max_length=120)
    kind: Literal["INDIVIDUAL", "FAMILY"]
    recipient_label: str = Field(min_length=1, max_length=160)
    recipient_email: str = Field(min_length=3, max_length=254)
    representative_guest_id: str | None = Field(default=None, max_length=64)
    family_id: str | None = Field(default=None, max_length=64)
    covered_guest_ids: list[str] = Field(default_factory=list)
    seating_rows: list[dict[str, Any]] = Field(default_factory=list)
    seating_hash: str = Field(min_length=1, max_length=128)
    template_mode: Literal["DEFAULT", "CUSTOM"] = "DEFAULT"
    status: str = Field(min_length=1, max_length=40)
    ses_message_id: str | None = Field(default=None, max_length=200)
    status_note: str = Field(default="", max_length=400)
    send_attempts: int = Field(default=1, ge=1)
    is_seating_update: bool = False
    schema_version: int = SCHEMA_VERSION
    sent_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class IdempotencyRecord(BaseModel):
    organizer_id: str = Field(min_length=1, max_length=128)
    idempotency_key: str = Field(min_length=1, max_length=128)
    job_id: str = Field(min_length=1, max_length=64)
    expires_at: int = Field(ge=1)


__all__ = [
    "AuditRecord",
    "DEFAULT_VENUE_ZONES",
    "Event",
    "Guest",
    "GuestRelationship",
    "IdempotencyRecord",
    "InvitationRecord",
    "InvitationTemplateConfig",
    "JobStatus",
    "OptimizationJob",
    "Organizer",
    "PlanMode",
    "SCHEMA_VERSION",
    "SeatingAssignment",
    "SeatingConstraint",
    "SeatingPlan",
    "SolverStatus",
    "Table",
]
