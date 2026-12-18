"""Server-side validation and formula-safe CSV import/export utilities."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any

from solver.models import (
    AgeCategory,
    Guest,
    GuestRelationship,
    RelationType,
    RsvpStatus,
    SeatingConstraint,
    SolverProblem,
    SolverWeights,
    Table,
)

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_cell(value: str | None) -> str:
    """Neutralize spreadsheet formula injection by prefixing risky leading characters."""
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in FORMULA_PREFIXES:
        return f"'{text}"
    return text


def _parse_bool(raw: str | None) -> bool:
    if not raw:
        return False
    return raw.strip().lower() in {"1", "true", "yes", "y"}


def parse_guests_csv(csv_text: str, max_rows: int = 2000) -> tuple[list[Guest], list[str]]:
    """Parse and validate a guest CSV payload, returning (guests, row_errors)."""
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    if not reader.fieldnames:
        return [], ["CSV header row is missing."]

    required = {"guest_id", "name"}
    headers = {h.strip().lower() for h in reader.fieldnames if h}
    missing = required - headers
    if missing:
        return [], [f"Missing required CSV columns: {', '.join(sorted(missing))}."]

    guests: list[Guest] = []
    errors: list[str] = []
    seen_ids: set[str] = set()

    for row_idx, raw_row in enumerate(reader, start=2):
        if len(guests) >= max_rows:
            errors.append(f"Row {row_idx}: exceeded maximum import limit of {max_rows} guests.")
            break
        row = {k.strip().lower(): (v or "").strip() for k, v in raw_row.items() if k}
        gid = row.get("guest_id", "")
        if not gid:
            errors.append(f"Row {row_idx}: guest_id cannot be empty.")
            continue
        if gid in seen_ids:
            errors.append(f"Row {row_idx}: duplicate guest_id '{gid}' in CSV.")
            continue
        seen_ids.add(gid)

        name = row.get("name", "")
        if name and name[0] in FORMULA_PREFIXES:
            errors.append(f"Row {row_idx}: guest name starts with disallowed formula character '{name[0]}'.")
            continue

        try:
            rsvp = RsvpStatus(row.get("rsvp_status", "CONFIRMED").upper() or "CONFIRMED")
            age = AgeCategory(row.get("age_category", "ADULT").upper() or "ADULT")
            guest = Guest(
                guest_id=gid,
                name=name,
                email=row.get("email") or None,
                family_id=row.get("family_id") or None,
                invite_individually=_parse_bool(row.get("invite_individually")),
                is_family_representative=_parse_bool(row.get("is_family_representative")),
                rsvp_status=rsvp,
                age_category=age,
                is_elderly=_parse_bool(row.get("is_elderly")),
                requires_wheelchair=_parse_bool(row.get("requires_wheelchair")),
                is_vip=_parse_bool(row.get("is_vip")),
                mandatory_warmth=_parse_bool(row.get("mandatory_warmth")),
                preferred_zone=row.get("preferred_zone") or None,
                preferred_table_id=row.get("preferred_table_id") or None,
                dietary=row.get("dietary") or None,
                notes=row.get("notes") or None,
            )
            guests.append(guest)
        except Exception as exc:
            errors.append(f"Row {row_idx} ('{gid}'): {exc}")

    return guests, errors


def export_guests_csv(guests: list[Guest]) -> str:
    """Serialize guests to CSV with spreadsheet formula-injection protection."""
    buf = io.StringIO()
    fieldnames = [
        "guest_id",
        "name",
        "email",
        "family_id",
        "invite_individually",
        "is_family_representative",
        "rsvp_status",
        "age_category",
        "is_elderly",
        "requires_wheelchair",
        "is_vip",
        "mandatory_warmth",
        "preferred_zone",
        "preferred_table_id",
        "assigned_table_id",
        "is_locked",
        "dietary",
        "notes",
    ]
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    for g in guests:
        writer.writerow(
            {
                "guest_id": sanitize_csv_cell(g.guest_id),
                "name": sanitize_csv_cell(g.name),
                "email": sanitize_csv_cell(g.email),
                "family_id": sanitize_csv_cell(g.family_id),
                "invite_individually": str(g.invite_individually).lower(),
                "is_family_representative": str(g.is_family_representative).lower(),
                "rsvp_status": g.rsvp_status.value,
                "age_category": g.age_category.value,
                "is_elderly": str(g.is_elderly).lower(),
                "requires_wheelchair": str(g.requires_wheelchair).lower(),
                "is_vip": str(g.is_vip).lower(),
                "mandatory_warmth": str(g.mandatory_warmth).lower(),
                "preferred_zone": sanitize_csv_cell(g.preferred_zone),
                "preferred_table_id": sanitize_csv_cell(g.preferred_table_id),
                "assigned_table_id": sanitize_csv_cell(g.assigned_table_id),
                "is_locked": str(g.is_locked).lower(),
                "dietary": sanitize_csv_cell(g.dietary),
                "notes": sanitize_csv_cell(g.notes),
            }
        )
    return buf.getvalue()


@dataclass
class ValidationReport:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        return len(self.errors) == 0


def validate_problem_input(problem: SolverProblem) -> ValidationReport:
    """Validate structural integrity of guests, tables, relationships, and locks."""
    report = ValidationReport()

    guest_ids = [g.guest_id for g in problem.guests]
    dup_guests = [gid for gid, count in Counter(guest_ids).items() if count > 1]
    if dup_guests:
        report.errors.append(f"Duplicate guest IDs found: {', '.join(sorted(dup_guests))}.")

    table_ids = [t.table_id for t in problem.tables]
    dup_tables = [tid for tid, count in Counter(table_ids).items() if count > 1]
    if dup_tables:
        report.errors.append(f"Duplicate table IDs found: {', '.join(sorted(dup_tables))}.")

    # Duplicate display name warning (valid for two people to share a name, but warn organizer)
    name_counts = Counter(g.name.strip().lower() for g in problem.guests)
    dup_names = [name for name, count in name_counts.items() if count > 1]
    if dup_names:
        report.warnings.append(
            f"Duplicate guest display names detected ({len(dup_names)} repeated name(s)); "
            "unique guest_id keeps records distinct."
        )

    guest_map: dict[str, Guest] = {g.guest_id: g for g in problem.guests}
    table_map: dict[str, Table] = {t.table_id: t for t in problem.tables}

    for rel in problem.relationships:
        if rel.guest_a_id not in guest_map:
            report.errors.append(
                f"Relationship '{rel.rel_id}' references unknown guest_a_id '{rel.guest_a_id}'."
            )
        if rel.guest_b_id not in guest_map:
            report.errors.append(
                f"Relationship '{rel.rel_id}' references unknown guest_b_id '{rel.guest_b_id}'."
            )

    for g in problem.guests:
        for ref_id in g.prefer_with_guest_ids + g.avoid_guest_ids:
            if ref_id == g.guest_id:
                report.errors.append(f"Guest '{g.guest_id}' cannot reference themselves in preferences/avoids.")
            elif ref_id not in guest_map:
                report.errors.append(f"Guest '{g.guest_id}' references unknown guest '{ref_id}'.")

        if g.is_locked:
            if not g.assigned_table_id:
                report.errors.append(f"Guest '{g.guest_id}' is locked but has no assigned_table_id.")
            elif g.assigned_table_id not in table_map:
                report.errors.append(
                    f"Locked guest '{g.guest_id}' references unknown table '{g.assigned_table_id}'."
                )
            elif not table_map[g.assigned_table_id].is_available:
                report.errors.append(
                    f"Locked guest '{g.guest_id}' is pinned to unavailable table '{g.assigned_table_id}'."
                )

    return report


_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def is_valid_email(email: str | None) -> bool:
    if not email:
        return False
    clean = email.strip()
    if not clean or clean[0] in FORMULA_PREFIXES:
        return False
    return bool(_EMAIL_PATTERN.match(clean))


def _pick_family_representative(combined_members: list[Guest]) -> Guest | None:
    """Choose designated valid representative, else first combined member with valid email."""
    explicit = [m for m in combined_members if m.is_family_representative and is_valid_email(m.email)]
    if explicit:
        return explicit[0]
    with_email = [m for m in combined_members if is_valid_email(m.email)]
    return with_email[0] if with_email else None


def evaluate_guest_email_requirement(candidate: Guest, all_guests: list[Guest]) -> tuple[bool, str]:
    """Return (email_required, human_readable_reason) for a guest in context of all_guests."""
    if candidate.rsvp_status == RsvpStatus.CANCELLED:
        return False, "Cancelled guests do not require an invitation email."

    fam = (candidate.family_id or "").strip()
    merged = [g for g in all_guests if g.guest_id != candidate.guest_id]
    active_family = [
        g for g in merged if g.rsvp_status != RsvpStatus.CANCELLED and (g.family_id or "").strip() == fam
    ] if fam else []

    if candidate.invite_individually:
        return True, "Invite Individually is checked, so this guest requires their own email address."

    if not fam:
        return True, "Guest is not in a family or group, so an email address is required."

    total_in_family = len(active_family) + 1
    if total_in_family == 1:
        return True, f"Guest is the only active member of family '{fam}', so an email address is required."

    eligible_other_reps = [
        m for m in active_family if not m.invite_individually and is_valid_email(m.email)
    ]
    explicit_other = next((m for m in eligible_other_reps if m.is_family_representative), None)
    fallback_other = explicit_other or (eligible_other_reps[0] if eligible_other_reps else None)

    if candidate.is_family_representative:
        return True, f"Selected as the family representative for '{fam}', so a valid email address is required."

    if fallback_other is not None:
        return (
            False,
            f"Optional — covered by combined family invitation via representative {fallback_other.name} ({fallback_other.email}).",
        )

    return (
        True,
        f"Family '{fam}' has no eligible representative with a valid email yet.",
    )


def evaluate_event_invitation_readiness(guests: list[Guest]) -> dict[str, Any]:
    """Evaluate email requirements, family representatives, draft status, and duplicate email warnings."""
    active_guests = [g for g in guests if g.rsvp_status != RsvpStatus.CANCELLED]
    by_family: dict[str, list[Guest]] = defaultdict(list)
    email_owners: dict[str, list[Guest]] = defaultdict(list)

    for g in active_guests:
        if g.family_id:
            by_family[g.family_id].append(g)
        if is_valid_email(g.email):
            email_owners[g.email.strip().lower()].append(g)  # type: ignore[union-attr]

    blocking_guests: list[dict[str, Any]] = []
    blocking_guest_ids: set[str] = set()

    # Check independent guests, single-member families, and invite_individually members
    for g in active_guests:
        fam_size = len(by_family.get(g.family_id, [])) if g.family_id else 0
        must_have_own = (not g.family_id) or (fam_size == 1) or g.invite_individually
        if must_have_own and not is_valid_email(g.email):
            if g.invite_individually:
                reason = "Invite Individually is enabled, so this guest requires their own valid email address."
            elif not g.family_id:
                reason = "Independent guest (no family/group) requires a valid email address."
            else:
                reason = f"Single-member family '{g.family_id}' requires a valid email address."
            blocking_guests.append(
                {
                    "guest_id": g.guest_id,
                    "name": g.name,
                    "family_id": g.family_id,
                    "reason": reason,
                }
            )
            blocking_guest_ids.add(g.guest_id)

    families_summary: list[dict[str, Any]] = []
    family_issues: list[dict[str, Any]] = []

    for fam_id in sorted(by_family.keys()):
        members = by_family[fam_id]
        individual_members = [m for m in members if m.invite_individually]
        combined_members = [m for m in members if not m.invite_individually]

        rep = _pick_family_representative(combined_members)
        explicit_designated = next((m for m in members if m.is_family_representative), None)

        if len(combined_members) == 0:
            mode = "ALL_INDIVIDUAL"
            valid = all(m.guest_id not in blocking_guest_ids for m in members)
            status_reason = (
                "All family members are invited individually; no combined representative needed."
                if valid
                else "One or more individually invited members are missing a valid email address."
            )
        elif len(members) == 1:
            mode = "SINGLE_MEMBER"
            valid = members[0].guest_id not in blocking_guest_ids
            status_reason = (
                f"Single-member family covered by {members[0].name}."
                if valid
                else f"Single-member family '{fam_id}' requires a valid email address."
            )
        else:
            mode = "MIXED" if individual_members else "COMBINED_ONLY"
            explicit_invalid = (
                explicit_designated is not None
                and (explicit_designated.invite_individually or not is_valid_email(explicit_designated.email))
            )
            if rep is None:
                valid = False
                status_reason = (
                    f"Family '{fam_id}' has {len(combined_members)} member(s) needing a combined invitation, "
                    "but no eligible combined member has a valid email address."
                )
            elif explicit_invalid and rep is not None:
                valid = True
                status_reason = (
                    f"Combined members covered by {rep.name} ({rep.email}). "
                    f"Note: previously marked representative {explicit_designated.name} is ineligible."
                )
            else:
                valid = True
                status_reason = f"Family representative: {rep.name} ({rep.email})."

            if not valid:
                family_issues.append(
                    {
                        "family_id": fam_id,
                        "reason": status_reason,
                        "member_ids": [m.guest_id for m in combined_members],
                    }
                )

        families_summary.append(
            {
                "family_id": fam_id,
                "total_active": len(members),
                "individual_count": len(individual_members),
                "combined_count": len(combined_members),
                "representative_guest_id": rep.guest_id if rep else None,
                "representative_name": rep.name if rep else None,
                "representative_email": rep.email if rep else None,
                "mode": mode,
                "valid": valid,
                "status_reason": status_reason,
                "member_ids": [m.guest_id for m in members],
            }
        )

    duplicate_email_warnings: list[dict[str, Any]] = []
    for email_lower, owners in sorted(email_owners.items()):
        if len(owners) > 1:
            duplicate_email_warnings.append(
                {
                    "email": email_lower,
                    "guest_ids": [o.guest_id for o in owners],
                    "guest_names": [o.name for o in owners],
                    "message": (
                        f"Shared email '{email_lower}' is assigned to {len(owners)} active guests "
                        f"({', '.join(o.name for o in owners)}). Verify whether they should receive separate or combined invitations."
                    ),
                }
            )

    ready = len(blocking_guests) == 0 and len(family_issues) == 0
    return {
        "ready": ready,
        "draft_count": len(blocking_guests) + len(family_issues),
        "blocking_guest_ids": sorted(blocking_guest_ids),
        "blocking_guests": blocking_guests,
        "family_issues": family_issues,
        "families": families_summary,
        "duplicate_email_warnings": duplicate_email_warnings,
    }


def compute_seating_input_fingerprint(
    guests: list[Guest],
    tables: list[Table],
    relationships: list[GuestRelationship],
    constraints: list[SeatingConstraint],
    weights: SolverWeights | None = None,
) -> str:
    """Compute a deterministic hash strictly over seating-relevant attributes.

    Excludes non-seating metadata (emails, invitation flags, dietary notes, event name/venue)
    so updating emails or templates does not invalidate a finalized seating plan.
    """
    payload = {
        "guests": [
            {
                "guest_id": g.guest_id,
                "family_id": g.family_id,
                "rsvp_status": g.rsvp_status.value,
                "age_category": g.age_category.value,
                "is_elderly": g.is_elderly,
                "requires_wheelchair": g.requires_wheelchair,
                "is_vip": g.is_vip,
                "mandatory_warmth": g.mandatory_warmth,
                "mandatory_group_id": g.mandatory_group_id,
                "preferred_zone": g.preferred_zone,
                "preferred_table_id": g.preferred_table_id,
                "prefer_with_guest_ids": sorted(g.prefer_with_guest_ids),
                "avoid_guest_ids": sorted(g.avoid_guest_ids),
                "assigned_table_id": g.assigned_table_id,
                "is_locked": g.is_locked,
            }
            for g in sorted(guests, key=lambda x: x.guest_id)
        ],
        "tables": [
            {
                "table_id": t.table_id,
                "capacity": t.capacity,
                "wheelchair_capacity": t.wheelchair_capacity,
                "zone": t.zone,
                "warmth_rating": t.warmth_rating,
                "draught_exposure": t.draught_exposure.value,
                "near_entrance": t.near_entrance,
                "near_stage": t.near_stage,
                "is_accessible": t.is_accessible,
                "is_vip_only": t.is_vip_only,
                "allowed_group_ids": sorted(t.allowed_group_ids),
                "is_available": t.is_available,
            }
            for t in sorted(tables, key=lambda x: x.table_id)
        ],
        "relationships": [
            {
                "rel_id": r.rel_id,
                "guest_a_id": r.guest_a_id,
                "guest_b_id": r.guest_b_id,
                "relation_type": r.relation_type.value,
                "is_mandatory": r.is_mandatory,
                "weight": r.weight,
            }
            for r in sorted(relationships, key=lambda x: x.rel_id)
        ],
        "constraints": [
            {
                "constraint_id": c.constraint_id,
                "scope": c.scope,
                "rule_type": c.rule_type.value,
                "is_mandatory": c.is_mandatory,
                "weight": c.weight,
                "params": c.params,
            }
            for c in sorted(constraints, key=lambda x: x.constraint_id)
        ],
        "weights": weights.model_dump(mode="json") if weights else SolverWeights().model_dump(mode="json"),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
