# MediShift implementation guide (v1.3.0)

The core workflow remains applicable to v1.4; use PRODUCTION_READINESS.md for the latest deployment controls, database checks and release evidence.

## Build MediShift yourself

A practical implementation guide from local environment to ML, SQL, optimization, web UI and cloud packaging. Follow the sequence and verify each milestone before adding the next module.

### Prerequisites and setup (Windows PowerShell)

Install Python 3.12, VS Code (or your IDE), Git, and a modern browser. Node.js is optional for JavaScript test execution. Docker Desktop is optional for PostgreSQL/container testing. Extract the final ZIP; open a terminal inside medishift-web.

```text
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run_local.py
```

Open http://127.0.0.1:8000 (do not double-click index.html). Select Use demo credentials and Sign in. Demo: admin@medishift.demo / DemoShift!2026. First startup creates a SQLite database and synthetic records. Ctrl+C stops the server.

### Linux/macOS equivalent

```text
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run_local.py
```

### Recommended development order

| Stage | Build and verify |
| --- | --- |
| 1. SQL + security | Create tables, seed data, connect and sign in. |
| 2. Forecasting | Train models and verify chronological metrics. |
| 3. Optimization | Generate a draft; check constraints and publication. |
| 4. API + web UI | Connect forms, charts, CRUD and access roles. |
| 5. Cloud + tests | Test locally, then PostgreSQL and container; deploy only after review. |

This guide assumes you want to understand and reproduce the supplied implementation, not simply run the completed code. Use the referenced full files as the source of truth.

## 01  |  Understand the codebase

### Folder structure and responsibilities

| File or folder | Purpose |
| --- | --- |
| app/db.py | Portable SQL schema, transactions, IDs, seed data and audit log. |
| app/security.py | Password hashing, session token creation, user lookup and role checks. |
| app/ml.py | Time-series features, model fitting, recursive horizon and backtest. |
| app/optimizer.py | Shared roster model, MILP and CP-SAT adapters, verification, staffing and knapsack. |
| app/main.py | Pydantic schemas, REST endpoints, validation and static serving. |
| static/index.html | Login shell and main workspace. |
| static/style.css / app.js | Responsive appearance, navigation, Fetch, tables, chart and form events. |
| tests/ and scripts/ | API and solver tests, JS assertions, HTTP smoke, scale benchmark. |
| docs/ | SQL schema, API specification, source audit, implementation and validation. |
| Dockerfile / compose.yaml / render.yaml | Container image, local Postgres stack, managed cloud reference. |

### Recreate the project from an empty folder

Create app, static, data, tests and docs directories. Add app/__init__.py. Copy the pinned requirements; install them into a virtual environment. Use the reference files in the table in development order. The FastAPI application serves frontend assets and API on the same origin.

```text
medishift-web/
  app/{__init__,db,security,ml,optimizer,main}.py
  static/{index.html,style.css,app.js}
  data/
  tests/
  docs/
  requirements.txt      run_local.py
  Dockerfile            compose.yaml
```

Keep .env, .venv, data/*.db, caches and real data out of Git. Do not commit production credentials.

## 02  |  Build SQL and security

Start with app/db.py. Use SQLite for local development; when DATABASE_URL begins with postgresql://, the wrapper uses psycopg and translates bound placeholders. initialize() creates missing tables in a write transaction and optionally seeds demo records.

| Table group | What you store |
| --- | --- |
| staff_profiles, user_accounts, sessions | Staff qualifications, user roles, password hashes and expiring hashed session tokens. |
| historical_inflow, forecast_runs | Date-level counts and saved model/validation JSON. |
| shift_requirements, roster_runs, final_roster | Role requirements, draft/published run metadata and staff-to-shift assignments. |
| appointments, candidates, emails | Visit references, hiring workflow and internal messages. |
| operational_state, audit_log, login_attempts | Saved scenarios/seed flag, action trail and login throttling. |

### Implement and test parameterized queries

```text
from app.db import connect
with connect() as db:
    rows = db.all(
        "SELECT day, patient_count FROM historical_inflow "
        "WHERE day >= ? ORDER BY day", ("2026-01-01",)
    )
    print(rows[:3])
```

Run after local startup. Use bound parameters, never string concatenation with user inputs. For mutations use connect(write=True); errors roll back. SQL constraints enforce uniqueness and foreign keys. See docs/schema.sql and docs/DATABASE.md.

### Authentication and authorization

security.py salts PBKDF2-SHA256 hashes, creates random 12-hour cookie sessions and verifies stored token hashes. current_user resolves active accounts from SQL; permit(user, roles...) enforces admin or role access. Never rely on hidden navigation for authorization.

Checkpoint: /health reports sqlite, demo login works, unauthenticated /api/staff returns 401; password_hash does not contain the password. SQL is the source of truth.

## 03  |  Implement demand forecasting

Build app/ml.py as a pure Python pipeline first, before connecting it to the API. Each row is day, patient_count, and source. At least 56 consecutive daily counts are required. Future observations and gaps are rejected.

### Feature engineering and training

- For day t: index/trend, sine and cosine of weekday, lag 1, lag 7, lag 14 and prior seven-day mean. Start training at index 14 so all lags exist.
- Train Ridge (scaled), scikit-learn gradient boosting, XGBoost (CPU histogram, depth 2, 120 trees), LightGBM (7 leaves, 100 rounds), weekly SARIMA(1,0,0)(0,1,1)[7], plus seasonal naive.
- For supervised models, recursively append each predicted count. SARIMA uses its own multistep forecast. Compare the original three-model and six-model equal-weight ensembles.
### Chronological validation (avoid leakage)

Reserve the final 7 dates as an untouched holdout. Rank candidates on the preceding 21 dates in three expanding 7-day folds by raw MAE, then RMSE. Fit the winner on the pre-holdout prefix; measure the final 7 dates. Refit on all history for deployment. Exclude failed/incomplete candidates.

```text
from app.db import connect
from app.ml import forecast
with connect() as db:
    rows = db.all("SELECT * FROM historical_inflow ORDER BY day")
result = forecast(rows)
print(result["metrics"], result["selected_model"])
print(result["holdout"]["mae"], result["weekly_total"])
```

### Connect to SQL and UI

In main.py implement GET /api/history, POST /api/history, POST /api/forecasts and GET /api/forecasts. Store each result with history fingerprint; if observations or model version change, flag stale and retrain. A concurrent update before saving returns 409. Scenario adjustments are planner-entered multipliers, not weather-trained ML.

Checkpoint: 140 demo rows; 8 candidate metrics; 21 selection days, 7 holdout days, 7 forecast points. For your own dataset use CSV with day,patient_count, aggregate counts only, and replace synthetic history.

## 04  |  Implement roster optimization

Build app/optimizer.py. Use SciPy milp (HiGHS) and Google OR-Tools CP-SAT on the same formulation. Data inputs are active staff, the 7-day shift/role matrix, senior requirements, maximum shifts, preferences and adjacent published shifts.

### Define the decision variables

x[s,d,h] = 1 when staff s works shift h on day d; otherwise 0. Include eligible role assignments only. Introduce integer uncovered-demand and senior-shortfall variables and integer-scaled fairness deviations.

| Constraint | Implementation logic |
| --- | --- |
| Demand | For each day/shift/role: sum of eligible x + shortage = required count. |
| Senior minimum | Sum of eligible senior x + senior deficit >= senior requirement. |
| Work limits | At most one shift per day and at most profile max_shifts per week. |
| Rest | Exclude Evening→Morning, Night→Morning, Night→Evening on adjacent days and published boundary shifts. |
| Objective | Minimize 100000 per uncovered post, 10000 per senior deficit, 4 per day-off conflict, 2 per shift preference conflict, 1 per original-unit fairness deviation. |

### Solve, validate, publish

Build one integer RosterModel. With n staff per role and D posts, use deviation z >= |n*workload - D|. Cost z/n is preserved exactly by scaling the objective by the LCM of role staff counts. MILP uses original cost units; CP-SAT uses integer costs.

Convert shared constraints to a sparse matrix for MILP and CP-SAT integer linear expressions. Check exact feasibility after rounding the MILP incumbent. Report explicit shortages; publishing rejects gaps, stale input hashes and overlapping rosters.

### Additional workforce models

Required headcount per role = max(minimum, ceil(demand/capacity)). Select no more than available. Knapsack maximizes weighted role counts under the hour cap and integer bounds. Both use editable scenario assumptions, not clinical standards.

Checkpoint: 56/56 demo configured posts filled; demanding 50 Doctors in one slot produces a shortage and cannot publish.

## 05  |  Compare the two engines

Run both engines on identical staff, demand, rest and preference inputs. Interactive mode uses a per-solver limit of 8 seconds, a 1% relative gap and one worker. CP-SAT is the UI default; the API retains its previous MILP default.

### Implement the adapters

- In _solve_milp(), construct sparse linear constraints and call scipy.optimize.milp; retain incumbent and dual bound.
- In _solve_cp_sat(), create bounded integer variables and express shared linear constraints; minimize scaled integer coefficients. Set max runtime, relative gap and one worker.
- In solve_model(), verify the incumbent with the same model, compute shared objective, coverage, preference conflicts, role workload and normalized gap. Capture unavailable engines explicitly.
### Integrate compare mode

```text
POST /api/rosters
{"start":"2026-12-28","solver":"compare"}
```

Use a week with saved requirements. In the UI, choose Compare both; the API stores available solutions as separate drafts and returns shared comparison metrics. Recommendation ranks complete drafts first, then shared cost and runtime. Open either draft, inspect assignments and publish only one after review.

### Reproduce the scaling benchmark

```text
python -m scripts.benchmark_rosters
# Output: docs/solver_scale_benchmark.json
```

Default experiment: 20, 40, 80 and 120 staff; 3 trials per size, alternating execution order, one worker, 3 seconds per engine. Compare coverage, objective, gap, workload MAD, preferences and runtime. View full measured results in docs/SOLVER_UPGRADE.md.

The forecast informs manager-entered staffing requirements; it is not an automatic or clinically validated headcount conversion. Knapsack still uses SciPy MILP.

## 06  |  Connect the API and HTML

Use app/main.py to build FastAPI endpoints that call the modules you tested. Pydantic BaseModel validates inputs. Use the same session cookie from the login request in subsequent same-origin Fetch calls.

| Endpoint group | Function |
| --- | --- |
| GET /health, /api/config | Ready check and role/shift constants. |
| POST /api/login; GET /api/me | Session authentication. |
| /api/history, /api/forecasts | Import observed counts, train and fetch forecasts. |
| /api/requirements, /api/rosters | Demand matrix, solve, inspect, publish/archive. |
| /api/workforce, /api/staff | Scenario optimization and staff profiles. |
| /api/appointments, /api/candidates | Visits and recruitment/compensation workflow. |
| /api/users, /api/messages, /api/audit | Provisioning, notes, audit and role-based access. |

### Build the frontend in three files

- index.html: create login form, navigation, main and toast regions, and load /static/style.css and /static/app.js.
- style.css: responsive dashboard, table overflow, chart container and mobile navigation.
- app.js: implement api(), navigation/role filtering, form handling, chart(), forecastView() and roster(). Use esc() for untrusted text and DOM textContent for plain text.
```text
const response = await fetch("/api/forecasts", {
  method: "POST",
  headers: {"Content-Type": "application/json"},
  body: JSON.stringify({})
});
if (!response.ok) throw Error("Forecast request failed");
const forecast = await response.json();
```

Checkpoint: log in, train and display the metrics, generate a roster, and publish after review. Use browser DevTools Network to inspect requests. Read docs/openapi.json for the full API contract.

## 07  |  Walk through all modules

Open the local running application. Use the demo Admin for the first pass. For authorization tests, create separate sample role accounts and verify what each can access.

| Screen | Action and expected outcome |
| --- | --- |
| Overview | View active staff, history and demand/roster KPIs. |
| Demand forecast | Train forecast; inspect model ranks and independent holdout MAE/RMSE. Export and re-import CSV. Try a manually entered event adjustment. |
| Shift requirements | Load today’s week; enter totals and senior minimums, then save. |
| Roster planner | Compare both engines; inspect coverage, fairness and preferences; review and publish one complete draft. Archive before editing published demand. |
| Workforce planning | Enter assumed weekly volumes, capacity, hours, utility and budget. Solve staffing and knapsack. |
| Staff directory | Add/edit synthetic staff; preferences, seniority, active status. |
| Appointments | Use synthetic visit reference, active Doctor, date/time; complete or cancel. |
| Recruitment | HR adds/shortlists; Finance approves positive pay; HR hires. |
| Accounts / preferences | Admin creates Staff user linked to unique active profile; Staff views own published assignments. |
| Messages / audit | Send internal note; recipient marks read; Admin reviews action trail. |

### Working with your own observations

```text
day,patient_count
2026-01-01,114
2026-01-02,108
```

The two rows illustrate the format only; supply at least 56 consecutive actual daily observations. Use de-identified aggregate counts. Do not treat synthetic data as historical hospital evidence.

## 08  |  Test and troubleshoot

### Run the validation suite

```text
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
python -m compileall -q app tests run_local.py
node --check static/app.js
node tests/test_frontend.cjs
python tests/smoke_http.py
```

On Windows, use .\.venv\Scripts\python.exe in place of python if the environment is not activated. Expect 22 Python tests and 21 JavaScript assertions, plus an HTTP smoke test with isolated temporary SQLite. The bundled test_client may emit a non-fatal deprecation warning.

| Issue | What to check |
| --- | --- |
| Port 8000 busy | Stop previous server (Ctrl+C) or run python -m uvicorn app.main:app --port 8001; use matching URL. |
| Cannot import a package | Check Python version and that dependencies installed in your chosen virtual environment. |
| Forecast fails with 422 | Need >=56 consecutive dates, valid nonnegative counts, no future dates. |
| Draft cannot publish | Inspect uncovered/senior gaps, changed inputs, and overlapping published roster. |
| 401 or 403 | Sign in again, check account role; do not bypass authorization. |
| Demo reset | Stop server, back up and move data/medishift.db away; restart. This creates a fresh demo. |
| CSV rejected | Use two headers only; dates YYYY-MM-DD, integer counts; no comments or extra columns. |

### Check results yourself

Stop and restart the server to ensure data persists. On a fresh demo, forecast should have 7 points and roster coverage should meet the configured 56 posts. Test invalid inputs and a separate Staff role. If you change any feature, add a regression test before deployment.

Current verification: local SQLite, ML/OR and HTTP passed. Browser rendering, PostgreSQL, Docker and cloud still need your environment validation.

## 09  |  Move to cloud safely

### A. Local PostgreSQL using Docker Compose

Install Docker Desktop with Compose. The Dockerfile includes the OpenMP runtime and lightweight Linux x86_64 CPU XGBoost wheel. Copy .env.example to .env (PowerShell: Copy-Item .env.example .env). Replace the database password with a random URL-safe secret and set a unique admin email/password (12+ characters). Set MEDISHIFT_DEMO=1 only for a local demo; otherwise 0.

```text
docker compose up --build
docker compose ps
# Browse http://localhost:8000 and /health
docker compose down
```

The app and database run on a private Compose network. A named pgdata volume preserves PostgreSQL state when containers stop. Do not run docker compose down -v unless intentionally deleting all stored data.

### B. Managed cloud architecture

Push the project (without .env or data) into your own Git repository. The included render.yaml is a reference blueprint; alternatively create a container web service and managed PostgreSQL database in the same region. Confirm provider plans, networking, TLS and fees before provisioning.

| Environment variable | Cloud value |
| --- | --- |
| DATABASE_URL | Private managed PostgreSQL URI; require TLS where supported. |
| MEDISHIFT_ENV / MEDISHIFT_DEMO | production / 0 |
| ADMIN_EMAIL / ADMIN_PASSWORD | Unique admin login and strong bootstrap secret. |
| COOKIE_SECURE / PUBLIC_ORIGIN | 1 / exact public HTTPS origin, no path. |
| PORT | Host-provided port or default 8000. |

Configure /health; deploy, verify database=postgresql; import aggregate synthetic/approved data, run a forecast and roster, restart service and confirm persistence. Run PostgreSQL tests using TEST_POSTGRES_URL pointing only to a disposable EMPTY test database. Never run test suite against production.

The project has cloud-ready configuration, not a deployed cloud service. For production add managed backups, migrations, MFA, rate limiting, monitoring, background jobs, operational and clinical approval. See docs/CLOUD_DEPLOYMENT.md.

