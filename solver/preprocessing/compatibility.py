"""Precompute guest-to-table compatibility and group-pruned candidate domains."""

from __future__ import annotations

from dataclasses import dataclass, field

from solver.constraints.spec import (
    compatibility_rejection_reason,
    extract_mandatory_warmth_threshold,
)
from solver.models import Guest, RsvpStatus, SolverProblem, Table
from solver.preprocessing.relationship_graph import RelationshipGraph, build_relationship_graph


@dataclass
class CompatibilityIndex:
    confirmed_guests: list[Guest]
    guest_map: dict[str, Guest]
    available_tables: list[Table]
    table_map: dict[str, Table]
    graph: RelationshipGraph
    min_mandatory_warmth: int
    compatible_tables: dict[str, list[str]] = field(default_factory=dict)
    rejection_reasons: dict[str, list[str]] = field(default_factory=dict)
    interchangeable_table_groups: list[list[str]] = field(default_factory=list)


def _table_signature(table: Table) -> tuple:
    return (
        table.capacity,
        table.wheelchair_capacity,
        table.zone,
        table.warmth_rating,
        table.draught_exposure.value,
        table.near_entrance,
        table.near_stage,
        table.is_vip_only,
        tuple(sorted(table.allowed_group_ids)),
    )


def build_compatibility_index(problem: SolverProblem) -> CompatibilityIndex:
    """Prune impossible (guest, table) pairs and propagate mandatory group restrictions."""
    confirmed = [g for g in problem.guests if g.rsvp_status == RsvpStatus.CONFIRMED]
    guest_map = {g.guest_id: g for g in confirmed}
    available_tables = [t for t in problem.tables if t.is_available]
    table_map = {t.table_id: t for t in available_tables}
    min_warmth = extract_mandatory_warmth_threshold(
        problem.constraints, problem.min_mandatory_warmth
    )
    graph = build_relationship_graph(
        problem.guests,
        problem.relationships,
        default_friend_weight=problem.weights.friend_together,
    )

    compatible: dict[str, list[str]] = {}
    reasons: dict[str, list[str]] = {}

    for g in confirmed:
        cand_ids: list[str] = []
        rej: list[str] = []
        for t in available_tables:
            reason = compatibility_rejection_reason(g, t, min_mandatory_warmth=min_warmth)
            if reason is None:
                cand_ids.append(t.table_id)
            else:
                rej.append(reason)
        compatible[g.guest_id] = cand_ids
        reasons[g.guest_id] = rej

    # Propagate mandatory together-component restrictions onto all members
    for members in graph.together_components:
        member_objs = [guest_map[gid] for gid in members]
        group_size = len(member_objs)
        wc_needed = sum(1 for m in member_objs if m.requires_wheelchair)

        common_tables = set(compatible[members[0]])
        for gid in members[1:]:
            common_tables &= set(compatible[gid])

        valid_for_group = [
            tid
            for tid in sorted(common_tables)
            if table_map[tid].capacity >= group_size
            and table_map[tid].wheelchair_capacity >= wc_needed
        ]
        for gid in members:
            compatible[gid] = valid_for_group

    # Identify genuinely interchangeable tables (never referenced directly by locks/prefs/history)
    referenced_tables = set(problem.previous_assignments.values())
    for g in confirmed:
        if g.preferred_table_id:
            referenced_tables.add(g.preferred_table_id)
        if g.is_locked and g.assigned_table_id:
            referenced_tables.add(g.assigned_table_id)

    sig_buckets: dict[tuple, list[str]] = {}
    for t in available_tables:
        if t.table_id not in referenced_tables:
            sig_buckets.setdefault(_table_signature(t), []).append(t.table_id)
    interchangeable = [sorted(tids) for tids in sig_buckets.values() if len(tids) > 1]

    return CompatibilityIndex(
        confirmed_guests=confirmed,
        guest_map=guest_map,
        available_tables=available_tables,
        table_map=table_map,
        graph=graph,
        min_mandatory_warmth=min_warmth,
        compatible_tables=compatible,
        rejection_reasons=reasons,
        interchangeable_table_groups=interchangeable,
    )
