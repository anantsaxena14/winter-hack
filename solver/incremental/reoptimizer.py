"""Localized disruption-minimizing incremental reoptimization engine."""

from __future__ import annotations

import time
from collections import defaultdict

from solver.constraints.spec import (
    compatibility_rejection_reason,
    extract_mandatory_warmth_threshold,
)
from solver.diagnostics.feasibility import run_preliminary_feasibility_checks
from solver.diagnostics.verifier import (
    compute_disruption_metrics,
    compute_satisfaction_score,
)
from solver.engine import SolveOptions, solve_seating
from solver.models import (
    PlanMode,
    SeatingPlan,
    SolverProblem,
    SolverStatus,
)
from solver.preprocessing.compatibility import build_compatibility_index


def _identify_affected_guests(problem: SolverProblem) -> tuple[set[str], set[str]]:
    """Identify guests & tables impacted by additions, removals, table outages, or rule changes."""
    index = build_compatibility_index(problem)
    prev = problem.previous_assignments
    confirmed_ids = {g.guest_id for g in index.confirmed_guests}

    affected_guests: set[str] = set()
    affected_tables: set[str] = set()
    min_warmth = extract_mandatory_warmth_threshold(
        problem.constraints, problem.min_mandatory_warmth
    )

    # Tables whose previously assigned guests are no longer confirmed (freed capacity)
    for gid, prev_tid in prev.items():
        if gid not in confirmed_ids:
            affected_tables.add(prev_tid)

    # Check each confirmed guest's previous placement
    table_prev_occupants: dict[str, list[str]] = defaultdict(list)
    for g in index.confirmed_guests:
        gid = g.guest_id
        prev_tid = prev.get(gid)
        if not prev_tid:
            affected_guests.add(gid)
            continue
        if prev_tid not in index.table_map:
            affected_guests.add(gid)
            affected_tables.add(prev_tid)
            continue
        table = index.table_map[prev_tid]
        if compatibility_rejection_reason(g, table, min_mandatory_warmth=min_warmth) is not None:
            affected_guests.add(gid)
            affected_tables.add(prev_tid)
            continue
        table_prev_occupants[prev_tid].append(gid)

    # Overloaded capacity or wheelchair slots at any table -> unpin unlocked guests there
    for tid, gids in table_prev_occupants.items():
        table = index.table_map[tid]
        wc_count = sum(1 for gid in gids if index.guest_map[gid].requires_wheelchair)
        if len(gids) > table.capacity or wc_count > table.wheelchair_capacity:
            affected_tables.add(tid)
            for gid in gids:
                if not index.guest_map[gid].is_locked:
                    affected_guests.add(gid)

    # Separation rules violated in previous arrangement
    for a, b in index.graph.must_separate_pairs:
        if prev.get(a) and prev.get(a) == prev.get(b):
            if not index.guest_map[a].is_locked:
                affected_guests.add(a)
            if not index.guest_map[b].is_locked:
                affected_guests.add(b)
            affected_tables.add(prev[a])

    # Mandatory together-components split across tables or containing an affected member
    for comp in index.graph.together_components:
        comp_tables = {prev.get(gid) for gid in comp}
        if len(comp_tables) > 1 or None in comp_tables or any(gid in affected_guests for gid in comp):
            affected_guests.update(comp)
            for tid in comp_tables:
                if tid:
                    affected_tables.add(tid)

    return affected_guests, affected_tables


def _with_frozen_guests(
    problem: SolverProblem,
    frozen_guest_ids: set[str],
    time_limit_seconds: float,
) -> SolverProblem:
    """Return a cloned problem where unaffected guests are temporarily locked to prior seats."""
    cloned_guests = []
    for g in problem.guests:
        gc = g.model_copy(deep=True)
        if gc.guest_id in frozen_guest_ids and gc.guest_id in problem.previous_assignments:
            gc.assigned_table_id = problem.previous_assignments[gc.guest_id]
            gc.is_locked = True
        cloned_guests.append(gc)

    return SolverProblem(
        event_id=problem.event_id,
        event_version=problem.event_version,
        guests=cloned_guests,
        tables=[t.model_copy(deep=True) for t in problem.tables],
        relationships=[r.model_copy(deep=True) for r in problem.relationships],
        constraints=[c.model_copy(deep=True) for c in problem.constraints],
        weights=problem.weights.model_copy(deep=True),
        previous_assignments=dict(problem.previous_assignments),
        allow_partial=problem.allow_partial,
        min_mandatory_warmth=problem.min_mandatory_warmth,
        time_limit_seconds=time_limit_seconds,
    )


def _format_change_summary(
    tier_label: str,
    newly_assigned: int,
    removed: int,
    moved: int,
    preserved_pct: float,
) -> str:
    parts = []
    if newly_assigned:
        parts.append(f"+{newly_assigned} newly seated")
    if removed:
        parts.append(f"-{removed} cancelled/removed")
    parts.append(f"{moved} existing guest(s) moved")
    parts.append(f"{preserved_pct}% preserved")
    return f"{tier_label}: " + ", ".join(parts) + "."


def solve_incremental(
    problem: SolverProblem,
    options: SolveOptions | None = None,
) -> SeatingPlan:
    """Incrementally reoptimize seating while minimizing disruption across 3 fallback tiers."""
    opts = options or SolveOptions(mode=PlanMode.INCREMENTAL)
    start_ns = time.perf_counter_ns()

    if not problem.previous_assignments:
        plan = solve_seating(problem, opts)
        plan.reoptimization_tier = "INITIAL_FULL"
        return plan

    # Pre-check updated problem feasibility before tiered freezing
    feas = run_preliminary_feasibility_checks(problem)
    if not feas.is_feasible:
        elapsed_ms = int((time.perf_counter_ns() - start_ns) / 1_000_000)
        return SeatingPlan(
            plan_version=opts.plan_version,
            base_event_version=problem.event_version,
            mode=PlanMode.INCREMENTAL,
            solver_status=SolverStatus.INFEASIBLE,
            satisfaction_score=0.0,
            mandatory_violations=0,
            execution_ms=elapsed_ms,
            diagnostics=feas.reasons,
            suggested_resolutions=feas.suggestions,
        )

    index = build_compatibility_index(problem)
    confirmed_ids = {g.guest_id for g in index.confirmed_guests}
    valid_prev_subset = {
        gid: tid
        for gid, tid in problem.previous_assignments.items()
        if gid in confirmed_ids and tid in index.table_map
    }
    sat_before = compute_satisfaction_score(problem, valid_prev_subset, graph=index.graph)

    affected_guests, affected_tables = _identify_affected_guests(problem)
    unaffected_ids = confirmed_ids - affected_guests

    # Fast path: nothing affected (only cancellations or unchanged snapshot)
    selected_plan: SeatingPlan | None = None
    tier_used = "TIER_1_LOCALIZED"

    # --- Tier 1: Strict freeze of all unaffected guests ---
    tier1_budget = max(1.0, min(problem.time_limit_seconds * 0.25, 2.5))
    tier1_prob = _with_frozen_guests(
        problem,
        unaffected_ids,
        time_limit_seconds=tier1_budget,
    )
    tier1_plan = solve_seating(
        tier1_prob,
        SolveOptions(
            plan_version=opts.plan_version,
            mode=PlanMode.INCREMENTAL,
            use_greedy_hint=True,
            num_workers=opts.num_workers,
        ),
    )
    if (
        tier1_plan.solver_status in (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE)
        and tier1_plan.mandatory_violations == 0
    ):
        selected_plan = tier1_plan
        tier_used = "TIER_1_LOCALIZED"

    # --- Tier 2: Expand neighborhood to tables with spare capacity / affected zones ---
    if selected_plan is None:
        table_occ: dict[str, int] = defaultdict(int)
        for gid, tid in valid_prev_subset.items():
            table_occ[tid] += 1

        # Include tables with free seats, affected tables, and top spare-capacity tables
        spare_tables = sorted(
            index.available_tables,
            key=lambda t: t.capacity - table_occ.get(t.table_id, 0),
            reverse=True,
        )
        neighborhood_tables = set(affected_tables)
        for t in spare_tables:
            if table_occ.get(t.table_id, 0) < t.capacity or len(neighborhood_tables) < max(4, len(spare_tables) // 3):
                neighborhood_tables.add(t.table_id)
            if len(neighborhood_tables) >= max(6, len(spare_tables) // 2):
                break

        # Also add tables matching affected guests' preferred zones
        affected_zones = {
            index.guest_map[gid].preferred_zone
            for gid in affected_guests
            if index.guest_map[gid].preferred_zone
        }
        for t in index.available_tables:
            if t.zone in affected_zones:
                neighborhood_tables.add(t.table_id)

        tier2_frozen = {
            gid
            for gid in unaffected_ids
            if not index.guest_map[gid].is_locked
            and problem.previous_assignments.get(gid) not in neighborhood_tables
        }
        # Always preserve organizer's own hard locks
        tier2_budget = max(1.5, min(problem.time_limit_seconds * 0.4, 4.0))
        tier2_prob = _with_frozen_guests(
            problem,
            tier2_frozen,
            time_limit_seconds=tier2_budget,
        )
        tier2_plan = solve_seating(
            tier2_prob,
            SolveOptions(
                plan_version=opts.plan_version,
                mode=PlanMode.INCREMENTAL,
                use_greedy_hint=True,
                num_workers=opts.num_workers,
            ),
        )
        if (
            tier2_plan.solver_status in (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE)
            and tier2_plan.mandatory_violations == 0
        ):
            selected_plan = tier2_plan
            tier_used = "TIER_2_NEIGHBORHOOD"

    # --- Tier 3: Full reoptimization fallback (with strong disruption penalty + warm hints) ---
    if selected_plan is None:
        tier3_plan = solve_seating(
            problem,
            SolveOptions(
                plan_version=opts.plan_version,
                mode=PlanMode.INCREMENTAL,
                use_greedy_hint=True,
                num_workers=opts.num_workers,
            ),
        )
        selected_plan = tier3_plan
        tier_used = "TIER_3_FULL_FALLBACK"

    total_ms = int((time.perf_counter_ns() - start_ns) / 1_000_000)
    selected_plan.execution_ms = total_ms
    selected_plan.mode = PlanMode.INCREMENTAL
    selected_plan.satisfaction_before = sat_before
    selected_plan.reoptimization_tier = tier_used
    selected_plan.disruption_metrics = compute_disruption_metrics(
        problem.previous_assignments, selected_plan.assignments
    )

    dm = selected_plan.disruption_metrics
    if selected_plan.solver_status in (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE):
        selected_plan.change_summary = _format_change_summary(
            tier_used,
            dm.newly_assigned,
            dm.removed_guests,
            dm.moved_guests,
            dm.preserved_pct,
        )
    else:
        selected_plan.change_summary = f"{tier_used} failed to find a feasible arrangement."

    return selected_plan
