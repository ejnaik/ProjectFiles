# v1.1.0 finalization audit

Historical release note; for current verification see VALIDATION.md and SOLVER_UPGRADE.md.

The supplied v1.0.0 web archive was extracted and reviewed. All existing application modules, database tables, public API routes and deployment files remain. No new external service was added.

## Removed or simplified
- Removed unused database import and duplicate unused ACCESS constant; replaced main.py wildcard DB import with explicit names and removed unused Path import and login Request argument.
- Eliminated unused actual and fold_predictions lists in ml.py. Model training, feature vectors, forecasts and errors are unchanged.
- Changed staff_update to load the same record once, retaining its 404 and published-roster guards.
- Removed inactive login pulse element and orphan CSS selectors/properties. CSS now has one rule per line.
- Removed unused test imports. Role and shift options in the frontend now come from /api/config, avoiding an independent copy of backend constants.

## Correctness fixes
- The history CSV importer accepts both canonical CSV and the application's own quoted export; invalid or empty rows fail clearly. Dates and bounds are also validated by the backend.
- A forecast trained against history that changes before saving now returns 409 rather than immediately marking an old result current. A test simulates this race.
- Clear selected roster at logout/session expiry; cancel stale in-flight view renders. Do not prefill a new workforce scenario from a stale forecast.
- Bumped API version to 1.1.0; regenerated OpenAPI specification. SQL schema is unchanged, so existing local v1.0 data need no schema migration. Back up your database before replacing source files.

## Verification
- 10 Python integration groups passed against isolated SQLite.
- 9 Node helper assertions passed; JS syntax and Python compilation passed.
- Actual Uvicorn HTTP smoke test against a fresh temporary database passed, covering assets, schema, login, forecast, roster, publication and dashboard.
- Fresh synthetic data: 140 days, 921 predicted patients in the next 7 days, ensemble MAE 7.01; a reviewed demo roster filled 56/56 configured positions with relative MIP gap 0.00879.
- See docs/test_output.txt and docs/http_smoke_test.txt for recorded results. The test-client deprecation warning is non-fatal.
- Not executed: actual PostgreSQL, Docker, hosted cloud, or interactive browser render. The Chromium launcher had no installed browser binary. CI is prepared to test PostgreSQL, but has not been run remotely. No claim of production or clinical readiness.

Removal was conservative: FastAPI decorators, dynamic frontend handlers, SQL tables, cloud/CI configuration, test helpers, original Android audit and API documentation are live dependencies or useful records and were intentionally retained.
