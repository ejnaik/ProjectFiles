# MediShift v1.3.0 — Dual-solver optimization

## Design and integration

The roster engine retains SciPy MILP/HiGHS and adds Google OR-Tools CP-SAT. Both read the same active staff, role/shift requirements, preferences and adjacent published assignments from SQL, construct one integer model, and solve it independently. No heuristic fallback or fabricated benchmark is used. Both solutions pass the same exact integer feasibility checks. Eligibility, one shift per day, weekly caps and modeled rest remain hard constraints. Coverage and seniority shortfalls are explicitly penalized; incomplete drafts cannot publish. Day-off and shift preferences are soft penalties.

For role r, fairness penalizes the absolute deviation from that role's fractional target workload. With n eligible staff and D configured assignments, use integer deviation z >= |n*workload-D|; the original cost z/n is preserved by scaling all objective coefficients by the LCM of role staff counts. The SciPy adapter uses original objective units; CP-SAT uses integer coefficients. Returned metrics recompute the objective and shortfalls from verified assignments, and normalize the solver bound/gap. CP-SAT OPTIMAL with a positive bound gap is described as within tolerance, not exact proof.

Each interactive solve is configured for one worker, 8 seconds, and a 1% relative gap. The compare mode uses sequential execution and identical inputs, excludes shared model-building from adapter wall time, and alternately ordered trials in the offline benchmark. Runtime includes adapter construction, solving and checking. Solver time limits are not total request wall-time guarantees.

- UI: Roster planner → choose OR-Tools CP-SAT, SciPy MILP or Compare both, then generate.
- API: POST /api/rosters with JSON `{"start":"2026-12-28","solver":"compare"}` (use a date with configured requirements). The former API default remains MILP; UI defaults to CP-SAT.
- A comparison stores each available verified alternative as an independently reviewable SQL draft, with comparison metrics and draft IDs. Recommend a complete draft first, then the lower weighted objective, then runtime when tied; the manager must explicitly publish. Existing freshness and overlap checks still apply.
- Workforce/knapsack remains SciPy MILP; the knapsack requests a zero relative gap.
- Forecasting model code is unchanged from v1.2. The manager enters shift and role requirements using the forecast and operational knowledge; automatic clinical conversion of volume to headcount is not implemented.

## Actual HTTP demo (fresh synthetic database)

20 active profiles; 56 configured positions; both filled 56/56 with zero senior or day-off deficits. Both had eight shift preference conflicts, shared objective 26.666667, fairness MAD 0.53333. MILP elapsed 0.055053 s, CP-SAT 0.096338 s. Normalized gaps 0% and 0.4687%, respectively. MILP recommended by runtime tie-break. Both persisted; one published successfully. See http_smoke_test.txt.

## Scale experiment (synthetic, 28 December 2026)

Run from the project root:

```bash
python -m scripts.benchmark_rosters --output docs/solver_scale_benchmark.json
```

20, 40, 80, 120 staff; replicated requirements with morning Doctor/Nurse senior minima; 3 trials per size, 2 solvers per trial (24 solves), alternating order, one worker, 3-second per-solver cap and 1% tolerance. The following are medians, on the same host. MAD is mean absolute workload deviation from the role-specific target (shifts per person); lower is more balanced. Gap is a percentage.

| Staff | Posts | MILP sec | CP-SAT sec | MILP objective | CP-SAT objective | MILP gap | CP-SAT gap |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 20 | 56 | 0.046 | 0.063 | 37.417 | 37.417 | 0% | 0.668% |
| 40 | 112 | 0.100 | 0.127 | 74.833 | 74.833 | 0% | 0.835% |
| 80 | 224 | 0.191 | 0.287 | 149.667 | 149.667 | 0% | 0.856% |
| 120 | 336 | 0.305 | 0.551 | 224.500 | 225.500 | 0% | 0.949% |

| Staff | MILP MAD | CP-SAT MAD | MILP shift conflicts | CP-SAT shift conflicts |
|---:|---:|---:|---:|---:|
| 20 | 0.771 | 1.271 | 11 | 6 |
| 40 | 0.771 | 1.071 | 22 | 16 |
| 80 | 0.771 | 1.246 | 44 | 25 |
| 120 | 0.771 | 0.929 | 66 | 57 |

Both engines filled all configured posts with no senior shortfalls in every trial. MILP was faster and had tighter bounds in this synthetic experiment, with more even workloads; CP-SAT had fewer shift preference conflicts. Neither engine is universally superior; the weighted objective combines competing criteria. Replicated inputs are not representative of all hospitals. The saved JSON includes individual trials, package versions and summarized results. Runtime varies by host and input. No real-world clinical validity is claimed.

## Verification and scope

22 Python tests, 21 JavaScript assertions, compilation, and actual local HTTP smoke passed. Tests cover solver parity, exact fractional fairness, shortages, rest, caps, failure handling, draft alternatives and guarded publication. For larger deployments, queue model/solver jobs and add institution-specific policies, hard unavailability, cross-week rolling limits, clinical approval, monitoring and load testing. This is the historical v1.3 release. See PRODUCTION_READINESS.md for the v1.4 PostgreSQL and deployment verification.
