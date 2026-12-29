# Version 4.3 — PostgreSQL + automatic OpenAI integration

## Architectural changes

SQLAlchemy Core connects to PostgreSQL through Psycopg 3. The preferred backend queries the relational tables directly (rather than reconstructing a SQLite database for each start), and XGBoost uses stored, versioned model feature vectors. No PostgreSQL connection is required to view the lightweight public demo: without the database URL, the backend explicitly reports **in-memory / non-persistent**. With a configured URL, connection/startup failures fail readiness rather than silently pretending that runs are saved.

```mermaid
flowchart TD
    A[Point-in-time Olist feature pipeline] --> B[Private local feature archive]
    C[12 approved featured cases] --> D[(PostgreSQL retention schema)]
    B -->|Local PostgreSQL only| D
    D --> E[XGBoost and native TreeSHAP]
    E --> F[LangChain policy retrieval and safeguards]
    F --> G[Automatic bounded OpenAI structured draft]
    G -->|Validated draft cache and attempt ledger| D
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
| openai_draft_attempts | Persistent capped attempt ledger and validated, separately labeled AI draft cache |
| seed_versions | Idempotent versioned data seeding |

Composite primary and foreign keys include cohort scope. Scoped indexes support filtering/risk sorting. Named SQLAlchemy queries bind parameters. Startup creates only the **retention** schema and its tables, inside a transaction guarded by a PostgreSQL advisory lock. Public campaign writes deduplicate identical parameter combinations and keep the most recent 200 distinct simulations per cohort; repeated runs increment counters. This is a portfolio audit summary, not an immutable production event log. Model scores and SHAP use fitted artifacts; no retraining or new measured accuracy claim.

The original 6,756 row-level cohort is generated locally from validated artifacts. Only the original 12 featured cases can be loaded into a non-loopback PostgreSQL destination, even if a private archive is present. The 40,304-customer portfolio and full holdout results remain published only in aggregate. Raw orders, original IDs and review text are not persisted to the hosted database. The separate, bounded AI ledger caches only validated internal draft/explanation text, provider model and a digest of the input; the canonical plan table remains authoritative. We do not invent experiment treatment outcomes.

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

The dashboard has an **Analyze customer & generate plan** button; changing the selected customer or model automatically clears the previous result and runs the analysis after a short debounce. All returned plans identify their exact case and model. An explicit **Regenerate AI draft** action POSTs to /retention-plan with use_openai and force_refresh true, bypassing its cache for a new provider call. The ordinary analysis route only reuses a cache entry for that exact revision/input. Late responses from previous selections are discarded. POST /analyze runs model inference and exact native TreeSHAP, retrieves the eligible policy in LangChain + FAISS, persists the canonical plan, and automatically requests (or reuses) a structured OpenAI internal draft. The result is accompanied by a specific status: generated, cached, unconfigured, unavailable, limit, cooldown, busy, or not featured. There is no operator credential field or browser storage. Legacy POST /score and POST /retention-plan (canonical unless use_openai is true) remain available.

The existing server-side environment needs only OPENAI_API_KEY and RETENTION_DATABASE_URL for automatic drafting; OPENAI_MODEL (default gpt-4o-mini) is optional. Never put the API key in GitHub or the dashboard. The unused legacy operator token is not read by the application. With no configured key or no persistent PostgreSQL ledger, analysis still works and returns the canonical policy without a provider call.

**Bounded paid demo.** Public visitors can initiate requests for only the 12 published featured cases and their fixed, available model choices, not arbitrary inputs. A versioned digest includes the model artifact, exact coarse evidence, policy, prompt revision and provider. Normal requests reuse the latest validated draft for the exact case and model; cache hits still work when the budget is exhausted. Explicit regeneration bypasses the cache, updates it with the latest successful draft, and never presents an old draft as a new response. The isolated PostgreSQL ledger uses an advisory transaction lock to reserve attempts before network calls, ensuring duplicates/concurrent requests and service restarts cannot reset the budget. Limits: 24 new attempts per UTC calendar day, 100 lifetime attempts per retained database, at most 6 attempts per digest per UTC day (not a lifetime cap for one customer), a 30-second cooldown following a failed call, and 2 concurrent recent reservations. A successful regeneration can run again immediately within these quotas. The lifetime budget does not reset without an intentional administrator action; avoid deleting this ledger. Failed/time-out calls count. These are application call-count limits, not a dollar guarantee; use a dedicated OpenAI project and monitor its spending. The provider uses bounded output (350 tokens), a 15-second timeout and zero automatic retries. Unconfigured credentials, exhausted quota, invalid output, refusal or transient failures fall back to the canonical policy.

OpenAI receives only the fixed illustrative policy, coarse categorical service evidence and SHAP feature names, directions and coarse contribution-strength bands, never case IDs, raw reviews, dates, exact payments or vectors. Strict Pydantic Structured Outputs must return the exact retrieved policy ID and bounded draft/explanation strings. Only those validated text fields and model name are stored in the separate cache, not the prompt or authoritative plan. The provider request opts out of storing completions. Output remains unverified, and no outreach, refund or offer is authorized or executed. Historic Qwen extraction remains the measured pilot; OpenAI drafting does not establish improved classification, retention uplift or churn recall.

The fixed recorded example has been removed; the dashboard only displays the selected customer/model’s current plan and explanation. Tests mock the provider and use disposable PostgreSQL to verify separate customer caches, repeated forced regeneration, atomic reservations, persistent cache hits after restart, limits, invalid-policy fallback, automatic customer switching, and no credentials required in the browser. Actual live generation requires an active API account and current quota.

## Interview focus

Explain why PostgreSQL adds durable decision traceability rather than increasing ROC-AUC; discuss typed features, indexes, versioned model predictions, foreign keys, pooling, idempotent upserts, parameterized filters and transaction isolation. Explain how RAG retrieves a policy before LLM drafting, why model output is validated against the retrieved policy, and why simulated ROI is not causal uplift.
