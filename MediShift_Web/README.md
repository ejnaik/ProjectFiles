# MediShift — Workforce Intelligence Web Application (v1.7.0)

**Live application:** [https://medishift-web-s5t4.onrender.com](https://medishift-web-s5t4.onrender.com)

An independently rewritten HTML web application based on the supplied MediShift v7 Android project. The browser presents real data from a Python backend; no random-number forecast, client-only database, or hard-coded solver result is used.

**Purpose:** a portfolio-grade hospital workforce planning prototype. It is not a clinically validated staffing system, electronic health record, or production-certified healthcare product. Do not enter identifiable patient information. All built-in examples are synthetic.

**Release 1.7:** 325 user-confirmed synthetic staff records and 3,723 shift-level demand records (1,241 daily totals), including 145 explicitly simulated missing days. Hosted PostgreSQL is seeded on opt-in deployment; the Docker build trains forecasting candidates and stores the preforecast on matching SQL history. Model validation and holdout exclude all imputed dates. See [dataset provenance and reproduction](datasets/README.md).

**Release 1.6:** Employee onboarding with generated IDs and temporary passwords, employee ID or email sign-in, eight hosted portfolio role accounts, and an 8–15 character new-password policy.

**Release 1.5:** Nine personalized role portals, server-scoped clinical schedules and appointments, reception bookings with assigned nurses and check-in, and a non-destructive schema migration. Includes the Codespaces login fix.

**Release 1.4:** deployment hardening, versioned schema migrations, strict production configuration, request-body and computation admission limits, password rotation and account deactivation. Validated using SQLite and a disposable PostgreSQL 16.2 server. See [production checklist](docs/PRODUCTION_READINESS.md).

**Start here to rebuild it yourself:** [Implementation guide](docs/IMPLEMENTATION_GUIDE.md). See [cleanup and verification](docs/FINALIZATION.md) for earlier cleanup; see [forecast upgrade](docs/FORECAST_UPGRADE.md) for v1.2.0 changes; see [dual-solver upgrade](docs/SOLVER_UPGRADE.md) for v1.3.0 design and measured benchmarks.

## 1. Quick start (Windows / macOS / Linux)

Requires Python 3.12, pip and a modern browser. Clone the repository and open a terminal in `MediShift_Web`.

### Windows PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run_local.py
```

### macOS / Linux

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run_local.py
```

Open **http://127.0.0.1:8000**. The browser UI is HTML, CSS and vanilla JavaScript. Do not double-click index.html: it calls the Python API and needs its local server. Stop the server with Ctrl+C.

Choose a role from **Demo portal**, click **Use demo credentials**, then **Sign in**. All built-in synthetic accounts initially share the demo-only password `DemoShift!2026`. Use unique passwords and disable demo mode for other deployments.

| Portal | Demo email | Access and workflow |
|---|---|---|
| Administrator | admin@medishift.demo | All administrative/operational capabilities; account and audit governance |
| Operations manager | operations@medishift.demo | Forecasting, shift requirements, solver drafts, publication and workforce planning |
| Receptionist | reception@medishift.demo | Appointment creation, reassignment, rescheduling, check-in, completion and cancellation; limited care-team directory |
| Doctor | doctor@medishift.demo | Own published shifts, consultations assigned to the linked doctor, preferences and messages |
| Nurse | nurse@medishift.demo | Own published shifts, visits explicitly assigned to the linked nurse, preferences and messages |
| Pharmacist | pharmacist@medishift.demo | Own published shifts and preferences |
| Lab technician | lab@medishift.demo | Own published shifts and preferences |
| HR | hr@medishift.demo | Recruitment and staff profiles |
| Finance | finance@medishift.demo | Compensation and workforce budget scenarios |

Role assignment is determined by the authenticated server-side account and its staff profile, not the demo dropdown. For a clinical account, an administrator must link a unique active staff profile; only published roster assignments and appointments linked to that individual are returned. A draft does not appear in personal calendars. Reception must explicitly assign a nurse to the visit for it to appear in that nurse's calendar.

The first run creates `data/medishift.db`, 140 days of synthetic counts, active staff, seven days of requirements for the server's current date, sample appointments and an applicant. State persists between restarts. For a fresh demo, stop the server and move the SQLite file aside (this resets all local data). The archive contains **no generated database**, credentials for a real system, or virtual environment.

## 2. Suggested walkthrough

1. **Overview:** operational KPIs, patient demand chart, staff mix and roster readiness.
2. **Demand forecast:** train actual models on SQL history. Review MAE and RMSE, seven days of predictions, and the illustrative error band. Try an explicit holiday/weather/event sensitivity scenario. Import your own aggregate history using a CSV with header `day,patient_count` and at least 56 consecutive observed days. Check **Replace all historical rows** to remove synthetic history before measuring real performance. Models are refitted from SQL observations on demand; saved forecasts are flagged stale when history changes.
3. **Shift requirements:** inspect the seven-day matrix. Enter required headcount and minimum seniors for each role and slot. Save a week before solving.
4. **Roster planner:** choose CP-SAT, MILP or Compare both; optimize a draft or two alternatives, inspect schedule, role coverage, shortages, and soft preference conflicts. Publish only complete, current-input drafts. Archive before editing a published period or replacing an overlapping roster. CSV exports support review.
5. **Workforce planning:** enter explicit weekly volume, capacity per person, hours per person, minimum role counts, utility weights and available hours. Solve the minimum-hours staffing scenario and the bounded integer knapsack. Review any unmet capacity; values are not clinical norms.
6. **Staff directory:** add profiles, adjust caps, preferences and seniority, deactivate staff subject to published roster checks.
7. **Appointments:** reception books non-identifying visit references, selects an active doctor and optionally a nurse, reschedules scheduled visits, checks in, completes or cancels visits. Each assigned provider has a unique date/start-time slot (including historical/cancelled records). This is a basic register, not appointment-duration or roster-aware clinical scheduling. Doctors and nurses can see only their own assigned visits.
8. **Recruitment:** add candidate, shortlist, approve compensation as Finance, hire as HR. Hiring creates a staff profile; an administrator explicitly provisions the staff account.
9. **Accounts:** provision new users for Operations Manager, HR, Finance, Reception and Staff. Use a unique staff link for a Staff account; sign out and sign in as that user to see only their published assignments and preferences.
10. **Internal messages:** inbox/sent and read status; SQL-backed notes, not external email delivery.
11. **Audit log:** authorized admin sees latest recorded actions.

## 3. Architecture

```mermaid
flowchart LR
  Browser["Responsive HTML / CSS / Vanilla JS"] -->|"HTTPS / JSON REST, session cookie"| API["FastAPI container"]
  API -->|"Parameterized SQL / transactions"| SQL[("SQLite local / managed PostgreSQL cloud")]
  SQL -->|"Aggregate history"| ML["Statistical / ML benchmark"]
  ML -->|"Predictions + validation"| API
  SQL -->|"Staff, role requirements, preferences"| OR["SciPy MILP / OR-Tools CP-SAT"]
  OR -->|"Verified draft + shortfalls"| API
  API -->|"Drafts, forecasts, audit events"| SQL
  CI["GitHub Actions tests"] --> API
```

| Layer | Implementation |
|---|---|
| Frontend | Native HTML5, responsive CSS, JavaScript Fetch, canvas demand visualization |
| REST backend | FastAPI, Pydantic validation, Uvicorn |
| ML | NumPy, scikit-learn Ridge and GradientBoostingRegressor, XGBoost, LightGBM, statsmodels SARIMA, seasonal naive, fixed ensembles |
| Optimization | SciPy MILP using HiGHS and Google OR-Tools CP-SAT; minimum-hours staffing closed form; bounded integer knapsack |
| SQL | SQLite (zero-config local), PostgreSQL via psycopg (cloud) |
| Security | Salted PBKDF2 hashes, server-side expiring sessions, role checks, origin checks, login throttling, parameter binding, audit events |
| Cloud | Container image, managed relational database connection, readiness endpoint, environment secrets, persistent data external to app container, CI examples |

## 4. Model methodology

The upgraded v1.2.0 forecast engine now trains six individual candidates and benchmarks two fixed equal-weight ensembles:

| Candidate | Implementation |
|---|---|
| Seasonal naive | Previous seven observations, honest baseline |
| Ridge regression | StandardScaler + Ridge(alpha=3) |
| Gradient boosting | scikit-learn Huber-loss boosting, 100 shallow trees |
| XGBoost | CPU histogram trees, 120 estimators, depth 2, L2 regularization |
| LightGBM | Native CPU leaf-wise boosting, 100 rounds, seven leaves, L2 regularization |
| SARIMA | statsmodels SARIMAX, fixed (1,0,0)(0,1,1)[7], with drift |
| Original three-model ensemble | Fixed mean of seasonal naive, Ridge, gradient boosting |
| Six-model ensemble | Fixed mean of all six models |

Lag 1, lag 7, lag 14, prior seven-day mean, weekday sine/cosine and trend are used by the supervised regressors; SARIMA operates directly on the univariate history. At least 56 consecutive dates are required. Three expanding-window seven-day selection folds (21 predictions) rank candidates using unrounded MAE then RMSE; earlier training never sees future observations. The final seven observed days are excluded from selection and used to evaluate the winner. Then the selected model is refit on all available history for a seven-day forecast. Fixed ensembles are excluded if a required member fails; incomplete model evaluations are explicitly marked unavailable. No silent fallback or fabricated scores.

Illustrative uncertainty band = 90th percentile absolute selection error of chosen model, not a calibrated prediction interval. Prior v1.1.0 forecasts are flagged stale until retrained. The unchanged event adjustment is manual scenario sensitivity, not trained weather or event covariates. See docs/FORECAST_UPGRADE.md for results and reproduction.

## 5. Optimization formulation

Let x[s,d,h] be binary assignment of staff s to day d and shift h. Only eligible staff with the correct role and active status can be assigned, and only to slots with positive required demand.

- For each day, shift and role: sum(x) + nonnegative integer uncovered count = configured demand. Senior-qualified assignments plus senior deficit >= configured senior minimum.
- Each staff member has at most one shift per day and at most their configured number of shifts per seven-day planning window.
- Fixed 8-hour shifts: Morning 06–14, Evening 14–22, Night 22–06. Consecutive Evening→Morning, Night→Morning and Night→Evening are forbidden, enforcing the modeled 11-hour minimum rest within the window and adjacent published assignments.
- Objective: heavily penalize coverage gaps, senior deficits, then day-off/shift preference violations and deviation from a role average assignment target. This is a weighted objective, not a formal lexicographic objective.
- Both adapters solve the same integer formulation. Exact LCM scaling preserves the original fractional per-role fairness penalty for CP-SAT. Each solver has one worker, an 8-second interactive limit and a 1% relative gap tolerance. Verify every incumbent against the same integer constraints; report a shared objective, bound and gap. No incumbent leads to an explicit error.
- CP-SAT is the default UI selection; the API retains MILP as its legacy default. Compare both saves separately reviewable drafts, recommends by complete coverage/seniority then lowest shared objective then runtime, and never publishes automatically. Reproduce the offline scalability experiment with `python -m scripts.benchmark_rosters`.
- Missing staff are never invented. Unmet demand is visible and blocks publication. A hash of relevant planning inputs and adjacent published assignments prevents approving stale drafts. Transactions lock concurrent writes so overlapping published rosters cannot be created by parallel requests.

Workforce minimum-hours model: for each role, required count = max(minimum, ceil(weekly demand / configured per-person capacity)). Supply shortages are explicitly reported, selected count is no more than available staff. When supply is sufficient this separable integer model has an exact closed-form minimum-hours solution.

Knapsack: maximize sum(utility[r] * count[r]) subject to sum(hours[r] * count[r]) <= hour cap and min[r] <= count[r] <= available[r], with integer counts. Solved by SciPy MILP.

## 6. SQL / cloud

Local startup uses SQLite. For PostgreSQL, Docker Compose and a cloud deployment example, read [docs/CLOUD_DEPLOYMENT.md](docs/CLOUD_DEPLOYMENT.md). Schema is in `app/db.py`; see [docs/DATABASE.md](docs/DATABASE.md) for table purposes and SQL examples.

The cloud blueprint has been deployed to Render using a free Docker web service and managed PostgreSQL 16 in Singapore. The free database expires after 30 days, and the web service may experience cold starts. Access the [live application](https://medishift-web-s5t4.onrender.com). A production environment needs an external PostgreSQL connection, demo disabled, configured administrative secrets, and HTTPS.

## 7. Tests and verification

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
node --check static/app.js
node tests/test_frontend.cjs
python tests/smoke_http.py
```

Tests run against an isolated temporary SQLite file by default. Set TEST_POSTGRES_URL to a **disposable, empty** PostgreSQL database to exercise PostgreSQL. The CI matrix is configured to run both. No test uses a real hospital database.

### Verified in this delivery
- Original ZIP: all 1,604 file entries CRC-checked; authored Kotlin, data schema, configuration and test files inspected; classified inventory included.
- Actual Python execution of API and models, synthetic validation, full and infeasible roster examples, authorization, draft staleness, publication overlap guards, appointments, recruitment, messaging, login throttling.
- JavaScript syntax and 21 frontend helper/render assertions passed. Python modules compile. Twenty-seven Python tests per database backend and an actual HTTP smoke test passed.
- PostgreSQL 16.2 was verified locally, including production-mode startup. Docker and a managed cloud service were not available locally. A Chromium download was blocked locally; repository-level CI includes real browser and Docker smoke tests. See the production readiness document for evidence and remaining deployment gates.

## 8. Scope and roadmap

This is a functioning full-stack planning prototype, not a hospital production system. Before real deployment: obtain operational/clinical approval, validate on actual aggregate volume data, add real leave/unavailability, local labor rules and rolling-hour constraints across weeks, enforce appointment duration and actual roster availability, extend migrations and add DB pooling, enterprise SSO/MFA and recovery, managed network controls and backup/restore tests, centralized logging and alerting, retention/privacy requirements, penetration test, and capacity/load testing. The current interactive solver caps active staff at 150; heavy model/optimization work is synchronous with a single computation per process; transition to distributed queued background jobs for larger workloads. No Gemini/LLM call is required for this deterministic ML/OR use case. The original deep link is replaced by administrator provisioning; no Android data export was supplied.

## 9. Project files

```
MediShift_Web/
  app/                 # FastAPI, SQL, security, ML, MILP, CP-SAT
  static/              # index.html, style.css, app.js
  tests/               # Python, JS and HTTP integration tests
  scripts/             # Reproducible solver scale benchmark
  docs/                # audit/inventory, database, cloud, validation
  # GitHub Actions: repository root .github/workflows/medishift-ci.yml
  Dockerfile
  compose.yaml
  render.yaml
  requirements.txt
  requirements-dev.txt
  run_local.py
  .env.example
```
