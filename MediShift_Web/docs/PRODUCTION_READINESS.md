# MediShift v1.4.0 — production hardening and release checklist

MediShift is a deployable **portfolio/staging** application. It is not a clinically validated hospital product. No real patient-level data should be entered. The web project is independent of the original Android versions.

## Changes in this release

- Strict configuration validation: production requires PostgreSQL, an exact HTTPS origin, secure cookies and demo disabled. A seeded demo database cannot boot in production. Non-HTTPS or mismatched mutation origins are rejected.
- Request-size limit for streaming/chunked JSON as well as Content-Length. Validation responses omit raw inputs (including passwords). HSTS, CSP, frame protection and no-store responses.
- Password change revokes all sessions. Admin can deactivate/reactivate other accounts; deactivation revokes sessions; inactive staff cannot sign in. Password hashes use PBKDF2; session tokens stored hashed. No credentials committed other than labeled synthetic/test fixtures and placeholders.
- Versioned schema migration tracking, unique staff-account link, indexes, PostgreSQL connect/statement/lock timeouts and repeatable-read snapshots. Serialized mutations preserve roster publication rules.
- One forecast/roster computation per process, explicit 503 and Retry-After while busy; bounded history retention, fixed seven-day solver horizon, 150 active-staff interactive cap. No false asynchronous job queue.
- Root-level GitHub Actions compiles, runs the SQLite and PostgreSQL test matrix, real HTTP and browser checks, and a Docker build/readiness job. Dependencies pinned for Python 3.12. Compose restricts container capabilities and binds only the loopback web port.
- Maintains XGBoost, LightGBM, SARIMA, Ridge, gradient boosting, seasonal baseline and ensembles; actual dual CP-SAT / SciPy MILP solving. Forecasts inform manager-entered requirements, not automatic clinical staffing ratios.

## Local run

From the repository root:

```bash
cd MediShift_Web
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
python -m pip install -r requirements.txt
python run_local.py
```

Open http://127.0.0.1:8000 and use the demo credentials offered by the interface. Do not use this database for production.

## Deployment procedure (staging first)

1. Create an empty managed PostgreSQL database and provision the Docker web service from this subdirectory. Set the production environment variables in the hosting provider's secret UI; see CLOUD_DEPLOYMENT.md. No account or paid cloud resource has been provisioned in this release.
2. Configure a trusted HTTPS load balancer, private database, HTTPS origin and secure cookies. Configure the reverse proxy with body-size, request-timeout, connection and IP-rate limits. Restrict DB access, encryption and backups. Do not expose PostgreSQL publicly.
3. Back up existing DB before app upgrade; schema v2 migration fails safely if duplicate staff links or unknown versions exist.
4. Verify /health, initial login, password rotation, role restrictions, credential revocation, forecast training, solver comparison, and persistence after restart. For production API POST/PATCH/PUT send the exact configured Origin header and JSON; the browser does this automatically.
5. Run the browser and container CI jobs; do not promote a failed build. Run staging restore/load tests, provider vulnerability scans and incident response drills. Configure monitoring, audit-log retention, SSO/MFA and account recovery. Use approved aggregate demand only.
6. Before hospital operation, get institutional privacy, operational and clinical approvals. Validate forecasting on genuine aggregate history, validate labor rules, hard leave/availability and clinical staffing standards. Implement additional compliance, access, and data retention requirements. The current model is intentionally illustrative.

## Evidence and known limits

- Local Python 3.12 with pinned ML/OR libraries; PostgreSQL 16.2 from a disposable local instance. Current tests include real model fits, solver verification, auth, authorization, freshness, publication, migrations, request hardening, password rotation and revocation.
- 27/27 Python tests on SQLite and 27/27 on PostgreSQL, 21/21 frontend assertions, real Uvicorn HTTP demo (56/56 configured slots for both solvers), and production-mode PostgreSQL startup passed. See docs/verification for logs.
- Local verification logs record runs, not production performance. The 24-run synthetic benchmark in SOLVER_UPGRADE.md is preserved from v1.3.0.
- Docker and headless Chromium could not run in this workspace (Docker unavailable; browser CDN download denied). Root CI runs them on an Ubuntu runner if Actions is enabled. A managed service, TLS certificate, domain, backups, availability, performance, threat model, and compliance are not yet validated.
- For higher throughput, scale with a distributed queue and database pooling; the current admission limit is per process. An external proxy rate limiter and shared limits are essential before public exposure.
