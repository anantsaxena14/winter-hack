"""Core Google OR-Tools CP-SAT seating optimization engine.

Kept strictly independent of AWS SDKs so it can be unit-tested and benchmarked locally.
"""

from __future__ import annotations

import time
from collections import defaultdict
from dataclasses import dataclass

from ortools.sat.python import cp_model

from solver.diagnostics.verifier import (
    compute_disruption_metrics,
    verify_solution,
)
from solver.models import (
    PlanMode,
    SeatingPlan,
    SolverProblem,
    SolverStatus,
)
from solver.objectives.weights import guest_table_affinity_score
from solver.preprocessing.compatibility import CompatibilityIndex, build_compatibility_index
from solver.preprocessing.greedy_baseline import solve_greedy_baseline

ENGINE_VERSION = "0.4.0"

PARTIAL_ASSIGN_REWARD = 100_000


@dataclass
class SolveOptions:
    plan_version: int = 1
    mode: PlanMode = PlanMode.INITIAL
    use_greedy_hint: bool = True
    use_symmetry_breaking: bool = False
    num_workers: int = 4


def _map_ortools_status(status: int) -> SolverStatus:
    if status == cp_model.OPTIMAL:
        return SolverStatus.OPTIMAL
    if status == cp_model.FEASIBLE:
        return SolverStatus.FEASIBLE
    if status == cp_model.INFEASIBLE:
        return SolverStatus.INFEASIBLE
    if status == cp_model.MODEL_INVALID:
        return SolverStatus.MODEL_INVALID
    return SolverStatus.UNKNOWN


def _build_units(index: CompatibilityIndex) -> tuple[list[list[str]], dict[str, int]]:
    units: list[list[str]] = []
    unit_of: dict[str, int] = {}
    seen: set[str] = set()

    for comp in index.graph.together_components:
        uid = len(units)
        units.append(list(comp))
        for gid in comp:
            unit_of[gid] = uid
            seen.add(gid)

    for g in index.confirmed_guests:
        if g.guest_id not in seen:
            uid = len(units)
            units.append([g.guest_id])
            unit_of[g.guest_id] = uid

    return units, unit_of


def _collect_family_units(
    index: CompatibilityIndex,
    unit_of: dict[str, int],
) -> dict[str, list[int]]:
    """Map each family_id (with >=2 distinct units) to its unique solver unit IDs."""
    fam_units: dict[str, set[int]] = defaultdict(set)
    for g in index.confirmed_guests:
        if g.family_id:
            fam_units[g.family_id].add(unit_of[g.guest_id])
    return {fid: sorted(uids) for fid, uids in fam_units.items() if len(uids) >= 2}


def _collect_friend_unit_pairs(
    index: CompatibilityIndex,
    unit_of: dict[str, int],
) -> dict[tuple[int, int], int]:
    """Combine explicit friend preferences onto unique unit pairs without double-counting."""
    pair_weights: dict[tuple[int, int], int] = defaultdict(int)
    for (a, b), weight in index.graph.prefer_together_pairs.items():
        if weight <= 0:
            continue
        ua, ub = unit_of[a], unit_of[b]
        if ua == ub:
            continue
        key = (ua, ub) if ua < ub else (ub, ua)
        pair_weights[key] += weight
    return pair_weights


def solve_seating(
    problem: SolverProblem,
    options: SolveOptions | None = None,
) -> SeatingPlan:
    """Solve the seating problem using Google OR-Tools CP-SAT and independently verify output."""
    opts = options or SolveOptions()
    start_ns = time.perf_counter_ns()

    index = build_compatibility_index(problem)
    confirmed = index.confirmed_guests

    # Trivial empty case
    if not confirmed:
        elapsed_ms = int((time.perf_counter_ns() - start_ns) / 1_000_000)
        return SeatingPlan(
            plan_version=opts.plan_version,
            base_event_version=problem.event_version,
            mode=PlanMode.PARTIAL if problem.allow_partial else opts.mode,
            solver_status=SolverStatus.OPTIMAL,
            satisfaction_score=100.0,
            mandatory_violations=0,
            execution_ms=elapsed_ms,
            assignments={},
            disruption_metrics=compute_disruption_metrics(problem.previous_assignments, {}),
        )

    # Fast-fail on graph contradictions
    if index.graph.contradictions:
        elapsed_ms = int((time.perf_counter_ns() - start_ns) / 1_000_000)
        return SeatingPlan(
            plan_version=opts.plan_version,
            base_event_version=problem.event_version,
            mode=PlanMode.PARTIAL if problem.allow_partial else opts.mode,
            solver_status=SolverStatus.INFEASIBLE,
            satisfaction_score=0.0,
            mandatory_violations=0,
            execution_ms=elapsed_ms,
            diagnostics=list(index.graph.contradictions),
            suggested_resolutions=[
                "Remove or downgrade one of the conflicting mandatory together/separate constraints."
            ],
        )

    # Fast-fail in complete mode if any guest has zero compatible tables
    if not problem.allow_partial:
        blocked = [
            g for g in confirmed if len(index.compatible_tables[g.guest_id]) == 0
        ]
        if blocked:
            elapsed_ms = int((time.perf_counter_ns() - start_ns) / 1_000_000)
            sample = ", ".join(f"{g.name} ({g.guest_id})" for g in blocked[:5])
            return SeatingPlan(
                plan_version=opts.plan_version,
                base_event_version=problem.event_version,
                mode=opts.mode,
                solver_status=SolverStatus.INFEASIBLE,
                satisfaction_score=0.0,
                mandatory_violations=0,
                execution_ms=elapsed_ms,
                diagnostics=[
                    f"{len(blocked)} confirmed guest(s) have no compatible tables (e.g. {sample})."
                ],
                suggested_resolutions=[
                    "Make more tables available or enable wheelchair/warmth/VIP eligibility on suitable tables.",
                    "Or enable explicit Partial-Plan Mode to seat all compatible guests.",
                ],
            )

    units, unit_of = _build_units(index)
    model = cp_model.CpModel()

    # Decision variables x[unit_id, table_id] only for compatible domains
    x: dict[tuple[int, str], cp_model.IntVar] = {}
    unit_tables: dict[int, list[str]] = {}
    table_unit_vars: dict[str, list[tuple[int, cp_model.IntVar]]] = defaultdict(list)

    for uid, members in enumerate(units):
        rep = members[0]
        cand_tables = index.compatible_tables[rep]
        unit_tables[uid] = cand_tables
        for tid in cand_tables:
            var = model.new_bool_var(f"u{uid}_{tid}")
            x[(uid, tid)] = var
            table_unit_vars[tid].append((uid, var))

    # H1: Assignment constraint per unit
    for uid, cand_tables in unit_tables.items():
        vars_for_unit = [x[(uid, tid)] for tid in cand_tables]
        if problem.allow_partial:
            model.add(sum(vars_for_unit) <= 1)
        elif vars_for_unit:
            model.add(sum(vars_for_unit) == 1)

    # H2 & H3: Table capacity and wheelchair capacity
    for table in index.available_tables:
        tid = table.table_id
        entries = table_unit_vars.get(tid, [])
        if not entries:
            continue
        model.add(sum(len(units[uid]) * var for uid, var in entries) <= table.capacity)

        wc_entries = [
            (sum(1 for gid in units[uid] if index.guest_map[gid].requires_wheelchair), var)
            for uid, var in entries
        ]
        wc_terms = [wc_cnt * var for wc_cnt, var in wc_entries if wc_cnt > 0]
        if wc_terms:
            model.add(sum(wc_terms) <= table.wheelchair_capacity)

    # H5: Mandatory separation constraints
    sep_unit_pairs: set[tuple[int, int]] = set()
    for a, b in index.graph.must_separate_pairs:
        ua, ub = unit_of[a], unit_of[b]
        if ua != ub:
            sep_unit_pairs.add((ua, ub) if ua < ub else (ub, ua))

    for ua, ub in sorted(sep_unit_pairs):
        shared_tables = set(unit_tables[ua]) & set(unit_tables[ub])
        for tid in shared_tables:
            model.add(x[(ua, tid)] + x[(ub, tid)] <= 1)

    # Optional symmetry breaking on interchangeable tables
    if opts.use_symmetry_breaking:
        for group in index.interchangeable_table_groups:
            for k in range(len(group) - 1):
                t_a, t_b = group[k], group[k + 1]
                occ_a = sum(len(units[uid]) * var for uid, var in table_unit_vars.get(t_a, []))
                occ_b = sum(len(units[uid]) * var for uid, var in table_unit_vars.get(t_b, []))
                model.add(occ_a >= occ_b)

    # --- Objective Function ---
    objective_terms: list[cp_model.LinearExpr] = []

    # 1. Partial-plan assignment reward + guest-table affinity + disruption minimization
    for (uid, tid), var in x.items():
        table = index.table_map[tid]
        members = units[uid]
        coeff = 0
        if problem.allow_partial:
            coeff += PARTIAL_ASSIGN_REWARD * len(members)
        for gid in members:
            guest = index.guest_map[gid]
            coeff += guest_table_affinity_score(guest, table, problem.weights)
            if problem.previous_assignments.get(gid) == tid:
                coeff += problem.weights.disruption_minimization
        if coeff != 0:
            objective_terms.append(coeff * var)

    # 2. Compact O(|F|*|T|) family cohesion: penalize splitting a family across multiple tables
    if problem.weights.family_cohesion > 0:
        fam_units = _collect_family_units(index, unit_of)
        # Scale split penalty per family so every family has balanced importance
        split_penalty = problem.weights.family_cohesion * 2
        for fid, fam_uids in fam_units.items():
            # Group table variables belonging to this family
            fam_by_table: dict[str, list[cp_model.IntVar]] = defaultdict(list)
            for uid in fam_uids:
                for tid in unit_tables[uid]:
                    fam_by_table[tid].append(x[(uid, tid)])
            used_tables: list[cp_model.IntVar] = []
            for tid, fvars in fam_by_table.items():
                if len(fvars) == 1:
                    used_tables.append(fvars[0])
                    continue
                fam_at_t = model.new_bool_var(f"fam_{fid}_{tid}")
                # Tight convex-hull linearization (no big-M LP gap): fam_at_t >= each member
                for fv in fvars:
                    model.add(fv <= fam_at_t)
                model.add(fam_at_t <= sum(fvars))
                used_tables.append(fam_at_t)
            if used_tables:
                # Reward keeping family consolidated: max(0, len(fam_uids) - len(used_tables)) saves splits
                objective_terms.append(split_penalty * (len(fam_uids) - sum(used_tables)))

    # 3. Pairwise friend cohesion with tight <= 1 bound across shared tables
    friend_pair_weights = _collect_friend_unit_pairs(index, unit_of)
    for (ua, ub), weight in friend_pair_weights.items():
        if weight <= 0:
            continue
        shared = set(unit_tables[ua]) & set(unit_tables[ub])
        if not shared:
            continue
        co_vars: list[cp_model.IntVar] = []
        for tid in shared:
            co_var = model.new_bool_var(f"co_{ua}_{ub}_{tid}")
            model.add(co_var <= x[(ua, tid)])
            model.add(co_var <= x[(ub, tid)])
            co_vars.append(co_var)
        model.add(sum(co_vars) <= 1)
        objective_terms.append(weight * sum(co_vars))

    # 3. Balanced occupancy (soft deviation penalty from mean occupancy)
    if problem.weights.balanced_occupancy > 0 and index.available_tables:
        avg_occ = max(1, round(len(confirmed) / len(index.available_tables)))
        bal_pen = max(1, round(problem.weights.balanced_occupancy / 10))
        for table in index.available_tables:
            entries = table_unit_vars.get(table.table_id, [])
            if not entries:
                continue
            occ_expr = sum(len(units[uid]) * var for uid, var in entries)
            dev = model.new_int_var(0, table.capacity, f"dev_{table.table_id}")
            model.add(dev >= occ_expr - avg_occ)
            model.add(dev >= avg_occ - occ_expr)
            objective_terms.append(-bal_pen * dev)

    if objective_terms:
        model.maximize(sum(objective_terms))

    # --- Warm-Start Hints ---
    if opts.use_greedy_hint:
        hint_source: dict[str, str] = {}
        if problem.previous_assignments:
            hint_source = dict(problem.previous_assignments)
        else:
            greedy_assign, _ = solve_greedy_baseline(problem, index=index)
            hint_source = greedy_assign

        for uid, members in enumerate(units):
            rep_tid = hint_source.get(members[0])
            if rep_tid and (uid, rep_tid) in x:
                if all(hint_source.get(gid) == rep_tid for gid in members):
                    model.add_hint(x[(uid, rep_tid)], 1)

    # --- Solve ---
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = float(problem.time_limit_seconds)
    solver.parameters.num_search_workers = opts.num_workers

    raw_status = solver.solve(model)
    status = _map_ortools_status(raw_status)
    elapsed_ms = int((time.perf_counter_ns() - start_ns) / 1_000_000)

    assignments: dict[str, str] = {}
    unassigned: dict[str, str] = {}
    obj_val: float | None = None
    obj_bound: float | None = None

    if status in (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE):
        obj_val = float(solver.objective_value)
        obj_bound = float(solver.best_objective_bound)
        for uid, cand_tables in unit_tables.items():
            chosen_tid: str | None = None
            for tid in cand_tables:
                if solver.value(x[(uid, tid)]) == 1:
                    chosen_tid = tid
                    break
            if chosen_tid is not None:
                for gid in units[uid]:
                    assignments[gid] = chosen_tid
            else:
                for gid in units[uid]:
                    unassigned[gid] = "Left unassigned in partial-plan mode due to capacity or hard constraints."

        verification = verify_solution(problem, assignments, allow_partial=problem.allow_partial)
        return SeatingPlan(
            plan_version=opts.plan_version,
            base_event_version=problem.event_version,
            mode=PlanMode.PARTIAL if problem.allow_partial else opts.mode,
            solver_status=status,
            satisfaction_score=verification.satisfaction_score,
            mandatory_violations=len(verification.violations),
            objective_value=obj_val,
            objective_bound=obj_bound,
            execution_ms=elapsed_ms,
            assignments=assignments,
            unassigned_guests=unassigned,
            disruption_metrics=compute_disruption_metrics(
                problem.previous_assignments, assignments
            ),
            diagnostics=verification.violations,
        )

    # Non-solution status (INFEASIBLE, UNKNOWN timeout, or MODEL_INVALID)
    diag = (
        ["Solver timed out before finding a feasible solution (increase time_limit_seconds to retry)."]
        if status == SolverStatus.UNKNOWN
        else ["No arrangement satisfies all mandatory constraints simultaneously."]
    )
    return SeatingPlan(
        plan_version=opts.plan_version,
        base_event_version=problem.event_version,
        mode=PlanMode.PARTIAL if problem.allow_partial else opts.mode,
        solver_status=status,
        satisfaction_score=0.0,
        mandatory_violations=0,
        execution_ms=elapsed_ms,
        diagnostics=diag,
    )
