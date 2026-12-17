"""Independent hard-constraint verifier and satisfaction/disruption evaluator."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from solver.constraints.spec import (
    compatibility_rejection_reason,
    extract_mandatory_warmth_threshold,
)
from solver.models import (
    DisruptionMetrics,
    Guest,
    RsvpStatus,
    SolverProblem,
    Table,
)
from solver.objectives.weights import (
    guest_table_affinity_score,
    normalized_family_pair_weight,
)
from solver.preprocessing.relationship_graph import build_relationship_graph


@dataclass
class VerificationResult:
    is_valid: bool
    violations: list[str] = field(default_factory=list)
    satisfaction_score: float = 0.0
    table_utilization_pct: float = 0.0


def verify_solution(
    problem: SolverProblem,
    assignments: dict[str, str],
    allow_partial: bool | None = None,
) -> VerificationResult:
    """Independently verify all 11 mandatory constraints and compute satisfaction score."""
    partial_mode = problem.allow_partial if allow_partial is None else allow_partial
    violations: list[str] = []

    guest_map: dict[str, Guest] = {g.guest_id: g for g in problem.guests}
    table_map: dict[str, Table] = {t.table_id: t for t in problem.tables}
    min_warmth = extract_mandatory_warmth_threshold(
        problem.constraints, problem.min_mandatory_warmth
    )
    graph = build_relationship_graph(
        problem.guests,
        problem.relationships,
        default_friend_weight=problem.weights.friend_together,
    )

    confirmed_ids = {g.guest_id for g in problem.guests if g.rsvp_status == RsvpStatus.CONFIRMED}

    # H8: Non-confirmed guests must not appear in assignments
    for gid in assignments:
        if gid not in guest_map:
            violations.append(f"H8: Unknown guest_id '{gid}' present in assignments.")
        elif gid not in confirmed_ids:
            violations.append(
                f"H8: Non-confirmed guest '{gid}' ({guest_map[gid].rsvp_status.value}) was assigned a seat."
            )

    # H1: Confirmed guest completeness check (unless explicit partial mode)
    if not partial_mode:
        missing = sorted(confirmed_ids - set(assignments.keys()))
        if missing:
            violations.append(
                f"H1: {len(missing)} confirmed guest(s) unassigned in complete-plan mode (e.g. {missing[:5]})."
            )

    # Check table existence, availability (H7), unary rules (H4, H6, H10, H11)
    table_guests: dict[str, list[Guest]] = defaultdict(list)
    for gid, tid in assignments.items():
        if tid not in table_map:
            violations.append(f"Assigned table '{tid}' for guest '{gid}' does not exist.")
            continue
        if gid not in guest_map:
            continue
        guest = guest_map[gid]
        table = table_map[tid]
        table_guests[tid].append(guest)

        reason = compatibility_rejection_reason(guest, table, min_mandatory_warmth=min_warmth)
        if reason is not None:
            violations.append(f"Unary hard rule violation: {reason}")

    # H6: Locked confirmed guest must be assigned to their locked table
    for gid in confirmed_ids:
        g = guest_map[gid]
        if g.is_locked:
            if assignments.get(gid) != g.assigned_table_id:
                violations.append(
                    f"H6: Locked guest '{gid}' expected at '{g.assigned_table_id}', got '{assignments.get(gid)}'."
                )

    # H2 & H3: Table capacity & wheelchair capacity
    for tid, occupants in table_guests.items():
        table = table_map[tid]
        if len(occupants) > table.capacity:
            violations.append(
                f"H2: Table '{table.name}' ({tid}) exceeds capacity: {len(occupants)} > {table.capacity}."
            )
        wc_count = sum(1 for g in occupants if g.requires_wheelchair)
        if wc_count > table.wheelchair_capacity:
            violations.append(
                f"H3: Table '{table.name}' ({tid}) exceeds wheelchair capacity: {wc_count} > {table.wheelchair_capacity}."
            )

    # H5: Separation pairs
    for a, b in sorted(graph.must_separate_pairs):
        if a in assignments and b in assignments and assignments[a] == assignments[b]:
            violations.append(
                f"H5: Separated guests '{a}' and '{b}' were placed together at table '{assignments[a]}'."
            )

    # H9: Mandatory together components
    for comp in graph.together_components:
        assigned_tables = {assignments[gid] for gid in comp if gid in assignments}
        if len(assigned_tables) > 1:
            violations.append(
                f"H9: Mandatory group {comp} was split across tables {sorted(assigned_tables)}."
            )
        if not partial_mode and len(assigned_tables) == 0 and comp:
            violations.append(f"H9: Mandatory group {comp} has no assigned table.")

    satisfaction = compute_satisfaction_score(problem, assignments, graph)
    total_avail_seats = sum(t.capacity for t in problem.tables if t.is_available)
    util_pct = round((len(assignments) / total_avail_seats) * 100.0, 2) if total_avail_seats else 0.0

    return VerificationResult(
        is_valid=len(violations) == 0,
        violations=violations,
        satisfaction_score=satisfaction,
        table_utilization_pct=util_pct,
    )


def compute_satisfaction_score(
    problem: SolverProblem,
    assignments: dict[str, str],
    graph=None,
) -> float:
    """Compute normalized 0-100 satisfaction score across attainable soft preferences."""
    confirmed = [g for g in problem.guests if g.rsvp_status == RsvpStatus.CONFIRMED]
    if not confirmed:
        return 100.0

    g_graph = graph or build_relationship_graph(
        problem.guests,
        problem.relationships,
        default_friend_weight=problem.weights.friend_together,
    )
    table_map = {t.table_id: t for t in problem.tables}
    avail_tables = [t for t in problem.tables if t.is_available]

    earned = 0.0
    max_possible = 0.0

    # 1. Guest-table affinity (elder warmth, VIP stage/table, preferred zone, preferred table)
    for g in confirmed:
        best_guest_score = max(
            (guest_table_affinity_score(g, t, problem.weights) for t in avail_tables),
            default=0,
        )
        if best_guest_score > 0:
            max_possible += best_guest_score
        if g.guest_id in assignments and assignments[g.guest_id] in table_map:
            actual = guest_table_affinity_score(g, table_map[assignments[g.guest_id]], problem.weights)
            earned += max(0, actual)

    # 2. Family cohesion (normalized by family size)
    families: dict[str, list[str]] = defaultdict(list)
    for g in confirmed:
        if g.family_id:
            families[g.family_id].append(g.guest_id)
    for members in families.values():
        if len(members) < 2 or problem.weights.family_cohesion <= 0:
            continue
        pair_w = normalized_family_pair_weight(len(members), problem.weights.family_cohesion)
        for i in range(len(members)):
            for j in range(i + 1, len(members)):
                a, b = members[i], members[j]
                if (a, b) in g_graph.must_separate_pairs or (b, a) in g_graph.must_separate_pairs:
                    continue
                max_possible += pair_w
                if a in assignments and assignments.get(a) == assignments.get(b):
                    earned += pair_w

    # 3. Friend pairs
    for (a, b), weight in g_graph.prefer_together_pairs.items():
        if weight <= 0:
            continue
        max_possible += weight
        if a in assignments and assignments.get(a) == assignments.get(b):
            earned += weight

    if max_possible <= 0:
        return 100.0 if len(assignments) == len(confirmed) else round((len(assignments) / len(confirmed)) * 100.0, 2)

    raw_pct = max(0.0, min(100.0, (earned / max_possible) * 100.0))
    return round(raw_pct, 2)


def compute_disruption_metrics(
    previous_assignments: dict[str, str],
    new_assignments: dict[str, str],
) -> DisruptionMetrics:
    """Compare previous and new seating arrangements to summarize disruption."""
    prev_keys = set(previous_assignments.keys())
    new_keys = set(new_assignments.keys())

    newly_assigned = len(new_keys - prev_keys)
    removed_guests = len(prev_keys - new_keys)
    common = prev_keys & new_keys

    moved = 0
    preserved = 0
    affected_tables: set[str] = set()

    for gid in common:
        old_t = previous_assignments[gid]
        new_t = new_assignments[gid]
        if old_t == new_t:
            preserved += 1
        else:
            moved += 1
            affected_tables.add(old_t)
            affected_tables.add(new_t)

    for gid in new_keys - prev_keys:
        affected_tables.add(new_assignments[gid])
    for gid in prev_keys - new_keys:
        affected_tables.add(previous_assignments[gid])

    preserved_pct = round((preserved / len(common)) * 100.0, 2) if common else 100.0
    return DisruptionMetrics(
        newly_assigned=newly_assigned,
        removed_guests=removed_guests,
        moved_guests=moved,
        preserved_guests=preserved,
        preserved_pct=preserved_pct,
        affected_table_ids=sorted(affected_tables),
    )
