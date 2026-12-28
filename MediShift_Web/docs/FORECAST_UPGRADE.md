# MediShift v1.2.0 forecasting upgrade

Historical release note; for current verification see VALIDATION.md and SOLVER_UPGRADE.md.

## What's new

- Genuine XGBoost 3.5.0, LightGBM 4.7.0 and statsmodels 0.14.6 SARIMA fits, alongside the existing Ridge, gradient boosting and seasonal naive models.
- The original three-model blend is retained and a six-model equal-weight blend is added. Both are independent candidates.
- CPU training, fixed conservative hyperparameters, identical recursive forecast horizon, three expanding-window selection folds, and a disjoint final holdout.
- Select by unrounded pooled MAE, then RMSE, then deterministic candidate order for exact ties. The seven-day final holdout cannot change selection; refit the winner on full history for deployment. There is no hyperparameter search on the holdout.
- Explicit unavailable statuses for failed fits; a fixed ensemble is ineligible when a required member fails. A selected model that fails holdout or final fitting returns a clear error, rather than secretly choosing a different winner.
- Dashboard shows ranked metrics, independent holdout predictions, selected model, and failure warnings. Existing SQL schema, APIs, roster optimization, workflows and role controls remain. Older forecasts are automatically marked stale and can be retrained.
- Linux x86_64 uses the small xgboost-cpu package; other platforms use xgboost. Docker installs libgomp1 for CPU boosting. No GPU required.

## Fresh measured benchmark

140 synthetic observations, selection folds totaling 21 days, final independent holdout 7 days.

| Rank | Candidate | Selection MAE | Selection RMSE |
|---:|---|---:|---:|
| 1 | SARIMA | 6.95 | 8.71 |
| 2 | LightGBM | 6.95 | 8.95 |
| 3 | XGBoost | 7.01 | 8.83 |
| 4 | Six-model ensemble | 7.03 | 9.05 |
| 5 | Gradient boosting | 7.28 | 10.10 |
| 6 | Original three-model ensemble | 7.31 | 9.65 |
| 7 | Seasonal naive | 7.52 | 10.13 |
| 8 | Ridge regression | 7.83 | 10.14 |

Selected: **SARIMA**. SARIMA and LightGBM have identical MAE after rounding, but SARIMA had slightly lower unrounded MAE; rankings use full precision.

Independent final-week holdout for the selected model: **MAE 6.42, RMSE 6.68** (2026-12-20 to 2026-12-26). Future weekly forecast: **936 patients**. Roster still fills 56/56 simulated positions.

These results are synthetic and are specific to the current seed and date. They are not directly comparable to v1.1.0 metrics, which used different validation dates and no distinct selection holdout. The seven-day holdout is small; do not infer superiority on actual hospital demand. The roster is still driven by explicit role/shift requirements, not automatically by the demand forecast.

## Reproduce

1. Extract the full archive to a new folder. Back up any existing data/medishift.db before reusing it.
2. In a new Python 3.12 environment, install requirements.txt. Windows: use `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.
3. Run run_local.py, open http://127.0.0.1:8000, login with the demo account, open Demand forecast and click Train & forecast.
4. Read leaderboard, holdout table and future predictions. Import approved aggregate data (at least 56 consecutive observations); retrain.
5. Run `python -m unittest discover -s tests -v`, `node tests/test_frontend.cjs`, and `python tests/smoke_http.py` after installing requirements-dev.txt.
6. For an existing DB, schema migration is not required; older forecasts must be retrained. Cloud/Docker instructions are in CLOUD_DEPLOYMENT.md.

## Validation scope

15 Python tests and 15 JavaScript assertions passed, including actual model fits, holdout isolation, model-failure handling, old-model staleness, view generation and existing roster/API workflows. Actual HTTP smoke test passed (see http_smoke_test.txt). Docker, PostgreSQL, managed hosting and full browser rendering were not run. The operating system may require an OpenMP runtime for native boosters. Healthcare deployment requires approved data, domain validation and security review.
