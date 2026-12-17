"""Fast constraint-aware greedy baseline seating allocator."""

from __future__ import annotations

from collections import defaultdict

from solver.models import SolverProblem
from solver.objectives.weights import guest_table_affinity_score
from solver.preprocessing.compatibility import CompatibilityIndex, build_compatibility_index


def solve_greedy_baseline(
    problem: SolverProblem,
    index: CompatibilityIndex | None = None,
) -> tuple[dict[str, str], dict[str, str]]:
    """Assign confirmed guests greedily (most-constrained first) for baseline & warm starts."""
    idx = index or build_compatibility_index(problem)
    if idx.graph.contradictions:
        return {}, {
            g.guest_id: "Contradictory mandatory together/separate constraints exist."
            for g in idx.confirmed_guests
        }

    # Build separation adjacency map
    avoid_map: dict[str, set[str]] = defaultdict(set)
    for a, b in idx.graph.must_separate_pairs:
        avoid_map[a].add(b)
        avoid_map[b].add(a)

    # Group guests into units (either singleton or mandatory together-component)
    units: list[list[str]] = []
    seen: set[str] = set()
    for comp in idx.graph.together_components:
        units.append(list(comp))
        seen.update(comp)
    for g in idx.confirmed_guests:
        if g.guest_id not in seen:
            units.append([g.guest_id])

    # Sort units: locked first, then smallest candidate domain, keep families contiguous, largest unit, wheelchair/warmth
    family_sizes: dict[str, int] = defaultdict(int)
    for g in idx.confirmed_guests:
        if g.family_id:
            family_sizes[g.family_id] += 1

    def _unit_priority(unit: list[str]) -> tuple:
        has_lock = any(idx.guest_map[gid].is_locked for gid in unit)
        cand_count = len(idx.compatible_tables[unit[0]])
        wc_count = sum(1 for gid in unit if idx.guest_map[gid].requires_wheelchair)
        warm_count = sum(1 for gid in unit if idx.guest_map[gid].mandatory_warmth)
        fam_id = idx.guest_map[unit[0]].family_id or "zzz"
        fam_sz = family_sizes.get(fam_id, 0)
        return (
            0 if has_lock else 1,
            0 if wc_count > 0 else 1,
            0 if warm_count > 0 else 1,
            0 if cand_count <= 14 else 1,
            -fam_sz,
            fam_id,
            cand_count,
            -len(unit),
            unit[0],
        )

    units.sort(key=_unit_priority)

    remaining_cap = {t.table_id: t.capacity for t in idx.available_tables}
    remaining_wc = {t.table_id: t.wheelchair_capacity for t in idx.available_tables}
    table_occupants: dict[str, set[str]] = {t.table_id: set() for t in idx.available_tables}
    assignments: dict[str, str] = {}
    unassigned: dict[str, str] = {}

    for unit in units:
        rep = unit[0]
        # Candidate tables common to the unit (already propagated in index for components)
        candidates = idx.compatible_tables[rep]
        wc_needed = sum(1 for gid in unit if idx.guest_map[gid].requires_wheelchair)

        best_tid: str | None = None
        best_score = -10**9

        for tid in candidates:
            if remaining_cap[tid] < len(unit):
                continue
            if remaining_wc[tid] < wc_needed:
                continue
            occ = table_occupants[tid]
            if any(avoid_map[gid] & occ for gid in unit):
                continue

            # Affinity + family clustering + previous-seat continuity bonus
            score = 0
            for gid in unit:
                g = idx.guest_map[gid]
                score += guest_table_affinity_score(g, idx.table_map[tid], problem.weights)
                if problem.previous_assignments.get(gid) == tid:
                    score += problem.weights.disruption_minimization
                if g.family_id:
                    same_fam = sum(
                        1 for other in occ if idx.guest_map[other].family_id == g.family_id
                    )
                    score += same_fam * 150
            # Prefer partially occupied tables of the same family, else empty/roomy tables,
            # while reserving wheelchair-capable tables for wheelchair users when possible.
            same_fam_at_table = sum(
                1 for other in occ if idx.guest_map[other].family_id == idx.guest_map[unit[0]].family_id
            )
            if wc_needed == 0 and remaining_wc[tid] > 0:
                score -= remaining_wc[tid] * 12
            if same_fam_at_table == 0:
                score += remaining_cap[tid] * 2
            else:
                score -= remaining_cap[tid]

            if score > best_score:
                best_score = score
                best_tid = tid

        if best_tid is None:
            for gid in unit:
                unassigned[gid] = (
                    "No feasible table had remaining capacity, wheelchair slots, and separation compatibility."
                )
            continue

        remaining_cap[best_tid] -= len(unit)
        remaining_wc[best_tid] -= wc_needed
        table_occupants[best_tid].update(unit)
        for gid in unit:
            assignments[gid] = best_tid

    return assignments, unassigned
