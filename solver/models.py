"""Pure domain models for seating optimization, constraints, and plans.

Strictly independent of AWS SDKs so the solver package can run and be tested locally.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
import re
from typing import Any

from pydantic import BaseModel, Field, model_validator

_GUEST_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class RsvpStatus(str, Enum):
    CONFIRMED = "CONFIRMED"
    PENDING = "PENDING"
    CANCELLED = "CANCELLED"


class AgeCategory(str, Enum):
    ELDER = "ELDER"
    ADULT = "ADULT"
    CHILD = "CHILD"


class DraughtExposure(str, Enum):
    LOW = "LOW"
    MODERATE = "MODERATE"
    HIGH = "HIGH"


class RelationType(str, Enum):
    MUST_SIT_TOGETHER = "MUST_SIT_TOGETHER"
    MUST_SEPARATE = "MUST_SEPARATE"
    PREFER_TOGETHER = "PREFER_TOGETHER"


class PlanMode(str, Enum):
    INITIAL = "INITIAL"
    INCREMENTAL = "INCREMENTAL"
    FULL = "FULL"
    PARTIAL = "PARTIAL"


class SolverStatus(str, Enum):
    OPTIMAL = "OPTIMAL"
    FEASIBLE = "FEASIBLE"
    INFEASIBLE = "INFEASIBLE"
    UNKNOWN = "UNKNOWN"
    MODEL_INVALID = "MODEL_INVALID"


class Guest(BaseModel):
    guest_id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=120)
    email: str | None = Field(default=None, max_length=254)
    family_id: str | None = Field(default=None, max_length=64)
    invite_individually: bool = False
    is_family_representative: bool = False
    rsvp_status: RsvpStatus = RsvpStatus.CONFIRMED
    age_category: AgeCategory = AgeCategory.ADULT
    is_elderly: bool = False
    requires_wheelchair: bool = False
    is_vip: bool = False
    mandatory_warmth: bool = False
    mandatory_group_id: str | None = Field(default=None, max_length=64)
    preferred_zone: str | None = Field(default=None, max_length=64)
    preferred_table_id: str | None = Field(default=None, max_length=64)
    prefer_with_guest_ids: list[str] = Field(default_factory=list)
    avoid_guest_ids: list[str] = Field(default_factory=list)
    dietary: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=300)
    assigned_table_id: str | None = Field(default=None, max_length=64)
    is_locked: bool = False

    @model_validator(mode="after")
    def _sync_elderly_and_normalize_fields(self) -> "Guest":
        if self.age_category == AgeCategory.ELDER:
            self.is_elderly = True
        if self.family_id is not None:
            fam = self.family_id.strip()
            self.family_id = fam or None
        if self.email is not None:
            clean_email = self.email.strip()
            if not clean_email:
                self.email = None
            else:
                if clean_email[0] in _FORMULA_PREFIXES or not _GUEST_EMAIL_RE.match(clean_email):
                    raise ValueError(f"Invalid email address '{clean_email}' for guest '{self.guest_id}'.")
                self.email = clean_email
        if self.invite_individually and self.is_family_representative:
            self.is_family_representative = False
        return self


class GuestRelationship(BaseModel):
    rel_id: str = Field(min_length=1, max_length=80)
    guest_a_id: str = Field(min_length=1, max_length=64)
    guest_b_id: str = Field(min_length=1, max_length=64)
    relation_type: RelationType
    is_mandatory: bool = False
    weight: int = Field(default=50, ge=0, le=100)

    @model_validator(mode="after")
    def _reject_self_loop_and_normalize_mandatory(self) -> "GuestRelationship":
        if self.guest_a_id == self.guest_b_id:
            raise ValueError(f"Self-referencing relationship is not allowed for guest '{self.guest_a_id}'.")
        if self.relation_type in (RelationType.MUST_SIT_TOGETHER, RelationType.MUST_SEPARATE):
            self.is_mandatory = True
        return self


class Table(BaseModel):
    table_id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=100)
    capacity: int = Field(ge=1, le=50)
    wheelchair_capacity: int = Field(default=0, ge=0, le=50)
    zone: str = Field(min_length=1, max_length=64)
    warmth_rating: int = Field(default=3, ge=1, le=5)
    draught_exposure: DraughtExposure = DraughtExposure.LOW
    near_entrance: bool = False
    near_stage: bool = False
    is_accessible: bool = False
    is_vip_only: bool = False
    allowed_group_ids: list[str] = Field(default_factory=list)
    creation_order: int | None = None
    grid_order: int | None = None
    x: float = 0.0
    y: float = 0.0
    is_available: bool = True

    @model_validator(mode="after")
    def _validate_wheelchair_capacity(self) -> "Table":
        if self.wheelchair_capacity > self.capacity:
            raise ValueError(
                f"Table '{self.table_id}' wheelchair_capacity ({self.wheelchair_capacity}) "
                f"cannot exceed capacity ({self.capacity})."
            )
        if self.wheelchair_capacity > 0:
            self.is_accessible = True
        return self


class ConstraintRuleType(str, Enum):
    MANDATORY_WARMTH_MIN = "MANDATORY_WARMTH_MIN"
    MANDATORY_GROUP_TOGETHER = "MANDATORY_GROUP_TOGETHER"
    RESERVED_TABLE_ELIGIBILITY = "RESERVED_TABLE_ELIGIBILITY"
    FAMILY_COHESION = "FAMILY_COHESION"
    ELDER_WARMTH = "ELDER_WARMTH"
    VIP_STAGE_PROXIMITY = "VIP_STAGE_PROXIMITY"
    PREFERRED_ZONE = "PREFERRED_ZONE"
    PREFERRED_TABLE = "PREFERRED_TABLE"
    BALANCED_OCCUPANCY = "BALANCED_OCCUPANCY"
    STABILITY_PRESERVATION = "STABILITY_PRESERVATION"


class SeatingConstraint(BaseModel):
    constraint_id: str = Field(min_length=1, max_length=64)
    scope: str = Field(default="EVENT", max_length=64)
    rule_type: ConstraintRuleType
    is_mandatory: bool = False
    weight: int = Field(default=50, ge=0, le=100)
    params: dict[str, Any] = Field(default_factory=dict)


class SolverWeights(BaseModel):
    """Configurable integer weights (0-100) for soft optimization objectives."""

    family_cohesion: int = Field(default=85, ge=0, le=100)
    friend_together: int = Field(default=60, ge=0, le=100)
    elder_warmth: int = Field(default=90, ge=0, le=100)
    vip_preference: int = Field(default=70, ge=0, le=100)
    preferred_zone: int = Field(default=55, ge=0, le=100)
    preferred_table: int = Field(default=65, ge=0, le=100)
    balanced_occupancy: int = Field(default=25, ge=0, le=100)
    disruption_minimization: int = Field(default=95, ge=0, le=100)


class SeatingAssignment(BaseModel):
    plan_version: int = Field(ge=1)
    guest_id: str = Field(min_length=1, max_length=64)
    table_id: str | None = Field(default=None, max_length=64)
    is_locked: bool = False
    unassigned_reason: str | None = None


class DisruptionMetrics(BaseModel):
    newly_assigned: int = 0
    removed_guests: int = 0
    moved_guests: int = 0
    preserved_guests: int = 0
    preserved_pct: float = 100.0
    affected_table_ids: list[str] = Field(default_factory=list)


class SeatingPlan(BaseModel):
    plan_version: int = Field(ge=1)
    base_event_version: int = Field(ge=1)
    mode: PlanMode = PlanMode.INITIAL
    status: str = "CANDIDATE"
    solver_status: SolverStatus
    satisfaction_score: float = Field(default=0.0, ge=0.0, le=100.0)
    satisfaction_before: float | None = Field(default=None, ge=0.0, le=100.0)
    reoptimization_tier: str | None = None
    change_summary: str | None = None
    mandatory_violations: int = Field(default=0, ge=0)
    objective_value: float | None = None
    objective_bound: float | None = None
    execution_ms: int = Field(default=0, ge=0)
    seating_fingerprint: str | None = None
    is_deleted: bool = False
    deleted_at: datetime | None = None
    deleted_by: str | None = None
    invitations_sent_count: int = Field(default=0, ge=0)
    assignments: dict[str, str] = Field(default_factory=dict)
    unassigned_guests: dict[str, str] = Field(default_factory=dict)
    disruption_metrics: DisruptionMetrics = Field(default_factory=DisruptionMetrics)
    diagnostics: list[str] = Field(default_factory=list)
    suggested_resolutions: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)


class SolverProblem(BaseModel):
    """Complete self-contained snapshot consumed by the pure Python solver."""

    event_id: str = Field(min_length=1, max_length=64)
    event_version: int = Field(default=1, ge=1)
    guests: list[Guest]
    tables: list[Table]
    relationships: list[GuestRelationship] = Field(default_factory=list)
    constraints: list[SeatingConstraint] = Field(default_factory=list)
    weights: SolverWeights = Field(default_factory=SolverWeights)
    previous_assignments: dict[str, str] = Field(default_factory=dict)
    allow_partial: bool = False
    min_mandatory_warmth: int = Field(default=4, ge=1, le=5)
    time_limit_seconds: float = Field(default=15.0, gt=0.0, le=120.0)
