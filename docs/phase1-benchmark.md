# Phase 1 solver benchmark

Median of three local runs per synthetic dataset, four CP-SAT workers, Python 3.12.10 and OR-Tools 9.12.4544 on Windows. Both versions received an 8-second setting. Timing covers the entire solve call, including preprocessing and verification. The original applies its limit only to CP-SAT. The hybrid can finish earlier. This measures the default strategies at the same configured limit, not equal CPU time.

| Guests | Original ms | Hybrid ms | Original satisfaction | Hybrid satisfaction | Original objective | Hybrid objective |
|---:|---:|---:|---:|---:|---:|---:|
| 25 | 27.36 | 29.13 | 85.50 | 85.50 | 444 | 444 |
| 50 | 1071.44 | 398.02 | 82.28 | 82.28 | 924 | 924 |
| 100 | 8057.80 | 4001.94 | 76.31 | 76.07 | 1198 | 1228 |
| 200 | 8200.27 | 1194.21 | 72.73 | 76.72 | 1726 | 2890 |
| 400 | 8771.33 | 1735.34 | 69.46 | 75.45 | 1137 | 5050 |
| 800 | 10526.45 | 1808.88 | No plan | 71.78 | N/A | 4059 |

All 18 hybrid plans seated every confirmed guest and passed independent verification. All three original 800-guest runs returned UNKNOWN. In the [raw data](phase1-results.csv), verification of those empty results reports missing assignments. All other original plans passed. Only the 25- and 50-guest cases proved optimal in both strategies. Satisfaction uses family pairs while the solver penalizes the number of tables each family occupies, so objective gains can coincide with lower satisfaction. Results depend on machine load and parallel search.

## Reproduce from repository root

Run the two commands sequentially. The baseline loads solver/engine.py from Git commit eb9871d6aa5608cd37b68e06a3de0c50e0d96941 and shares the unchanged model, preprocessing and verifier. Keep that commit available locally.

    python tests/benchmarks/compare_phase1.py baseline --runs 3 --seconds 8
    python tests/benchmarks/compare_phase1.py hybrid --runs 3 --seconds 8

## Behavior

For complete verified initial seeds, local search moves and exchanges mandatory groups and family fragments. Above 100 guests, CP-SAT reopens up to eight tables with unresolved preferences when this reduces the search space. A restricted optimum is only reported as feasible. The global upper bound in this case ignores capacity, separation and occupancy penalties and assumes every family can use one table. The solver retains the verified incumbent on timeout or a regression in objective or satisfaction.

Partial plans, previous assignments, incremental mode, symmetry breaking, disabled hints and incomplete seeds bypass hybrid refinement. Use SolveOptions(use_hybrid=False) to request full search. Limits are soft because model preparation, verification and individual search steps can run past the deadline.
