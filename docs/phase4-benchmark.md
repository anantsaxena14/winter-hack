# Optimization Phase 4

Against commit 3c76019, median incremental workflow time fell 11.1% at 400 confirmed guests and 11.0% at 800. Most planner gains came from avoiding redundant reads, returning compact guest responses and arranging the grid in one request. The solver algorithm and constraints stayed unchanged.

## Local results

Median wall time in milliseconds. Each workflow includes launch through verification and storage. Component medians need not sum to the workflow median.

| Operation | 400 before | 400 after | 800 before | 800 after |
|---|---:|---:|---:|---:|
| Initial workflow | 1977.520 | 1944.458 | 2471.901 | 2374.418 |
| Late-family workflow | 314.390 | 279.492 | 663.013 | 589.870 |
| Launch finalized job | 24.326 | 13.517 | 40.384 | 24.417 |
| Dashboard without a finalized plan | 11.406 | 5.375 | 22.074 | 10.398 |
| Finalized dashboard | 12.876 | 12.306 | 24.123 | 21.248 |
| Guest PATCH with full response | 8.915 | 5.108 | 16.907 | 10.475 |
| Guest PATCH used by planner | 9.487 | 0.776 | 19.013 | 0.774 |
| Guest PATCH and readiness refresh | 14.167 | 5.372 | 28.179 | 11.863 |
| Table PATCH | 2.645 | 0.777 | 4.535 | 0.699 |
| Arrange all tables | 110.917 | 3.947 | 417.981 | 7.808 |
| CSV import | 14.688 | 12.103 | 28.145 | 23.875 |
| CSV export | 8.800 | 2.931 | 14.645 | 6.355 |
| Seating fingerprint | 4.141 | 3.843 | 9.704 | 8.509 |
| Readiness on original fixture | 0.678 | 0.420 | 1.422 | 0.882 |
| Readiness with mixed emails | 2.146 | 1.576 | 5.078 | 3.390 |
| Serialize guest records | 7.169 | 5.255 | 15.415 | 10.932 |
| Deserialize guest records | 8.829 | 6.483 | 16.607 | 13.728 |
| Restore inline snapshot | 4.120 | 3.699 | 8.500 | 7.300 |
| Incremental validation | 5.208 | 4.643 | 7.166 | 8.591 |
| Incremental solver step | 236.008 | 234.994 | 534.505 | 498.998 |
| Incremental verification and storage | 23.453 | 25.467 | 60.633 | 58.499 |
| Solver-reported incremental duration | 231.000 | 228.000 | 501.000 | 488.000 |

The first incremental attempt per process had medians of 282.43 to 291.21 ms at 400 and 694.13 to 580.64 ms at 800. Repeated runs favored Phase 4 overall, though 400 verification and storage and 800 validation slowed down. Garbage collection and solver variation affect these measurements. Small differences in initial solve times are inconclusive. The [exploratory run](phase4-first-pass.csv) used a different repetition schedule and earlier code and is excluded from the table.

## Correctness

All 120 plans passed independent verification with full assignment and zero violations. Median initial satisfaction went from 75.76 to 76.74 at 400 and 68.95 to 68.99 at 800. With two cancellations and five late additions to the same accepted seed, both versions seated 403 and 803 guests respectively. Median incremental satisfaction stayed at 75.17 and 71.36, with 3 and 1 moved guests respectively.

## Reproduction

Run from the repository root with the project dependencies installed. This replaces [the final CSV](phase4-results.csv).

    .venvScriptspython.exe tests/benchmarks/compare_phase4.py --runs 5

The harness alternates the archived baseline and working tree in fresh offline processes for five pairs. Each version runs five initial and 25 incremental workflows per dataset with a 10-second solver setting. It uses the real Pydantic models and OR-Tools solver on the synthetic winter_wedding_400 and wedding_800 fixtures. The extra verification after each workflow is outside the timer.

API timings cover local handlers with mocked identity and in-memory storage. Snapshot restoration uses an inline DynamoDB-style response. No browser rendering, AWS latency, cloud costs or deployment are included. Planner PATCH opts out of readiness when the UI refreshes it separately. The combined row includes that refresh and excludes other UI requests.

## Integration notes

Selected CSV, readiness, fingerprint and serialization changes preserve public enum access, Decimal handling and spreadsheet formula protection. Additional changes reuse optimization inputs, streamline JSON snapshots and limit dashboard plan reads. Existing callers retain full guest responses by default.

The planner needs the updated API for bulk arrangement. Version-guarded DynamoDB edits fit 99 changes plus an event update per transaction. Larger operations can partially apply if a later transaction fails. Both benchmark grids (42 and 84 tables) fit in one transaction.
