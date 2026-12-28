# Cloud deployment guide

## Design

Use a containerized web/API service and external managed PostgreSQL. The same app image serves HTML and the JSON API, so CORS and separate frontend hosting are unnecessary for this project. Database records, sessions, stored forecasts and roster drafts survive container replacement. TLS terminates at the cloud load balancer, credentials are injected from its secret store, and /health checks database connectivity. A read/write advisory lock ensures roster publication and other mutations serialize across replicas. The Render Blueprint provisions these components in the selected workspace.

## Docker + PostgreSQL development

1. Install Docker Desktop or Docker Engine with the Compose plugin.
2. Copy `.env.example` to `.env`. Replace the database password with a long randomly generated **URL-safe** value, and set ADMIN_EMAIL and a unique ADMIN_PASSWORD (at least 12 characters). Keep `.env` out of Git.
3. For a populated demo set MEDISHIFT_DEMO=1 (local only). Otherwise the new database is empty with one admin.
4. Run `docker compose up --build`. Open http://localhost:8000.
5. `docker compose down` stops services; the named database volume remains. Delete the volume only if intentionally resetting data; doing so removes stored records.

This uses a private Compose network, a persistent volume and a database health check. No database port is published to the host. The app is loopback-only using non-secure cookies for local HTTP testing.

## Managed cloud reference (Render example)

The included `render.yaml` is a free-tier portfolio Blueprint, explicitly selecting a free Docker web service and a free PostgreSQL 16 instance in Singapore. Free PostgreSQL expires after 30 days and the web service can sleep when idle. Review current provider limits before provisioning.

1. Put the extracted project into your own private Git repository; do not commit .env or the SQLite database.
2. Create a cloud web service building the included Dockerfile, and a managed PostgreSQL instance in the same region/private network. Alternatively set the blueprint path to MediShift_Web/render.yaml in the monorepo (rootDir: MediShift_Web); verify the proposed resources before creating them.
3. Configure these environment variables securely in the host UI (not source code):

| Variable | Value |
|---|---|
| DATABASE_URL | Managed PostgreSQL connection URI; internal endpoint preferred. Require TLS where supported (e.g. sslmode=require). |
| MEDISHIFT_ENV | production |
| MEDISHIFT_DEMO | 0 |
| ADMIN_EMAIL | Your authorized admin email |
| ADMIN_PASSWORD | Render-generated secret (Blueprint); otherwise unique random password, 12+ characters; bootstrap only |
| COOKIE_SECURE | 1 |
| PUBLIC_ORIGIN | Exact HTTPS origin without path; Docker CMD defaults to Render’s `RENDER_EXTERNAL_URL` when unset. |
| PORT | Set by provider or default 8000 |

4. Deploy. Configure health check at `/health`. Startup creates missing tables and an admin only if no accounts exist. If configuration is unsafe or required variables are missing, startup fails. Production requires an exact HTTPS PUBLIC_ORIGIN; API mutation clients must send that Origin. Production rejects previously seeded demo databases.
5. Confirm health returns status ok and database postgresql. Sign in, create a staff profile, import **synthetic/approved aggregate** observations, run the forecast and roster, then restart the web service and confirm SQL state persists. Test role restrictions.
6. Enable backups, database encryption, private network, rate limits, centralized logs and alerts as required. Use provider secrets management. Use Account security to rotate the bootstrap password immediately; this revokes all existing sessions. Remove ADMIN_PASSWORD from the hosting secret store after boot (restore a bootstrap secret only when initializing a new database). MFA and account recovery remain deployment gates.

Other managed platforms (AWS container service + RDS PostgreSQL; Azure container hosting + Azure Database for PostgreSQL; GCP container hosting + Cloud SQL) can use the same Docker image with the appropriate private PostgreSQL networking, database authentication and secret management. No vendor credentials or actual cloud project ID are assumed.

## Observability & scaling

- Health route validates a SQL query. Uvicorn access/startup logs and application errors go to stdout/stderr. Audit events are retained in SQL.
- A production host should collect latency, error rate, CPU, memory, database utilization, forecast model runtime and roster solver status; put alerts on failed readiness and repeated timeouts. Do not log request bodies or sensitive identifiers.
- Keep the API and model/solver workers stateless except for SQL. Current interactive forecast and MILP/CP-SAT calls execute synchronously with finite solver runtime. For larger jobs, add a Redis-backed queue / worker deployment, job status polling, object storage for large import files, a model registry, further versioned migrations and a connection pool. These are future extensions, not implemented services.
- For secure production use, complete healthcare privacy and security review, identity lifecycle, backups and disaster recovery exercises, security tests, and clinical operations validation.

The updated Dockerfile installs libgomp1 for CPU boosting and uses the compact xgboost-cpu wheel on Linux x86_64. The blueprint, Dockerfile and Compose files are deployment configurations; PostgreSQL 16.2 was executed locally, but Docker was not executed locally. The repository CI includes a Docker smoke test.
