"""Benchmark comparing Full vs. Incremental reoptimization on 400-guest winter wedding."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from solver.engine import SolveOptions, solve_seating
from solver.incremental.reoptimizer import solve_incremental
from solver.models import Guest, PlanMode, RsvpStatus, SolverProblem


def main() -> None:
    raw = json.loads((ROOT / "datasets" / "synthetic" / "winter_wedding_400.json").read_text(encoding="utf-8"))
    base_prob = SolverProblem.model_validate(raw)
    base_prob.time_limit_seconds = 10.0

    # 1. Generate initial 400-guest plan
    initial_plan = solve_seating(base_prob, SolveOptions(plan_version=1, mode=PlanMode.INITIAL))

    # 2. Scenario A: Last-minute family of 5 confirms + 2 guests cancel
    scen_a = base_prob.model_copy(deep=True)
    scen_a.event_version = 2
    scen_a.previous_assignments = dict(initial_plan.assignments)
    scen_a.guests[10].rsvp_status = RsvpStatus.CANCELLED
    scen_a.guests[25].rsvp_status = RsvpStatus.CANCELLED
    for k in range(1, 6):
        scen_a.guests.append(
            Guest(
                guest_id=f"G-LATE-{k}",
                name=f"Late Sharma {k}",
                family_id="FAM-LATE",
                rsvp_status=RsvpStatus.CONFIRMED,
                preferred_zone="Warm Indoor Pavilion",
            )
        )

    full_a = solve_seating(scen_a, SolveOptions(plan_version=2, mode=PlanMode.FULL))
    inc_a = solve_incremental(scen_a, SolveOptions(plan_version=2, mode=PlanMode.INCREMENTAL))

    # 3. Scenario B: Table T-30 capacity reduced (10 -> 5) + 1 elder requires mandatory warmth
    scen_b = base_prob.model_copy(deep=True)
    scen_b.event_version = 3
    scen_b.previous_assignments = dict(initial_plan.assignments)
    for t in scen_b.tables:
        if t.table_id == "T-30":
            t.capacity = 5
    scen_b.guests[49].is_elderly = True
    scen_b.guests[49].mandatory_warmth = True

    full_b = solve_seating(scen_b, SolveOptions(plan_version=3, mode=PlanMode.FULL))
    inc_b = solve_incremental(scen_b, SolveOptions(plan_version=3, mode=PlanMode.INCREMENTAL))

    report = {
        "initial_400": {
            "status": initial_plan.solver_status.value,
            "ms": initial_plan.execution_ms,
            "assigned": len(initial_plan.assignments),
            "satisfaction": initial_plan.satisfaction_score,
            "violations": initial_plan.mandatory_violations,
        },
        "scenario_a_late_family_and_cancellations": {
            "full_reopt": {
                "status": full_a.solver_status.value,
                "ms": full_a.execution_ms,
                "assigned": len(full_a.assignments),
                "violations": full_a.mandatory_violations,
                "moved": full_a.disruption_metrics.moved_guests,
                "preserved_pct": full_a.disruption_metrics.preserved_pct,
                "satisfaction": full_a.satisfaction_score,
            },
            "incremental": {
                "tier": inc_a.reoptimization_tier,
                "status": inc_a.solver_status.value,
                "ms": inc_a.execution_ms,
                "assigned": len(inc_a.assignments),
                "violations": inc_a.mandatory_violations,
                "moved": inc_a.disruption_metrics.moved_guests,
                "preserved_pct": inc_a.disruption_metrics.preserved_pct,
                "satisfaction_before": inc_a.satisfaction_before,
                "satisfaction_after": inc_a.satisfaction_score,
            },
        },
        "scenario_b_table_outage_and_elder_warmth": {
            "full_reopt": {
                "status": full_b.solver_status.value,
                "ms": full_b.execution_ms,
                "assigned": len(full_b.assignments),
                "violations": full_b.mandatory_violations,
                "moved": full_b.disruption_metrics.moved_guests,
                "preserved_pct": full_b.disruption_metrics.preserved_pct,
                "satisfaction": full_b.satisfaction_score,
            },
            "incremental": {
                "tier": inc_b.reoptimization_tier,
                "status": inc_b.solver_status.value,
                "ms": inc_b.execution_ms,
                "assigned": len(inc_b.assignments),
                "violations": inc_b.mandatory_violations,
                "moved": inc_b.disruption_metrics.moved_guests,
                "preserved_pct": inc_b.disruption_metrics.preserved_pct,
                "satisfaction_before": inc_b.satisfaction_before,
                "satisfaction_after": inc_b.satisfaction_score,
            },
        },
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
