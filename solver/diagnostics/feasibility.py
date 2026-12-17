"""Preliminary feasibility checks and actionable resolution suggestions."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from solver.constraints.spec import extract_mandatory_warmth_threshold
from solver.models import RsvpStatus, SolverProblem
from solver.preprocessing.compatibility import CompatibilityIndex, build_compatibility_index


@dataclass
class FeasibilityReport:
    is_feasible: bool
    reasons: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)


def run_preliminary_feasibility_checks(
    problem: SolverProblem,
    index: CompatibilityIndex | None = None,
) -> FeasibilityReport:
    """Detect deterministic infeasibility causes before running CP-SAT."""
    idx = index or build_compatibility_index(problem)
    confirmed = idx.confirmed_guests
    tables = idx.available_tables

    if not confirmed:
        return FeasibilityReport(is_feasible=True)

    reasons: list[str] = []
    suggestions: list[str] = []

    # 1. Contradictory relationship rules (direct or cyclic)
    if idx.graph.contradictions:
        reasons.extend(idx.graph.contradictions)
        suggestions.append(
            "Remove or convert one of the conflicting mandatory together/separate relationships into a soft preference."
        )

    # 2. Zero available tables
    if not tables:
        reasons.append(f"{len(confirmed)} confirmed guest(s) need seating, but 0 available tables exist.")
        suggestions.append("Add at least one available table or mark existing tables as available.")
        return FeasibilityReport(is_feasible=False, reasons=reasons, suggestions=suggestions)

    # 3. Total seat capacity check (strict in complete mode)
    total_seats = sum(t.capacity for t in tables)
    if not problem.allow_partial and len(confirmed) > total_seats:
        deficit = len(confirmed) - total_seats
        reasons.append(
            f"{len(confirmed)} confirmed guests require seats, but only {total_seats} seats are available (short by {deficit})."
        )
        suggestions.append(
            f"Add table capacity for at least {deficit} more guest(s), or enable explicit Partial-Plan Mode."
        )

    # 4. Wheelchair accessible capacity check
    wc_guests = [g for g in confirmed if g.requires_wheelchair]
    total_wc_slots = sum(t.wheelchair_capacity for t in tables)
    if not problem.allow_partial and len(wc_guests) > total_wc_slots:
        reasons.append(
            f"{len(wc_guests)} confirmed wheelchair guest(s) require accessible seating, "
            f"but only {total_wc_slots} wheelchair position(s) exist across available tables."
        )
        suggestions.append(
            f"Increase wheelchair_capacity by at least {len(wc_guests) - total_wc_slots} across indoor tables, or add an accessible table."
        )

    # 5. Mandatory warmth demand check
    min_warmth = extract_mandatory_warmth_threshold(
        problem.constraints, problem.min_mandatory_warmth
    )
    warm_guests = [g for g in confirmed if g.mandatory_warmth]
    warm_seats = sum(t.capacity for t in tables if t.warmth_rating >= min_warmth)
    if not problem.allow_partial and len(warm_guests) > warm_seats:
        reasons.append(
            f"Mandatory warm seating demand ({len(warm_guests)} guests requiring warmth >= {min_warmth}) "
            f"exceeds available warm seats ({warm_seats})."
        )
        suggestions.append(
            "Add heated indoor tables, raise warmth ratings where heaters are placed, or convert selected mandatory warmth rules to soft preferences."
        )

    # 6. Simultaneous wheelchair + mandatory warmth intersection check
    wc_warm_guests = [g for g in confirmed if g.requires_wheelchair and g.mandatory_warmth]
    wc_warm_slots = sum(t.wheelchair_capacity for t in tables if t.warmth_rating >= min_warmth)
    if not problem.allow_partial and len(wc_warm_guests) > wc_warm_slots:
        reasons.append(
            f"{len(wc_warm_guests)} guest(s) require BOTH wheelchair access and mandatory warmth (>= {min_warmth}), "
            f"but only {wc_warm_slots} wheelchair slots exist at warm tables."
        )
        suggestions.append(
            "Move accessible tables into heated indoor zones or add heaters near accessible tables."
        )

    # 7. Non-VIP capacity check (if VIP-only tables restrict non-VIPs)
    non_vip_guests = [g for g in confirmed if not g.is_vip]
    non_vip_seats = sum(t.capacity for t in tables if not t.is_vip_only)
    if not problem.allow_partial and len(non_vip_guests) > non_vip_seats:
        reasons.append(
            f"{len(non_vip_guests)} non-VIP guest(s) exceed the {non_vip_seats} non-VIP seats available "
            f"(VIP-only tables reserve {total_seats - non_vip_seats} seats)."
        )
        suggestions.append("Remove the VIP-only restriction from one or more tables or add general tables.")

    # 8. Mandatory together-groups vs table capacity / compatibility
    max_table_cap = max((t.capacity for t in tables), default=0)
    for comp in idx.graph.together_components:
        if len(comp) > max_table_cap:
            reasons.append(
                f"Mandatory seating group of {len(comp)} guests ({comp[:4]}...) exceeds maximum table capacity ({max_table_cap})."
            )
            suggestions.append(
                "Split the mandatory group into smaller sub-groups or increase table capacity."
            )
        elif not problem.allow_partial and len(idx.compatible_tables[comp[0]]) == 0:
            reasons.append(
                f"Mandatory seating group ({comp}) has no single table compatible with all members' requirements."
            )
            suggestions.append(
                "Relax one member's mandatory table restriction or split the mandatory group."
            )

    # 9. Locked assignment conflicts (capacity, wheelchair, unavailable table, separation)
    locked_by_table: dict[str, list[str]] = defaultdict(list)
    for g in confirmed:
        if g.is_locked:
            if not g.assigned_table_id:
                reasons.append(f"Locked guest '{g.name}' ({g.guest_id}) has no assigned_table_id.")
                suggestions.append(f"Assign a valid table or unlock guest '{g.guest_id}'.")
            elif g.assigned_table_id not in idx.table_map:
                reasons.append(
                    f"Locked guest '{g.name}' ({g.guest_id}) is pinned to missing or unavailable table '{g.assigned_table_id}'."
                )
                suggestions.append(f"Unlock guest '{g.guest_id}' or mark table '{g.assigned_table_id}' available.")
            else:
                locked_by_table[g.assigned_table_id].append(g.guest_id)
                if g.assigned_table_id not in idx.compatible_tables[g.guest_id]:
                    reasons.append(
                        f"Locked guest '{g.name}' ({g.guest_id}) is incompatible with pinned table '{g.assigned_table_id}'."
                    )
                    suggestions.append(
                        f"Unlock guest '{g.guest_id}' or update table '{g.assigned_table_id}' configuration."
                    )

    for tid, locked_gids in locked_by_table.items():
        t = idx.table_map[tid]
        if len(locked_gids) > t.capacity:
            reasons.append(
                f"Locked assignments ({len(locked_gids)} guests) exceed table '{t.name}' capacity ({t.capacity})."
            )
            suggestions.append(f"Unlock {len(locked_gids) - t.capacity} guest(s) at '{t.name}' or increase capacity.")
        wc_locked = sum(1 for gid in locked_gids if idx.guest_map[gid].requires_wheelchair)
        if wc_locked > t.wheelchair_capacity:
            reasons.append(
                f"Locked wheelchair guests ({wc_locked}) exceed table '{t.name}' wheelchair capacity ({t.wheelchair_capacity})."
            )
            suggestions.append(f"Increase wheelchair capacity at '{t.name}' or unlock selected guests.")

    for a, b in sorted(idx.graph.must_separate_pairs):
        ga, gb = idx.guest_map[a], idx.guest_map[b]
        if ga.is_locked and gb.is_locked and ga.assigned_table_id and ga.assigned_table_id == gb.assigned_table_id:
            reasons.append(
                f"Locked guests '{ga.name}' ({a}) and '{gb.name}' ({b}) are pinned to the same table '{ga.assigned_table_id}' despite a separation constraint."
            )
            suggestions.append(f"Unlock '{a}' or '{b}', or remove their separation rule.")

    # 10. Individual guest compatibility check (when not already covered above)
    if not problem.allow_partial:
        for g in confirmed:
            if not idx.compatible_tables[g.guest_id] and g.guest_id not in idx.graph.guest_component_id:
                reasons.append(
                    f"Confirmed guest '{g.name}' ({g.guest_id}) has no compatible available table."
                )
                if g.requires_wheelchair:
                    suggestions.append(f"Enable wheelchair access on a compatible table for '{g.name}'.")
                if g.mandatory_warmth:
                    suggestions.append(f"Convert mandatory warmth on '{g.name}' to soft preference or add warm tables.")

    # Deduplicate while preserving order
    dedup_reasons = list(dict.fromkeys(reasons))
    dedup_suggestions = list(dict.fromkeys(suggestions))
    return FeasibilityReport(
        is_feasible=len(dedup_reasons) == 0,
        reasons=dedup_reasons,
        suggestions=dedup_suggestions,
    )
