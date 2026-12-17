"""Hard constraint definitions and guest-to-table compatibility checks."""

from __future__ import annotations

from dataclasses import dataclass

from solver.models import ConstraintRuleType, Guest, RsvpStatus, SeatingConstraint, Table


@dataclass(frozen=True)
class HardConstraintRule:
    code: str
    title: str
    description: str


HARD_CONSTRAINTS: tuple[HardConstraintRule, ...] = (
    HardConstraintRule("H1", "Confirmed Guest Assignment", "Every confirmed guest is assigned to exactly one table in complete-plan mode."),
    HardConstraintRule("H2", "Table Capacity", "Assigned guests per table never exceed table capacity."),
    HardConstraintRule("H3", "Wheelchair Capacity", "Assigned wheelchair users per table never exceed wheelchair_capacity."),
    HardConstraintRule("H4", "Accessible Table Compatibility", "Wheelchair users only sit at accessible tables (wheelchair_capacity > 0)."),
    HardConstraintRule("H5", "Guest Separation", "Pairs with MUST_SEPARATE or avoid constraints never share a table."),
    HardConstraintRule("H6", "Locked Assignments", "Guests with is_locked=True remain pinned to their assigned_table_id."),
    HardConstraintRule("H7", "Table Availability", "Unavailable tables (is_available=False) receive zero guests."),
    HardConstraintRule("H8", "Cancelled Guest Exclusion", "Cancelled and pending guests are excluded from active seating."),
    HardConstraintRule("H9", "Mandatory Seating Groups", "Guests in the same MUST_SIT_TOGETHER component sit at the same table."),
    HardConstraintRule("H10", "Mandatory Warmth / Safety", "Guests with mandatory_warmth=True sit at tables meeting min_mandatory_warmth."),
    HardConstraintRule("H11", "Reserved Table Eligibility", "VIP-only or group-restricted tables accept only eligible guests."),
)


def extract_mandatory_warmth_threshold(
    constraints: list[SeatingConstraint],
    default_min_warmth: int = 4,
) -> int:
    """Resolve explicit mandatory minimum warmth rating from event constraints."""
    threshold = default_min_warmth
    for c in constraints:
        if c.is_mandatory and c.rule_type == ConstraintRuleType.MANDATORY_WARMTH_MIN:
            val = c.params.get("min_warmth")
            if isinstance(val, int) and 1 <= val <= 5:
                threshold = max(threshold, val)
    return threshold


def compatibility_rejection_reason(
    guest: Guest,
    table: Table,
    min_mandatory_warmth: int = 4,
) -> str | None:
    """Return a human-readable incompatibility reason, or None if guest may sit at table."""
    if guest.rsvp_status != RsvpStatus.CONFIRMED:
        return f"Guest '{guest.guest_id}' has RSVP status '{guest.rsvp_status.value}'."
    if not table.is_available:
        return f"Table '{table.name}' is marked unavailable."
    if guest.requires_wheelchair and (not table.is_accessible or table.wheelchair_capacity <= 0):
        return f"Guest '{guest.name}' requires wheelchair seating, but '{table.name}' has 0 wheelchair slots."
    if guest.mandatory_warmth and table.warmth_rating < min_mandatory_warmth:
        return (
            f"Guest '{guest.name}' has mandatory warmth (>={min_mandatory_warmth}), "
            f"but '{table.name}' has warmth {table.warmth_rating}."
        )
    if table.is_vip_only and not guest.is_vip:
        return f"Table '{table.name}' is reserved for VIP guests only."
    if table.allowed_group_ids:
        eligible = (
            (guest.family_id and guest.family_id in table.allowed_group_ids)
            or (guest.mandatory_group_id and guest.mandatory_group_id in table.allowed_group_ids)
        )
        if not eligible:
            return f"Table '{table.name}' is restricted to specific groups ({', '.join(table.allowed_group_ids)})."
    if guest.is_locked and guest.assigned_table_id and guest.assigned_table_id != table.table_id:
        return f"Guest '{guest.name}' is locked to table '{guest.assigned_table_id}'."
    return None


def is_guest_compatible_with_table(
    guest: Guest,
    table: Table,
    min_mandatory_warmth: int = 4,
) -> bool:
    """Return True iff placing guest at table violates no unary hard constraint."""
    return compatibility_rejection_reason(guest, table, min_mandatory_warmth) is None
