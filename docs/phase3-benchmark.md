# Phase 3 local benchmark and readiness review

Phase 3 changed the backend, browser application and infrastructure definitions. The comparison uses the same Phase 2 solver and the same accepted plans in both versions. All runs were local on Windows. No cloud resources were used or deployed.

## End-to-end local workflow

Elapsed time starts with the request to create a job and ends after the workflow has verified and persisted its result in memory. Medians of three independent runs with a 10-second solver setting. The late family scenario adds five confirmations and removes two.

| Event | Scenario | Before | After | Satisfaction before / after | Existing guests moved before / after |
|---|---|---:|---:|---:|---:|
| 400 | Initial | 1653.4 ms | 1622.7 ms | 75.45 / 75.45 | 0 / 0 |
| 400 | Late family | 118.9 ms | 99.3 ms | 75.17 / 75.17 | 3 / 3 |
| 800 | Initial | 1892.0 ms | 1887.2 ms | 71.64 / 71.58 | 0 / 0 |
| 800 | Late family | 231.8 ms | 224.4 ms | 71.36 / 71.36 | 1 / 1 |

All 24 plans passed a separate verifier. The small differences in initial plan time and 800-guest score are within the variation seen across parallel solver runs. The clearest gains are in data access and concurrent publication. [Original workflow runs](phase3-workflows-before.csv) and [Phase 3 workflow runs](phase3-workflows-after.csv).

## Data access and cancellation workflow

Times in milliseconds. API rows measure direct handler calls including JSON serialization. Guest pages contain 200 guests. Acceptance and workflow rows measure service calls. Medians use 15 samples for handler calls and five samples for each service operation. The cancellation scenario removes one guest from an accepted plan. Each acceptance uses a separate plan version with the same seating, so most guest records need no changes.

| Operation | 400 before | 400 after | 800 before | 800 after |
|---|---:|---:|---:|---:|
| Guest patch | 4.323 | 0.205 | 8.882 | 0.139 |
| Guest page | 4.764 | 2.321 | 8.906 | 2.846 |
| Event summary | 4.740 | 0.488 | 9.324 | 1.074 |
| Plan retrieval | 0.277 | 0.107 | 0.924 | 0.197 |
| Plan acceptance | 8.396 | 0.846 | 9.020 | 2.099 |
| Cancellation workflow | 38.043 | 15.065 | 76.473 | 54.543 |

Median combined API and workflow handler import in five fresh Python processes fell from 661.8 to 342.7 ms. This excludes interpreter startup. The production browser build split eight routes into lazy chunks. Entry JavaScript fell from 471.21 to 367.89 kB, or 141.92 to 114.86 kB gzipped. Additional chunks load on navigation. Guest search waits 150 ms and the rendered table uses 50-row pages. The planner memoizes table components. Guest edits update the cache immediately and reconcile with the server.

## Concurrent load

Each cell is a single synchronized batch of independent incremental jobs on one event, with a second cancellation. Times include all worker completions. The harness verifies the resulting plans. The timing and exact frequency of a baseline collision depend on thread scheduling.

| Guests | Workers | Before batch | After batch | Distinct versions before / after |
|---:|---:|---:|---:|---:|
| 400 | 10 | 396 ms | 199 ms | 10 / 10 |
| 400 | 50 | 1.80 s | 1.25 s | 50 / 50 |
| 800 | 10 | 927 ms | 809 ms | 10 / 10 |
| 800 | 50 | 5.16 s | 4.05 s | 49 / 50 |

A separate forced race holds writes until every worker reserves a version. The baseline allocated just one distinct number for 50 workers. Phase 3 allocated 50. In the same-key test, 50 of 50 Phase 3 requests returned the same job at both sizes. The baseline returned successfully for only two requests at each size in the recorded runs. Duplicate replay tests do not execute additional solvers. [Original samples](phase3-before.csv) and [Phase 3 samples](phase3-after.csv).

## Storage, cost and operations

The mocked plan writer emitted 401 or 801 item writes before and one plan item after. The plan already contains assignments. The job update, version counter, event check, snapshots, audit records and changed guest records are separate operations. The item counts cannot be converted directly into dollars or billed write units.

For a wedding with one initial and five late-family runs, local solver medians at the template's 1769 MB setting imply a compute proxy of about 3.52 GB-seconds for 400 guests and 4.85 GB-seconds for 800 guests. Formula: (initial solver seconds + 5 times incremental solver seconds) times 1769 / 1024. Multiply by a supplied regional compute rate for a solver-only estimate. This excludes initialization, serialization, other functions, retries, storage, requests, logs and data transfer. Actual AWS pricing and billed durations were not measured.

## Reproduce offline

Run from the repository root with the project virtual environment activated. The first command uses the saved baseline or reconstructs the unchanged baseline backend from Git commit eb9871d6aa5608cd37b68e06a3de0c50e0d96941 with the current Phase 2 solver. Keep the solver fixed between runs.

    python tests/benchmarks/compare_phase3.py --before
    python tests/benchmarks/compare_phase3.py
    python tests/benchmarks/phase3_workflows.py --before
    python tests/benchmarks/phase3_workflows.py
    python -m pytest -q
    npm --prefix frontend run build

## Readiness checklist

- Local checks completed for schema serialization, transaction request shapes, terminal job replay, stale publication, concurrency, handler imports, staged source layout, workflow targets, YAML syntax and browser production build.
- Before any future rollout, drain old jobs and confirm external consumers do not depend on the historical ASSIGN index. New jobs use a direct key, with a read fallback for legacy GSI records. Old assignment rows are untouched.
- Check large-plan item sizes and interrupt recovery. The canonical plan and event revision publish together. More than 98 changed guest projections can require follow-up transactions. A failure after the first transaction can leave some guest rows unsynchronized. Reconcile against the accepted plan before retrying. Version reservations can leave gaps.
- The Lambda package staging test uses locally installed dependencies. SAM CLI and Docker were unavailable. Validate the Linux native dependency package, package sizes, IAM permissions, managed transaction behavior, solver memory settings and failure recovery before relying on the template. The alarm definitions have no notification destinations. API errors returned as HTTP responses require separate monitoring from Lambda invocation errors.
- No AWS latency, cost, throughput or cold-start guarantees follow from the local measurements. The workflow still uses polling, with no external notification service.
