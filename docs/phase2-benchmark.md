# Phase 2 incremental seating benchmark

All 33 feasible Phase 2 trials returned complete, independently verified seating plans in under one second. The slowest took 783 ms. Both implementations detected the infeasible 400-guest outage in all three trials.

## Results

Each row gives medians for three runs per version. Moves count previously seated guests who changed tables. Arrivals and cancellations are excluded. Satisfaction uses the independent verifier on the updated guest list.

| Guests | Change | Original ms | Phase 2 ms | Speedup | Moves before / after | Satisfaction before / after |
|---:|---|---:|---:|---:|---:|---:|
|400|Unchanged|62.91|6.38|9.9x|0 / 0|75.45 / 75.45|
|400|Two cancellations|50.11|6.11|8.2x|0 / 0|75.74 / 75.74|
|400|One arrival|6397.96|41.54|154.0x|1 / 1|75.48 / 75.48|
|400|Five arrivals and two cancellations|17247.83|61.30|281.4x|3 / 3|75.17 / 75.17|
|400|Capacity and warmth change|18071.28|77.21|234.0x|10 / 10|74.82 / 75.01|
|400|Table outage|12582.77|2.53|Infeasibility check|N/A|N/A|
|800|Unchanged|183.59|21.52|8.5x|0 / 0|71.64 / 71.64|
|800|Two cancellations|193.47|23.13|8.4x|0 / 0|71.67 / 71.67|
|800|One arrival|179.99|33.44|5.4x|0 / 0|71.65 / 71.65|
|800|Five arrivals and two cancellations|9799.63|143.77|68.2x|31 / 1|69.02 / 71.36|
|800|Capacity and warmth change|9705.20|153.74|63.1x|34 / 8|69.17 / 71.28|
|800|Table outage|22441.03|776.76|28.9x|163 / 18|60.22 / 70.93|

Closing T-30 leaves 390 general seats at the smaller event. Only five guests are eligible for VIP-only tables given the other constraints, so at least 395 need general seats. The early check reports this shortage. In the [raw CSV](phase2-results.csv) the verifier flags missing assignments for empty infeasible results. Those rows have no satisfaction or movement score.

## Method and reproduction

The baseline uses the original incremental module at eb9871d6aa5608cd37b68e06a3de0c50e0d96941 with the Phase 1 engine. Both strategies share the same verified [400](phase2-seed-400.json) and [800](phase2-seed-800.json) starting assignments. Each scenario starts from a fresh copy. Capacity changes reduce T-30 to five seats and require warmth for guest 50. The five arrivals share a family preference.

Local Windows, Python 3.12.10, OR-Tools 9.12.4544, four workers. The timer surrounds solve_incremental, including internal verification. Snapshot preparation, independent benchmark checks, API, persistence and UI time are excluded. Both versions receive a 10-second setting. The original starts separate timers for each tier and diagnostics. Phase 2 shares a soft deadline across tiers. Model setup and final checks can overrun it. Measurements are local samples with variable system load and parallel search. The original batch ran first, with some development and test activity on the same machine. The comparison script alternates order by default.

    python tests/benchmarks/compare_phase2.py --runs 3 --seconds 10

To run separately, use --version original or --version phase2 and specify distinct --output CSV paths. The baseline commit must be present in the local Git history.

## Repair strategy

- Reuse one compatibility index for each request. Verify unchanged and cancellation-only plans directly. For a single arrival rank legal spare seats using affinity, family, friendship and occupancy preferences.
- With several changes, restrict CP-SAT to affected groups and available seats. If necessary allow other eligible guests to move into spare capacity, prioritizing reserved seats. Check solutions against the original constraints.
- Fall back to full search for longer chains and partial plans. Restricted repairs report FEASIBLE without a global optimality certificate. Results on other layouts may take longer or move more guests.
- The results page compares a verified candidate with the accepted plan before acceptance. Incremental job polling starts at 200 ms and backs off to 900 ms. Changes invalidate the relevant cached resources.
