# Validation checklist

- Official Kaggle v2 archive checksum verified; source counts and individual CSV SHA-256s in metrics.json.
- Chronological maturation, one row per customer, review-answer cutoff, delivery timestamp gating.
- Full model ablation and matched weighted LLM pilot with 685 schema-valid local generations; 300 paired stratified bootstrap draws.
- Actual encoder inference; local CPU timing only, no claim of manual time saved.
- Forty-case qualitative text diagnostic; category accuracy 40%, no independent expert label.
- Seven model artifacts score 12 anonymized historical cases with native SHAP additivity verified.
- API, score, plan, unknown cases, validation, no original customer IDs/text, no-contact guard, metric arithmetic and model artifact tests.
- Render deployment uses the existing free service from the repository's main branch; public service is read-only advisory and never executes actions.

Local run: 17 tests, including a fixture proving that a future review, delivery and order are excluded from predictors. Regression fixtures also verify that interrupted downloads leave no partially published archive/model and that failed, corrupt or incomplete LLM cache entries are safely retried while existing valid outputs are reused.

Dashboard browser regression: `scripts/check_web_layout.py` verifies real element geometry after scoring and generating a retention plan, including the previously affected support/refund case OL-005. The review card is now a distinct full-width section after the entire case explorer; it is no longer nested in the risk card or case grid. Chromium passed 31 score/plan combinations across six screen widths (320–1440 px), covering all seven scoring models at 390 and 1280 px, all 12 customer cases and repeated review generation. The assertions check section boundaries, row bounds and horizontal overflow, and confirm that the new `/dashboard` entry serves the current UI revision without browser caching. No JavaScript errors were observed. The optional script requires Playwright and a running FastAPI service; installation and usage are documented at the top of the script. The backend cache and revision checks also passed (18 total unit tests).

## Version 3 regression coverage

The extended suite verifies all 6,756 fitted tabular predictions in a single batch, sampled SHAP additivity, SQLite search/pagination and literal wildcard handling, matched horizon metrics, a known small MILP optimum, API input validation, budget and workforce constraints, and policy safeguards. The default simulated campaign is tested against the greedy baseline. The browser regression script additionally exercises a non-featured ID, the horizon table and optimizer while retaining the previous separate SHAP/review section geometry checks.

The full-cohort database is generated locally; public package tests transparently skip the full-population-only checks when the archive is absent. Aggregate study and sensitivity results remain accessible without the archive.

## ROI-aware extension

The additional checks validate increasing RFM value with recency/frequency at equal average basket value, per-action ROI screening, the 27 aggregate 180-day portfolio scenarios, budget feasibility, recent-and-frequent priority constraints, API minimum-ROI bounds, and absence of individual selections in the published aggregate. The local suite passes 25 tests; browser regression covers 31 prior responsive combinations and the priority/portfolio dashboard. Simulated ROI values are not observed treatment outcomes.

## Version 4

The PostgreSQL integration tests use an actual disposable local PostgreSQL instance and check scoped schema creation, a sentinel in an unrelated schema, unique model-versioned predictions/SHAP rows, persisted campaign upserts, restart persistence and aggregate-only history. The full 6,756-case seed is tested locally. OpenAI contract tests mock the structured-output provider and exercise the real PostgreSQL attempt ledger, cache persistence, concurrent reservation, quota enforcement, customer switching, repeated fresh generation and invalid-policy fallback; no real API key or paid provider call is used in the tests.
