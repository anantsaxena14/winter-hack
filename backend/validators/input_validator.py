"""Server-side validation and formula-safe CSV import/export utilities."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from operator import attrgetter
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

    # Normalise header names once. dict.fromkeys keeps first-seen order and drops repeats, which
    # matches the key order of each DictReader row dict (extra "restkey" cells are ignored).
    header_map = [(k, k.strip().lower()) for k in dict.fromkeys(f for f in reader.fieldnames if f)]

    for row_idx, raw_row in enumerate(reader, start=2):
        if len(guests) >= max_rows:
            errors.append(f"Row {row_idx}: exceeded maximum import limit of {max_rows} guests.")
            break
        row = {nk: (raw_row[k] or "").strip() for k, nk in header_map}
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
    writer = csv.writer(buf)
    writer.writerow(fieldnames)
    san = sanitize_csv_cell
    writer.writerows(
        (
            san(g.guest_id),
            san(g.name),
            san(g.email),
            san(g.family_id),
            "true" if g.invite_individually else "false",
            "true" if g.is_family_representative else "false",
            g.rsvp_status.value,
            g.age_category.value,
            "true" if g.is_elderly else "false",
            "true" if g.requires_wheelchair else "false",
            "true" if g.is_vip else "false",
            "true" if g.mandatory_warmth else "false",
            san(g.preferred_zone),
            san(g.preferred_table_id),
            san(g.assigned_table_id),
            "true" if g.is_locked else "false",
            san(g.dietary),
            san(g.notes),
        )
        for g in guests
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


def evaluate_guest_email_requirement(candidate: Guest, all_guests: list[Guest]) -> tuple[bool, str]:
    """Return (email_required, human_readable_reason) for a guest in context of all_guests."""
    if candidate.rsvp_status == RsvpStatus.CANCELLED:
        return False, "Cancelled guests do not require an invitation email."

    fam = (candidate.family_id or "").strip()

    if candidate.invite_individually:
        return True, "Invite Individually is checked, so this guest requires their own email address."

    if not fam:
        return True, "Guest is not in a family or group, so an email address is required."

    # One pass over all guests: count active relatives and find the preferred eligible representative.
    cand_id = candidate.guest_id
    others_in_family = 0
    explicit_other: Guest | None = None
    first_eligible: Guest | None = None
    for g in all_guests:
        if g.guest_id == cand_id or g.rsvp_status == RsvpStatus.CANCELLED:
            continue
        if (g.family_id or "").strip() != fam:
            continue
        others_in_family += 1
        if explicit_other is None and not g.invite_individually and is_valid_email(g.email):
            if g.is_family_representative:
                explicit_other = g
            elif first_eligible is None:
                first_eligible = g

    if not others_in_family:
        return True, f"Guest is the only active member of family '{fam}', so an email address is required."

    fallback_other = explicit_other or first_eligible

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
    missing_email: list[Guest] = []
    representatives: dict[str, Guest] = {}
    designated: dict[str, Guest] = {}

    for g in active_guests:
        fam = g.family_id
        if fam:
            by_family[fam].append(g)
            if g.is_family_representative:
                designated.setdefault(fam, g)
        if not g.email or not is_valid_email(g.email):
            missing_email.append(g)
            continue
        email_owners[g.email.strip().lower()].append(g)
        if fam and not g.invite_individually:
            # Keep the first eligible guest unless a designated representative supersedes them.
            current = representatives.get(fam)
            if current is None or (g.is_family_representative and not current.is_family_representative):
                representatives[fam] = g

    blocking_guests: list[dict[str, Any]] = []
    blocking_guest_ids: set[str] = set()

    # Check independent guests, single-member families, and invite_individually members
    for g in missing_email:
        if not g.family_id or g.invite_individually or len(by_family[g.family_id]) == 1:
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
        combined_members = [m for m in members if not m.invite_individually]
        individual_count = len(members) - len(combined_members)
        rep = representatives.get(fam_id)
        explicit_designated = designated.get(fam_id)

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
            mode = "MIXED" if individual_count else "COMBINED_ONLY"
            explicit_invalid = (
                explicit_designated is not None
                and explicit_designated is not rep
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
                "individual_count": individual_count,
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


_BY_GUEST_ID = attrgetter("guest_id")
_BY_TABLE_ID = attrgetter("table_id")
_BY_REL_ID = attrgetter("rel_id")
_BY_CONSTRAINT_ID = attrgetter("constraint_id")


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
    # NOTE: the payload layout (keys, values, ordering) must stay byte-identical to previous releases:
    # finalized events persist this hash, so any change would mark every finalized plan as "changed".
    def _sorted_ids(ids: list[str]) -> list[str]:
        return ids if len(ids) < 2 else sorted(ids)

    guest_rows = [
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
            "prefer_with_guest_ids": _sorted_ids(g.prefer_with_guest_ids),
            "avoid_guest_ids": _sorted_ids(g.avoid_guest_ids),
            "assigned_table_id": g.assigned_table_id,
            "is_locked": g.is_locked,
        }
        for g in sorted(guests, key=_BY_GUEST_ID)
    ]
    table_rows = [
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
            "allowed_group_ids": _sorted_ids(t.allowed_group_ids),
            "is_available": t.is_available,
        }
        for t in sorted(tables, key=_BY_TABLE_ID)
    ]
    rel_rows = [
        {
            "rel_id": r.rel_id,
            "guest_a_id": r.guest_a_id,
            "guest_b_id": r.guest_b_id,
            "relation_type": r.relation_type.value,
            "is_mandatory": r.is_mandatory,
            "weight": r.weight,
        }
        for r in sorted(relationships, key=_BY_REL_ID)
    ]
    constraint_rows = [
        {
            "constraint_id": c.constraint_id,
            "scope": c.scope,
            "rule_type": c.rule_type.value,
            "is_mandatory": c.is_mandatory,
            "weight": c.weight,
            "params": c.params,
        }
        for c in sorted(constraints, key=_BY_CONSTRAINT_ID)
    ]
    payload = {
        "guests": guest_rows,
        "tables": table_rows,
        "relationships": rel_rows,
        "constraints": constraint_rows,
        "weights": weights.model_dump(mode="json") if weights else SolverWeights().model_dump(mode="json"),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
