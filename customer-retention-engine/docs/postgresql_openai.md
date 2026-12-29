# Version 4 — PostgreSQL + OpenAI integration

## Architectural changes

SQLAlchemy Core connects to PostgreSQL through Psycopg 3. The preferred backend queries the relational tables directly (rather than reconstructing a SQLite database for each start), and XGBoost uses stored, versioned model feature vectors. No PostgreSQL connection is required to view the lightweight public demo: without the database URL, the backend explicitly reports **in-memory / non-persistent**. With a configured URL, connection/startup failures fail readiness rather than silently pretending that runs are saved.

```mermaid
flowchart TD
    A[Point-in-time Olist feature pipeline] --> B[Private local feature archive]
    C[12 approved featured cases] --> D[(PostgreSQL retention schema)]
    B -->|Local PostgreSQL only| D
    D --> E[XGBoost and native TreeSHAP]
    E --> F[LangChain policy retrieval and safeguards]
    F --> G[Optional authenticated OpenAI structured draft]
    F --> H[ROI-constrained MILP]
    E -->|Model-versioned records and SHAP rows| D
    F -->|Canonical plan| D
    H -->|Simulation and sampled actions| D
    D --> I[FastAPI dashboard and aggregate run history]
```

## Database schema

| Table | Purpose |
|---|---|
| customers | Pseudonymous case ID, scope, contact consent and feature date |
| customer_features | Typed RFM, delivery/review evidence, risk; derived snapshot details |
| model_features | Model-specific feature vectors and reference predictions |
| churn_predictions | Idempotent prediction results by case/model/model artifact SHA-256, evaluation count and timestamps |
| shap_explanations | Top ranked grouped feature contributions, linked to the prediction revision |
| retention_plans | Canonical human-advisory plan keyed by case/model/revision/policy version |
| retention_campaigns | Scenario, budget, minimum ROI, simulated net return, aggregate decision output, prospective experiment design |
| optimized_actions | Sampled solver actions from a campaign (at most 50 per existing API response), never an execution record |
| seed_versions | Idempotent versioned data seeding |

Composite primary and foreign keys include cohort scope. Scoped indexes support filtering/risk sorting. Named SQLAlchemy queries bind parameters. Startup creates only the **retention** schema and its tables, inside a transaction guarded by a PostgreSQL advisory lock. Public campaign writes deduplicate identical parameter combinations and keep the most recent 200 distinct simulations per cohort; repeated runs increment counters. This is a portfolio audit summary, not an immutable production event log. Model scores and SHAP use fitted artifacts; no retraining or new measured accuracy claim.

The original 6,756 row-level cohort is generated locally from validated artifacts. Only the original 12 featured cases can be loaded into a non-loopback PostgreSQL destination, even if a private archive is present. The 40,304-customer portfolio and full holdout results remain published only in aggregate. Raw orders, original IDs, review text and live OpenAI drafts are not persisted to the hosted database. We do not invent experiment treatment outcomes.

## Local setup

```bash
docker compose up -d postgres
python -m pip install -r requirements-render.txt
export RETENTION_DATABASE_URL=postgresql+psycopg://retention:local_dev_only@localhost:5432/retention
python -m uvicorn retention.api:app --host 127.0.0.1 --port 8000
```

Use the same environment variable in PowerShell with `$env:RETENTION_DATABASE_URL = "..." `. The Docker password is for local development only. No Docker needed for the in-memory demo. To test PostgreSQL on a **disposable** local database, set `RETENTION_TEST_DATABASE_URL` to its loopback connection string and run the test suite; tests refuse non-loopback URLs. See [SQL analytics examples](../sql/analytics.sql) for joins, CTEs, window functions and indexes. To reproduce the full local cohort, execute the existing training/packaging commands in the README; the new private gzip JSON archive replaces the old local SQLite export (legacy import is supported).

## Render configuration (existing free service)

One active free PostgreSQL instance is allowed per Render workspace; the existing MediShift free instance is shared **only at instance level**. Retention uses schema `retention`, without reading or changing MediShift objects. Shared database credentials can technically access other schemas: schema qualification is application-level separation, not least-privilege role isolation. In production use a dedicated database or separate restricted role. Both applications share the instance's storage, quotas and expiration (the existing free database expires 27 January 2027); free databases have no backups and are deleted after their grace period unless upgraded. No paid database is provisioned.

1. On the existing PostgreSQL resource in the same Singapore region, copy the **Internal Database URL** from Connect.
2. In the retention web service's Environment settings, enter `RETENTION_DATABASE_URL` as a secret value. Retain all other environment variables.
3. Save and deploy. Verify `GET /health` has `database_backend: postgresql`, `persistent: true` and 12 featured cases. Use `GET /history` after a score, plan and campaign; it reports aggregate saved history.
4. If the free PostgreSQL expires, restore from an authorized export or remove the URL to run explicitly non-persistent demo mode. Do not rely on the free database as durable production storage.

## OpenAI integration

The default public route is still deterministic LangChain + FAISS policy retrieval. OpenAI is used only for a separately requested **internal analyst draft and SHAP explanation**, with Pydantic Structured Outputs (GPT-4o mini by default, configurable with server-side `OPENAI_MODEL`). It is never free-form policy selection: the returned policy ID must match the retrieved policy; the response is limited in length, explicitly unverified, and never authorizes any offer, refund or outreach. The canonical plan is always preserved. Provider refusal, timeout or invalid output returns the canonical plan with a clear unavailable status. Historical Qwen extraction remains the measured pilot; OpenAI drafting does **not** establish improved classification or churn recall.

For live calls enter these **server-side Render environment variables**, not GitHub files or Actions secrets:

- `OPENAI_API_KEY`: your own OpenAI API project key.
- `RETENTION_OPERATOR_TOKEN`: a separate random token of at least 32 characters. Generate locally with `python -c "import secrets; print(secrets.token_urlsafe(32))"` and keep private.
- Optional `OPENAI_MODEL=gpt-4o-mini`.

After redeploy, health reports only whether both required secrets are configured; no values are exposed. The dashboard provides a clearly labeled recorded OpenAI example (OL-001, P06, generated during the 29 December 2026 live test) that does not invoke the provider. For live drafts, expand **Live OpenAI draft**, copy the value of `RETENTION_OPERATOR_TOKEN` from Render → Environment (not `OPENAI_API_KEY`), paste it into the password field, and select **Unlock live drafting (free)**. The `/operator/verify` endpoint validates it without spending an OpenAI call or consuming the request quota. The token remains only in page memory until you click Lock or reload/close the page. Calculate risk for a selected customer and click Generate live OpenAI draft. Each actual call independently revalidates the credential. The password field is cleared after verification; the server checks it using constant-time comparison. The application limits live calls to eight per rolling hour per process, with short output, timeout and zero automatic retries. A restart resets this process-local limit; set a spending limit in your OpenAI project as well. OpenAI calls can incur separate API charges. The provider receives only policy text, coarse categorical service evidence and SHAP feature names/directions, never case IDs, raw reviews, dates, exact payment values or model feature vectors. The API requests non-storage of generated completions; provider data-processing policies still apply.

Unauthorized public calls cannot invoke the paid provider. No API key is in source, UI, history, logs or GitHub. Offline contract tests mock the provider and validate authentication, returned schema, mismatch fallback and rate limit; an actual authorized OpenAI call can be checked after the operator supplies the key and token.

## Interview focus

Explain why PostgreSQL adds durable decision traceability rather than increasing ROC-AUC; discuss typed features, indexes, versioned model predictions, foreign keys, pooling, idempotent upserts, parameterized filters and transaction isolation. Explain how RAG retrieves a policy before LLM drafting, why model output is validated against the retrieved policy, and why simulated ROI is not causal uplift.
