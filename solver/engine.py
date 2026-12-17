"""Core Google OR-Tools CP-SAT seating optimization engine.

Kept strictly independent of AWS SDKs so it can be unit-tested and benchmarked locally.
"""

from __future__ import annotations

import time
from collections import defaultdict
from dataclasses import dataclass

from ortools.sat.python import cp_model

from solver.diagnostics.conflict_analyzer import analyze_infeasibility_with_assumptions
from solver.diagnostics.feasibility import run_preliminary_feasibility_checks
from solver.diagnostics.verifier import (
    compute_disruption_metrics,
    verify_solution,
)
from solver.local_search import refine
from solver.models import (
    PlanMode,
    SeatingPlan,
    SolverProblem,
    SolverStatus,
)
from solver.objectives.weights import guest_table_affinity_score
from solver.preprocessing.compatibility import CompatibilityIndex, build_compatibility_index
from solver.preprocessing.greedy_baseline import solve_greedy_baseline

ENGINE_VERSION = "0.5.0"

PARTIAL_ASSIGN_REWARD = 100_000


@dataclass
class SolveOptions:
    plan_version: int = 1
    mode: PlanMode = PlanMode.INITIAL
    use_greedy_hint: bool = True
    use_symmetry_breaking: bool = False
    num_workers: int = 4
    stability_multiplier: int = 4
    use_hybrid: bool = True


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
    *,
    _index: CompatibilityIndex | None = None,
    _deadline: float | None = None,
    _restricted: bool = False,
) -> SeatingPlan:
    """Solve the seating problem using Google OR-Tools CP-SAT and independently verify output."""
    opts = options or SolveOptions()
    start_ns = time.perf_counter_ns()

    index = _index or build_compatibility_index(problem)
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

    # Preliminary feasibility checks (never relaxes mandatory constraints automatically)
    feasibility = run_preliminary_feasibility_checks(problem, index=index)
    if not feasibility.is_feasible:
        elapsed_ms = int((time.perf_counter_ns() - start_ns) / 1_000_000)
        return SeatingPlan(
            plan_version=opts.plan_version,
            base_event_version=problem.event_version,
            mode=PlanMode.PARTIAL if problem.allow_partial else opts.mode,
            solver_status=SolverStatus.INFEASIBLE,
            satisfaction_score=0.0,
            mandatory_violations=0,
            execution_ms=elapsed_ms,
            diagnostics=feasibility.reasons,
            suggested_resolutions=feasibility.suggestions,
        )

    units, unit_of = _build_units(index)
    fam_units = _collect_family_units(index, unit_of) if problem.weights.family_cohesion else {}
    friend_pair_weights = _collect_friend_unit_pairs(index, unit_of)
    greedy = {}
    incumbent = None
    neighborhood = None
    deadline = start_ns / 1e9 + problem.time_limit_seconds
    if opts.use_greedy_hint:
        greedy, _ = solve_greedy_baseline(problem, index=index)
    if (opts.use_hybrid and not opts.use_symmetry_breaking and opts.mode == PlanMode.INITIAL
            and not problem.allow_partial and not problem.previous_assignments
            and len(greedy) == len(confirmed)):
        check = verify_solution(problem, greedy, allow_partial=False)
        if check.is_valid:
            candidate, value, original, upper, selected = refine(
                problem, index, units, unit_of, fam_units, friend_pair_weights, greedy,
                min(deadline, time.perf_counter() + min(0.65, problem.time_limit_seconds * 0.25)),
            )
            verified = verify_solution(problem, candidate, allow_partial=False)
            if verified.is_valid and verified.satisfaction_score >= check.satisfaction_score:
                greedy, check = candidate, verified
            else:
                value = original
            incumbent = SeatingPlan(
                plan_version=opts.plan_version, base_event_version=problem.event_version,
                mode=opts.mode, solver_status=SolverStatus.FEASIBLE, assignments=greedy,
                satisfaction_score=check.satisfaction_score, mandatory_violations=0,
                objective_value=value, objective_bound=upper, execution_ms=0,
                disruption_metrics=compute_disruption_metrics({}, greedy),
            )
            if len(confirmed) > 100 and len(selected) < len(index.available_tables):
                neighborhood = selected

    def best_known() -> SeatingPlan:
        assert incumbent is not None
        incumbent.execution_ms = int((time.perf_counter_ns() - start_ns) / 1_000_000)
        return incumbent

    if incumbent and time.perf_counter() >= deadline:
        return best_known()

    model = cp_model.CpModel()

    # Decision variables x[unit_id, table_id] only for compatible domains
    x: dict[tuple[int, str], cp_model.IntVar] = {}
    unit_tables: dict[int, list[str]] = {}
    table_unit_vars: dict[str, list[tuple[int, cp_model.IntVar]]] = defaultdict(list)

    for uid, members in enumerate(units):
        rep = members[0]
        cand_tables = index.compatible_tables[rep]
        if neighborhood is not None:
            current = greedy[rep]
            cand_tables = ([t for t in cand_tables if t in neighborhood]
                           if current in neighborhood else [current])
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
        model.add(
            cp_model.LinearExpr.weighted_sum(
                [var for _, var in entries],
                [len(units[uid]) for uid, _ in entries],
            )
            <= table.capacity
        )

        wc_vars: list[cp_model.IntVar] = []
        wc_weights: list[int] = []
        for uid, var in entries:
            wc_cnt = sum(1 for gid in units[uid] if index.guest_map[gid].requires_wheelchair)
            if wc_cnt > 0:
                wc_vars.append(var)
                wc_weights.append(wc_cnt)
        if wc_vars:
            model.add(cp_model.LinearExpr.weighted_sum(wc_vars, wc_weights) <= table.wheelchair_capacity)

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

    # --- Objective Function (flat LinearExpr.weighted_sum for fast C++ construction) ---
    obj_vars: list[cp_model.IntVar] = []
    obj_coeffs: list[int] = []

    # 1. Partial-plan assignment reward + guest-table affinity + disruption minimization
    keep_mult = opts.stability_multiplier if opts.mode == PlanMode.INCREMENTAL else 1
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
                coeff += problem.weights.disruption_minimization * keep_mult
        if coeff != 0:
            obj_vars.append(var)
            obj_coeffs.append(coeff)

    # 2. Compact O(|F|*|T|) family cohesion: penalize splitting a family across multiple tables
    if problem.weights.family_cohesion > 0:
        split_penalty = problem.weights.family_cohesion * 2
        for fid, fam_uids in fam_units.items():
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
                for fv in fvars:
                    model.add(fv <= fam_at_t)
                model.add(fam_at_t <= cp_model.LinearExpr.sum(fvars))
                used_tables.append(fam_at_t)
            for ut in used_tables:
                obj_vars.append(ut)
                obj_coeffs.append(-split_penalty)

    # 3. Pairwise friend cohesion with tight <= 1 bound across shared tables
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
            obj_vars.append(co_var)
            obj_coeffs.append(weight)
        model.add(cp_model.LinearExpr.sum(co_vars) <= 1)

    # 4. Balanced occupancy (soft deviation penalty from mean occupancy)
    if problem.weights.balanced_occupancy > 0 and index.available_tables:
        avg_occ = max(1, round(len(confirmed) / len(index.available_tables)))
        bal_pen = max(1, round(problem.weights.balanced_occupancy / 10))
        for table in index.available_tables:
            entries = table_unit_vars.get(table.table_id, [])
            if not entries:
                continue
            occ_expr = cp_model.LinearExpr.weighted_sum(
                [var for _, var in entries],
                [len(units[uid]) for uid, _ in entries],
            )
            dev = model.new_int_var(0, max(table.capacity, avg_occ), f"dev_{table.table_id}")
            model.add(dev >= occ_expr - avg_occ)
            model.add(dev >= avg_occ - occ_expr)
            obj_vars.append(dev)
            obj_coeffs.append(-bal_pen)

    if obj_vars:
        model.maximize(cp_model.LinearExpr.weighted_sum(obj_vars, obj_coeffs))

    # --- Warm-Start Hints ---
    if opts.use_greedy_hint:
        hint_source = {**greedy, **problem.previous_assignments}

        for uid, members in enumerate(units):
            rep_tid = hint_source.get(members[0])
            if rep_tid and (uid, rep_tid) in x:
                if all(hint_source.get(gid) == rep_tid for gid in members):
                    model.add_hint(x[(uid, rep_tid)], 1)

    # --- Solve ---
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = float(problem.time_limit_seconds)
    if incumbent:
        remaining = deadline - time.perf_counter()
        if remaining <= 0:
            return best_known()
        # Larger events only reopen a small subset of tables.
        budget = 0.8 if neighborhood is not None else min(4.0, 0.5 + len(confirmed) / 30)
        solver.parameters.max_time_in_seconds = min(remaining, budget)
    if _deadline is not None:
        solver.parameters.max_time_in_seconds = max(
            0.0, min(solver.parameters.max_time_in_seconds, _deadline - time.perf_counter())
        )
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
                    if not cand_tables:
                        reasons_for_guest = index.rejection_reasons.get(gid, [])
                        unassigned[gid] = (
                            reasons_for_guest[0]
                            if reasons_for_guest
                            else "No compatible table satisfies mandatory rules."
                        )
                    else:
                        unassigned[gid] = (
                            "Left unassigned in partial-plan mode because compatible tables reached capacity or separation limits."
                        )

        verification = verify_solution(problem, assignments, allow_partial=problem.allow_partial)
        if incumbent:
            if (status == SolverStatus.FEASIBLE and verification.is_valid
                    and time.perf_counter() < deadline):
                # CP can unlock family moves that the greedy seed could not make.
                polished, score, _, _, _ = refine(
                    problem, index, units, unit_of, fam_units,
                    friend_pair_weights, assignments, min(deadline, time.perf_counter() + 0.15),
                )
                final = verify_solution(problem, polished, allow_partial=False)
                if (final.is_valid and score >= incumbent.objective_value
                        and final.satisfaction_score >= max(verification.satisfaction_score,
                                                            incumbent.satisfaction_score)):
                    incumbent.assignments = polished
                    incumbent.objective_value = score
                    incumbent.satisfaction_score = final.satisfaction_score
                    incumbent.disruption_metrics = compute_disruption_metrics({}, polished)
                    return best_known()
            if neighborhood is not None:
                # Restricted bounds and optimality certificates are local only.
                status = SolverStatus.FEASIBLE
                obj_bound = incumbent.objective_bound
                if problem.weights.balanced_occupancy > 0:
                    # Empty tables excluded by domain restriction still cost deviation.
                    active = {t for group in units for t in index.compatible_tables[group[0]]}
                    obj_val -= len(active - table_unit_vars.keys()) * avg_occ * bal_pen
            if (not verification.is_valid or obj_val < incumbent.objective_value
                    or verification.satisfaction_score < incumbent.satisfaction_score):
                return best_known()
        return SeatingPlan(
            plan_version=opts.plan_version,
            base_event_version=problem.event_version,
            mode=PlanMode.PARTIAL if problem.allow_partial else opts.mode,
            solver_status=status,
            satisfaction_score=verification.satisfaction_score,
            mandatory_violations=len(verification.violations),
            objective_value=obj_val,
            objective_bound=obj_bound,
            execution_ms=int((time.perf_counter_ns() - start_ns) / 1_000_000),
            assignments=assignments,
            unassigned_guests=unassigned,
            disruption_metrics=compute_disruption_metrics(
                problem.previous_assignments, assignments
            ),
            diagnostics=verification.violations,
        )

    if incumbent and status == SolverStatus.UNKNOWN:
        return best_known()

    # Non-solution status (INFEASIBLE, UNKNOWN timeout, or MODEL_INVALID)
    if status == SolverStatus.UNKNOWN:
        diag = [
            "Solver reached its time limit before finding a feasible solution (a timeout is not proof of infeasibility)."
        ]
        suggestions = ["Increase solver time_limit_seconds and retry."]
    elif status == SolverStatus.INFEASIBLE and _restricted:
        # A restricted repair failure is internal, not evidence of global infeasibility.
        diag, suggestions = [], []
    elif status == SolverStatus.INFEASIBLE:
        budget = 3.0 if _deadline is None else max(0.0, min(3.0, _deadline - time.perf_counter()))
        conflict = analyze_infeasibility_with_assumptions(problem, index=index, time_limit_seconds=budget)
        diag = conflict.explanations
        suggestions = conflict.suggestions
    else:
        diag = [f"Solver returned status '{status.value}'."]
        suggestions = ["Inspect input constraints for invalid model definitions."]

    return SeatingPlan(
        plan_version=opts.plan_version,
        base_event_version=problem.event_version,
        mode=PlanMode.PARTIAL if problem.allow_partial else opts.mode,
        solver_status=status,
        satisfaction_score=0.0,
        mandatory_violations=0,
        execution_ms=elapsed_ms,
        diagnostics=diag,
        suggested_resolutions=suggestions,
    )
