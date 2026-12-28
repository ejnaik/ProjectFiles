# Historical delivery validation — v1.3.0

See PRODUCTION_READINESS.md for current v1.4.0 validation.

Actual local Python 3.12 execution: SciPy 1.17.0, OR-Tools 9.15.6755, XGBoost CPU 3.5.0, LightGBM 4.7.0, statsmodels 0.14.6, alongside the pinned FastAPI and scientific dependencies.

- 22 Python tests passed (12 API/integration, 4 forecasting, 6 roster-solver). Includes authorization, chronology/leakage, failed models, forecast staleness, solver parity, senior/role shortages, exact scaled fairness, caps/rest, compare-mode draft persistence, publication overlap/freshness, workforce, appointments, recruitment, internal messaging and login throttling.
- 21 Node assertions passed (helpers, forecast rendering and roster comparison rendering); Python compilation and JavaScript syntax checks passed.
- Actual Uvicorn HTTP test served HTML/CSS/JS/API schema; health, login, forecast, dual-solver comparison, publication and dashboard succeeded.
- Fresh synthetic history (140 observations through 27 December 2026) selected XGBoost from eight candidates on 21 chronological selection days. Held-out 7-day MAE 5.68, RMSE 8.02; forecast total 925 over seven days. Dates and synthetic results differ from the prior release, not because of changes to ML algorithms.
- HTTP roster: 56/56 configured positions for both solvers. No senior shortage or day-off conflict; eight shift conflicts each. MILP gap 0%, CP-SAT 0.4687%; shared objective 26.666667. Publication passed.
- Offline scale comparison: 24 solves across four synthetic sizes (20–120 staff), 100% coverage and zero senior shortfalls in every trial; see SOLVER_UPGRADE.md and solver_scale_benchmark.json.
- Docker, PostgreSQL, live cloud and full visual browser verification were not executed. Configuration and CI are included. Actual clinical validity is not established; all fixtures are synthetic.

See test_output.txt, http_smoke_test.txt, solver_scale_run.txt and solver_scale_benchmark.json for raw evidence.
