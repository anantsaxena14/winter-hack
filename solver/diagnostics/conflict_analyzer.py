"""CP-SAT assumption-based conflict localization for subtle combinatorial infeasibility."""

from __future__ import annotations

from dataclasses import dataclass, field

from ortools.sat.python import cp_model

from solver.models import SolverProblem
from solver.preprocessing.compatibility import CompatibilityIndex, build_compatibility_index


@dataclass
class ConflictDiagnosis:
    explanations: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    conflicting_assumption_labels: list[str] = field(default_factory=list)


def analyze_infeasibility_with_assumptions(
    problem: SolverProblem,
    index: CompatibilityIndex | None = None,
    time_limit_seconds: float = 3.0,
) -> ConflictDiagnosis:
    """Use CP-SAT assumption literals to identify a sufficient conflicting constraint subset.

    Note: OR-Tools `sufficient_assumptions_for_infeasibility()` returns a sufficient conflict
    subset rather than guaranteeing the smallest possible (minimal) conflict set.
    """
    idx = index or build_compatibility_index(problem)
    confirmed = idx.confirmed_guests
    tables = idx.available_tables

    if not confirmed or not tables:
        return ConflictDiagnosis(
            explanations=["No confirmed guests or available tables to analyze."],
            suggestions=["Ensure at least one available table exists for confirmed guests."],
        )

    model = cp_model.CpModel()
    assumption_labels: dict[int, tuple[str, str]] = {}
    assumptions: list[cp_model.IntVar] = []

    def _new_assumption(tag: str, suggestion: str) -> cp_model.IntVar:
        lit = model.new_bool_var(f"assume_{len(assumptions)}")
        assumptions.append(lit)
        assumption_labels[lit.index] = (tag, suggestion)
        return lit

    # Base variables x[g, t] for all (confirmed guest, available table) so relaxed rules can be guarded
    x: dict[tuple[str, str], cp_model.IntVar] = {}
    for g in confirmed:
        for t in tables:
            x[(g.guest_id, t.table_id)] = model.new_bool_var(f"diag_{g.guest_id}_{t.table_id}")

    # Core structural axioms (always enforced): each guest seated once, table capacity respected
    for g in confirmed:
        model.add(sum(x[(g.guest_id, t.table_id)] for t in tables) == 1)
    for t in tables:
        model.add(sum(x[(g.guest_id, t.table_id)] for g in confirmed) <= t.capacity)

    # Guarded wheelchair & accessibility
    for t in tables:
        wc_guests = [g for g in confirmed if g.requires_wheelchair]
        if wc_guests:
            lit = _new_assumption(
                f"Wheelchair capacity/access at '{t.name}' ({t.wheelchair_capacity} slots)",
                f"Increase wheelchair capacity at '{t.name}' or redistribute wheelchair guests.",
            )
            model.add(
                sum(x[(g.guest_id, t.table_id)] for g in wc_guests) <= t.wheelchair_capacity
            ).only_enforce_if(lit)

    # Guarded mandatory warmth
    for g in confirmed:
        if g.mandatory_warmth:
            cold_tables = [t for t in tables if t.warmth_rating < idx.min_mandatory_warmth]
            if cold_tables:
                lit = _new_assumption(
                    f"Mandatory warmth (>={idx.min_mandatory_warmth}) for '{g.name}' ({g.guest_id})",
                    f"Convert mandatory warmth on '{g.name}' to a soft preference or add heated tables.",
                )
                for ct in cold_tables:
                    model.add(x[(g.guest_id, ct.table_id)] == 0).only_enforce_if(lit)

    # Guarded VIP-only restrictions
    for t in tables:
        if t.is_vip_only:
            non_vips = [g for g in confirmed if not g.is_vip]
            if non_vips:
                lit = _new_assumption(
                    f"VIP-only restriction on '{t.name}'",
                    f"Remove the VIP-only restriction on '{t.name}' or add general tables.",
                )
                for g in non_vips:
                    model.add(x[(g.guest_id, t.table_id)] == 0).only_enforce_if(lit)

    # Guarded locked seats
    for g in confirmed:
        if g.is_locked and g.assigned_table_id and g.assigned_table_id in idx.table_map:
            lit = _new_assumption(
                f"Locked assignment of '{g.name}' ({g.guest_id}) to '{g.assigned_table_id}'",
                f"Unlock '{g.name}' ({g.guest_id}) so the solver can relocate them.",
            )
            model.add(x[(g.guest_id, g.assigned_table_id)] == 1).only_enforce_if(lit)

    # Guarded mandatory together-components
    for comp_idx, comp in enumerate(idx.graph.together_components):
        lit = _new_assumption(
            f"Mandatory together group #{comp_idx + 1} ({len(comp)} guests: {', '.join(comp[:4])})",
            f"Split mandatory group #{comp_idx + 1} or add a larger table.",
        )
        rep = comp[0]
        for member in comp[1:]:
            for t in tables:
                model.add(x[(member, t.table_id)] == x[(rep, t.table_id)]).only_enforce_if(lit)

    # Guarded separation pairs
    for a, b in sorted(idx.graph.must_separate_pairs):
        lit = _new_assumption(
            f"Mandatory separation between '{a}' and '{b}'",
            f"Review separation constraint between '{a}' and '{b}' or add another table.",
        )
        for t in tables:
            model.add(x[(a, t.table_id)] + x[(b, t.table_id)] <= 1).only_enforce_if(lit)

    model.add_assumptions(assumptions)
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_seconds
    status = solver.solve(model)

    if status == cp_model.INFEASIBLE:
        bad_indices = solver.sufficient_assumptions_for_infeasibility()
        labels: list[str] = []
        suggestions: list[str] = []
        for idx_val in bad_indices:
            if idx_val in assumption_labels:
                tag, sug = assumption_labels[idx_val]
                labels.append(tag)
                suggestions.append(sug)

        if labels:
            explanations = [
                "No arrangement satisfies all constraints simultaneously. A sufficient conflicting subset of rules includes: "
                + "; ".join(labels)
                + ".",
                "Note: this identifies a sufficient conflicting subset (not necessarily the smallest possible conflict set).",
            ]
            suggestions.append("Or add another table to relieve packing contention.")
            return ConflictDiagnosis(
                explanations=explanations,
                suggestions=list(dict.fromkeys(suggestions)),
                conflicting_assumption_labels=labels,
            )

    return ConflictDiagnosis(
        explanations=[
            "No arrangement satisfies all mandatory constraints under current table capacities and packing restrictions."
        ],
        suggestions=[
            "Add another table, unlock selected assignments, or split large mandatory groups."
        ],
    )
