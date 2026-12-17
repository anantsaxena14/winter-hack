"""Localized disruption-minimizing incremental reoptimization engine."""

from __future__ import annotations

import time
from collections import Counter, defaultdict
from dataclasses import replace

from solver.diagnostics.feasibility import run_preliminary_feasibility_checks
from solver.diagnostics.verifier import (
    compute_disruption_metrics,
    compute_satisfaction_score,
    verify_solution,
)
from solver.engine import SolveOptions, solve_seating
from solver.models import (
    PlanMode,
    SeatingPlan,
    SolverProblem,
    SolverStatus,
)
from solver.objectives.weights import guest_table_affinity_score
from solver.preprocessing.compatibility import CompatibilityIndex, build_compatibility_index


def _identify_affected_guests(problem: SolverProblem, index: CompatibilityIndex) -> set[str]:
    """Identify invalid prior seats, then expand to mandatory groups."""
    prev = problem.previous_assignments
    affected_guests: set[str] = set()
    table_prev_occupants: dict[str, list[str]] = defaultdict(list)
    for g in index.confirmed_guests:
        gid = g.guest_id
        tid = prev.get(gid)
        if tid is None or tid not in index.compatible_tables[gid]:
            affected_guests.add(gid)
        else:
            table_prev_occupants[tid].append(gid)

    # Overloaded capacity or wheelchair slots at any table -> unpin unlocked guests there
    for tid, gids in table_prev_occupants.items():
        table = index.table_map[tid]
        wc_count = sum(1 for gid in gids if index.guest_map[gid].requires_wheelchair)
        if len(gids) > table.capacity or wc_count > table.wheelchair_capacity:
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

    # Mandatory together-components split across tables or containing an affected member
    for comp in index.graph.together_components:
        comp_tables = {prev.get(gid) for gid in comp}
        if len(comp_tables) > 1 or None in comp_tables or any(gid in affected_guests for gid in comp):
            affected_guests.update(comp)

    return affected_guests


def _direct_arrival(problem: SolverProblem, index: CompatibilityIndex, gid: str,
                    seated: dict[str, str]) -> dict[str, str] | None:
    """Rank legal spare seats for one arrival without moving an existing guest."""
    guest = index.guest_map[gid]
    occupied = Counter(seated.values())
    wheelchair = Counter(t for g, t in seated.items() if index.guest_map[g].requires_wheelchair)
    forbidden = {seated.get(b if a == gid else a)
                 for a, b in index.graph.must_separate_pairs if gid in (a, b)}
    family_tables = {t for g, t in seated.items()
                     if guest.family_id and index.guest_map[g].family_id == guest.family_id}
    friends = Counter()
    for (a, b), weight in index.graph.prefer_together_pairs.items():
        if gid in (a, b):
            friends[seated.get(b if a == gid else a)] += weight
    weights = problem.weights
    mean = max(1, round(len(index.confirmed_guests) / len(index.available_tables)))
    scores = {}
    for tid in index.compatible_tables[gid]:
        table = index.table_map[tid]
        if tid in forbidden or occupied[tid] >= table.capacity:
            continue
        if guest.requires_wheelchair and wheelchair[tid] >= table.wheelchair_capacity:
            continue
        score = guest_table_affinity_score(guest, table, weights) + friends[tid]
        if tid in family_tables:
            score += weights.family_cohesion * 2
        if weights.balanced_occupancy:
            balance = max(1, round(weights.balanced_occupancy / 10))
            score += balance if occupied[tid] < mean else -balance
        scores[tid] = score
    if not scores:
        return None
    return {**seated, gid: max(scores, key=scores.get)}


def _repair_index(problem: SolverProblem, index: CompatibilityIndex,
                  affected: set[str], expand: bool) -> CompatibilityIndex | None:
    """Keep unaffected units at their seats, optionally allowing one relocation into spare space."""
    prev = problem.previous_assignments
    fixed = {g.guest_id: prev[g.guest_id] for g in index.confirmed_guests if g.guest_id not in affected}
    occupied = Counter(fixed.values())
    spare = {t.table_id for t in index.available_tables if occupied[t.table_id] < t.capacity}
    # Prefer opening reserved capacity. Allowing every guest to move into
    # a single ordinary spare seat would reopen nearly the entire wedding.
    reserved = {t for t in spare if index.table_map[t].is_vip_only}
    transfers = reserved or spare
    destinations = spare.copy()
    domains = {}
    for gid, current in fixed.items():
        domains[gid] = [current]
        if expand and current not in spare:
            alternatives = [t for t in index.compatible_tables[gid] if t in transfers]
            if alternatives:
                domains[gid].extend(alternatives)
                destinations.add(current)
    for gid in affected:
        domains[gid] = [t for t in index.compatible_tables[gid] if t in destinations]
        if not domains[gid]:
            return None
    return replace(index, compatible_tables=domains)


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
    deadline = start_ns / 1e9 + problem.time_limit_seconds
    index = build_compatibility_index(problem)
    feas = run_preliminary_feasibility_checks(problem, index=index)
    if not problem.allow_partial and feas.is_feasible:
        # Some VIPs are locked or grouped with non-VIPs and cannot use reserved seats.
        reserved = {t.table_id for t in index.available_tables if t.is_vip_only}
        if reserved:
            ordinary = sum(t.capacity for t in index.available_tables if not t.is_vip_only)
            demand = sum(reserved.isdisjoint(ts) for ts in index.compatible_tables.values())
            if demand > ordinary:
                feas.is_feasible = False
                feas.reasons.append(
                    f"{demand} guests cannot use VIP-only seats, but only {ordinary} general seats are available."
                )
                feas.suggestions.append("Add general seats or release a VIP-only table.")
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

    confirmed_ids = {g.guest_id for g in index.confirmed_guests}
    valid_prev_subset = {
        gid: tid
        for gid, tid in problem.previous_assignments.items()
        if gid in confirmed_ids and tid in index.table_map
    }
    affected = _identify_affected_guests(problem, index)
    selected_plan = None
    tier_used = "TIER_1_LOCALIZED"
    direct = valid_prev_subset if not affected else None
    if len(affected) == 1 and not problem.allow_partial:
        gid = next(iter(affected))
        if gid not in problem.previous_assignments:
            direct = _direct_arrival(problem, index, gid, valid_prev_subset)
    if direct is not None and not problem.allow_partial:
        check = verify_solution(problem, direct, allow_partial=False)
        if check.is_valid:
            selected_plan = SeatingPlan(
                plan_version=opts.plan_version, base_event_version=problem.event_version,
                mode=PlanMode.INCREMENTAL, solver_status=SolverStatus.FEASIBLE,
                assignments=direct, satisfaction_score=check.satisfaction_score,
            )
    sat_before = (selected_plan.satisfaction_score if selected_plan and not affected else
                  compute_satisfaction_score(problem, valid_prev_subset, graph=index.graph))

    repair_options = replace(opts, mode=PlanMode.INCREMENTAL, use_symmetry_breaking=False)
    if not selected_plan and not problem.allow_partial:
        for expand, fraction in [(False, 0.2), (True, 0.4)]:
            if time.perf_counter() >= deadline:
                break
            restricted = _repair_index(problem, index, affected, expand)
            if restricted is None:
                continue
            limit = min(deadline, time.perf_counter() + min(0.65, problem.time_limit_seconds * fraction))
            plan = solve_seating(problem, repair_options, _index=restricted,
                                 _deadline=limit, _restricted=True)
            if plan.solver_status in (SolverStatus.FEASIBLE, SolverStatus.OPTIMAL) and not plan.mandatory_violations:
                # The certificate only covers the restricted domains.
                plan.solver_status = SolverStatus.FEASIBLE
                plan.objective_bound = None
                selected_plan = plan
                if expand:
                    tier_used = "TIER_2_NEIGHBORHOOD"
                break

    if selected_plan is None:
        tier_used = "TIER_3_FULL_FALLBACK"
        if time.perf_counter() >= deadline:
            selected_plan = SeatingPlan(
                plan_version=opts.plan_version, base_event_version=problem.event_version,
                mode=PlanMode.INCREMENTAL, solver_status=SolverStatus.UNKNOWN,
                diagnostics=["Incremental search budget expired before full reoptimization."],
            )
        else:
            selected_plan = solve_seating(problem, repair_options, _index=index, _deadline=deadline)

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
