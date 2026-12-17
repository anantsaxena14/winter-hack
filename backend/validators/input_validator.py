"""Server-side validation and formula-safe CSV import/export utilities."""

from __future__ import annotations

import csv
import io
from collections import Counter
from dataclasses import dataclass, field

from solver.models import (
    AgeCategory,
    Guest,
    GuestRelationship,
    RelationType,
    RsvpStatus,
    SolverProblem,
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
                family_id=row.get("family_id") or None,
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
        "family_id",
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
                "family_id": sanitize_csv_cell(g.family_id),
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
