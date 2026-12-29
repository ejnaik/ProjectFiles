# AI-Driven Customer Retention & Churn Engine

**A working telecom churn risk and retention decision-support system.** It ranks customers under a limited contact budget, explains individual scores with TreeSHAP, and generates human-reviewable, policy-grounded recommendations through a LangChain workflow. The optional LLM performs strict structured support-log extraction and draft insight generation; eligibility, offer amounts and actions remain deterministic.

[Quick start](#quick-start) · [Results](#measured-results) · [Architecture](#architecture) · [Reproduce](#reproduce-training-and-score-new-customers) · [LLM mode](#optional-llm-mode)

## Measured results

Two XGBoost models trained on **all 594,194 labeled records** in the supplied telecom dataset, using an identical stratified 60/20/20 train/validation/holdout split. The holdout contains 118,839 customers and 26,763 churners. Both models exclude customer ID, gender, senior status and household attributes.

| Held-out metric | Tabular XGBoost | XGBoost + simulated support signals |
|---|---:|---:|
| ROC-AUC | 0.91488 | 0.91490 |
| PR-AUC (average precision) | 0.74846 | 0.74865 |
| Recall @ top 20% | **63.09%** | 63.03% |
| Precision @ top 20% | 71.04% | 70.97% |
| Lift @ top 20% | 3.155× | 3.152× |
| Churners captured (23,768 prioritized customers) | 16,885 | 16,869 |
| Brier score (lower is better) | 0.09608 | 0.09607 |

Augmented minus baseline Recall@20%: **−0.060 percentage points** (relative change −0.095%; paired customer bootstrap 95% CI from −0.182 to +0.065 pp, 150 replicates). A statistically credible improvement was **not demonstrated**. The recommended scoring model is the tabular model. The augmented model is included to showcase the integration and enable replication with real logs.

> Data limitation: the provided CSVs have no historical support conversations, event timestamps, or retention treatment outcomes. Support text used for this experiment is simulated exclusively from observable customer attributes and randomness, never the churn label. Offline extraction is a deterministic rule-based mock, not an LLM. Neither real LLM feature lift nor manual triage-time reduction has been measured. The demo is not a production deployment.

The unlabeled test CSV (254,655 customers) was successfully batch-scored; it cannot be used to report accuracy. A warm CPU benchmark over 36 calls (12 fictional cases × 3 repeats) measured 62.38 ms median end-to-end scoring + SHAP + plan and 270.59 ms p90; agent-only median was 1.71 ms. These are local machine timings, not measured analyst productivity savings. See [benchmark](artifacts/demo/benchmark.json). See [model card](docs/model_card.md), [methodology](docs/methodology.md) and the machine-readable [metrics](artifacts/demo/metrics.json).

**[Download the six-page project report (PDF)](docs/Customer_Retention_Engine_Project_Report.pdf)** — includes a worked Recall@Top-20% example, holdout calculations, model comparison and deployment details.

## Hosted portfolio demo

**[Open the live dashboard](https://customer-retention-engine-zxdz.onrender.com)** · [API documentation](https://customer-retention-engine-zxdz.onrender.com/docs)

The Render browser dashboard serves the same trained XGBoost models, TreeSHAP
explanations, FAISS retrieval, and LangChain retention workflow from one FastAPI
service; it uses a lightweight HTML interface to fit the free compute plan.
The original Streamlit dashboard remains available locally.

The public demo only permits the twelve bundled fictional scenarios, does not
execute retention actions, and disables remote model calls. The optional
LangChain ChatOpenAI integration is available when running privately with the full
dependencies and an explicitly authorized key.

## Quick start

**Python 3.11 or 3.12** (verified using Python 3.12). Unzip the project, open a terminal in `customer-retention-engine`, and run:

```bash
python -m venv .venv
# Windows PowerShell:
# .venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate
python -m pip install -r requirements-tested.txt
```

Start the backend in terminal 1:
```bash
python -m uvicorn retention.api:app --host 127.0.0.1 --port 8000
```
Open the [browser dashboard](http://127.0.0.1:8000/) or [Swagger UI](http://127.0.0.1:8000/docs) to explore the API.

Start the dashboard in terminal 2 (activate the same environment):
```bash
python -m streamlit run dashboard.py
```
Open [Streamlit](http://localhost:8501). Select a fictional customer ID, inspect the risk and SHAP chart, then click **Generate retention plan**. Switch between recommended tabular and experimental augmented models.

Use `requirements.txt` for compatible dependency ranges when retraining on another supported environment. The tested versions are recommended for the included fitted preprocessors.

The included losslessly gzip-compressed XGBoost model JSONs, fitted preprocessing artifacts and twelve fictional scenarios mean **no dataset download, GPU, or paid LLM key is needed to run the default demo**. Remote LLM mode is opt-in. Do not load joblib artifacts from untrusted sources.

### Run tests
```bash
python -m unittest discover -s tests -v
```
All 16 integration tests passed in the revised project. Test coverage includes LangChain structured JSON parsing, the monitor-only no-LLM route, SHAP additivity, deterministic top-20% metrics, timestamp filtering, target-blind simulation, API schema validation, high/medium/low routing, opt-outs, cancellation, discount safeguards and a mocked LLM failure/selection. The included GitHub Actions workflow is a template for a standalone repository; in this monorepo it remains inside the project folder.

## Architecture

```mermaid
flowchart TD
  A[Customer snapshot] --> C[Train-only preprocessing]
  B[Historical support notes] --> D[Pre-cutoff filtering + redaction]
  D --> E[Optional LLM structured extraction / offline mock]
  E --> F[Pydantic validated support features]
  F --> C
  C --> G[XGBoost risk score]
  G --> H[Grouped TreeSHAP drivers]
  G --> I[Risk tier + consent check]
  H --> I
  I -->|High| J[Priority human review]
  I -->|Medium| K[Non-monetary review]
  I -->|Low or opt-out| L[Monitor only]
  J --> M[FAISS retrieval + eligibility filters]
  K --> M
  L --> M
  M --> N[Optional LLM policy selection and draft insight]
  M --> O[Deterministic policy guardrail]
  N --> O
  O --> P[FastAPI / Streamlit human-reviewable plan]
```

### Why the LLM matters here
Traditional ML predicts churn from structured records. Unstructured customer messages, however, can express frustration, evolving cancellation intent or several overlapping issues. The optional LLM converts such language into a **strict** structured schema (sentiment, urgency, issues, unresolved status). The LLM can also select from retrieved eligible policies and draft natural-language risk commentary. It does not calculate churn probability or invent offers. Deterministic rules validate every policy selection, and canonical offer text/amounts are rendered from policy documents.

The default FAISS index uses normalized TF-IDF vectors and inner-product search (cosine similarity), with explicit support issue priority and eligibility constraints. This is local vector retrieval, not dense semantic embeddings. An optional remote embedding backend is implemented in `retrieval.Playbook(embedding='remote')` for authorized deployments. The shipped API uses local TF-IDF by default.

## Reproduce training and score new customers

Original competition files are not redistributed in the GitHub-ready archive. Copy your supplied training and test files into `data/raw/` (git-ignored). The original notebook's GPU modeling strategy inspired the XGBoost approach; this project's CPU-first split, preprocessing, support feature generation and evaluation are independent implementations suitable for serving.

```bash
python -m retention.train --train "data/raw/train (3).csv" --out artifacts/local
# Use --sample 50000 for a quick rehearsal, or --device cuda on a supported GPU.
python -m retention.score_batch --test "data/raw/test (2).csv" --artifacts artifacts/local --out artifacts/local/test_scores.csv
```

To serve your newly trained artifacts, set `RETENTION_ARTIFACT_DIR` to their directory before starting the API:
```powershell
$env:RETENTION_ARTIFACT_DIR = "artifacts/local"
```
Linux/macOS: `export RETENTION_ARTIFACT_DIR=artifacts/local`.

The scoring command produces `id,churn_probability,priority_rank`. Do not publish raw customer files, support notes, model extraction caches or individual real-customer predictions. Demo artifacts are included for a reproducible portfolio demonstration; check your dataset/model redistribution rights before making the repository public.

### Use genuine support logs

Supply CSV columns `id,event_time,as_of,text`. The cutoff must be the actual prediction snapshot date and precede the label horizon. Multiple support messages can be provided, with one common cutoff per customer. The ingestion function filters `event_time < as_of` and combines up to three recent notes. The supplied Kaggle-style tabular dataset lacks dates, so you must supply trustworthy alignment before claiming production performance.

```bash
python -m retention.train --train data/raw/train.csv --logs data/raw/support_logs.csv --out artifacts/local
```

For a real validation, replace random splits with chronological train/validation/test windows, define a churn horizon, validate consent and update target definitions. If customers appear across multiple snapshots, group splits by customer/time to prevent leakage. See model card.

## LangChain workflow (beginner-friendly)

The orchestration in `retention/agent.py` is a short LCEL pipeline:
```python
from langchain_core.runnables import RunnableLambda

chain = (
    RunnableLambda(route)      # high, medium, low or blocked
    | RunnableLambda(review)   # plain Python if/else routing
    | RunnableLambda(retrieve) # FAISS policy lookup
    | RunnableLambda(draft)    # optional LLM, skipped for monitor-only
    | RunnableLambda(validate) # deterministic policy guardrails
)
result = chain.invoke(customer_context)
```
Every function receives the previous dictionary and returns the updated dictionary. The final validation function returns the plan. There are no graph nodes or graph-specific APIs to learn.

For LLM calls, `retention/llm.py` uses the familiar LangChain pattern:
```python
chain = prompt | model | parser
output = chain.invoke(inputs)
```
The prompt uses `ChatPromptTemplate`, the provider model uses `ChatOpenAI`, and the output is checked by `PydanticOutputParser`. We install the focused `langchain-core` and `langchain-openai` packages rather than the larger agent framework. Local template mode still works with no API key.

## Optional LLM mode

An OpenAI-compatible chat-completions endpoint is supported. Choose a model that supports JSON object output. Set credentials as environment variables (do not commit them).

PowerShell:
```powershell
$env:OPENAI_API_KEY = "YOUR_KEY"
$env:LLM_MODEL = "YOUR_JSON_CAPABLE_MODEL"
# Optional for another authorized OpenAI-compatible endpoint:
# $env:LLM_BASE_URL = "https://your-authorized-provider/v1"
```
macOS/Linux: use `export OPENAI_API_KEY=...` and `export LLM_MODEL=...`.

- For live plan generation, enable the Streamlit toggle or set `use_llm:true` in the `/retention-plan` request.
- For LLM-extracted features, run a bounded pilot with authorized logs; costs/latency depend on the number of unique support transcripts:
```bash
python -m retention.train --train data/raw/train.csv --logs data/raw/support_logs.csv --sample 1000 --extractor llm --allow-remote --out artifacts/local
```
- Remote extraction uses strict Pydantic validation, bounded note length, minimal redaction and a digest-keyed local feature cache. It raises on failure, instead of silently mixing LLM and mock features. Never use genuine customer transcripts with a remote service without explicit authorization and appropriate privacy controls. The demo's live plan toggle sends structured drivers and approved policy documents, not raw text.
- LLM-supported artifacts require `allow_remote_extraction:true` for inference. The demo queue is disabled for them to avoid accidental bulk external calls; use the individual API. The default dashboard is intended for included offline artifacts.
- Actual remote LLM calls were not exercised; test cases use fake chat models to exercise the real LangChain prompt-and-parser pipeline and mock structured outputs. The default template path and policy retrieval were executed end to end.

## Render configuration

For a single free web service, point Render at this project directory:

- Runtime: Python; Python version: 3.12.10
- Build: `pip install -r requirements-render.txt`
- Start: `python -m uvicorn retention.api:app --host 0.0.0.0 --port $PORT --workers 1`
- Health check: `/health`
- Set `RETENTION_PUBLIC_DEMO=1`, `RETENTION_NATIVE_TREESHAP=1`, `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, and `MKL_NUM_THREADS=1`.

Native XGBoost exact TreeSHAP contributions avoid importing the larger separate
SHAP runtime on the 512 MB free instance. The full local workflow still uses the
SHAP library. The model files are gzip-compressed for source control and loaded
directly by XGBoost, preserving their exact original bytes. Free services may have
cold starts.

## API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Models loaded, policy version |
| GET | `/metrics` | Held-out model evaluation |
| GET | `/customers?model=tabular` | Rank fictional cases |
| GET | `/customers/{id}` | Demo customer snapshot |
| POST | `/score` | Risk and grouped SHAP |
| POST | `/retention-plan` | Score + grounded action, citations and trace |

Example:
```python
import httpx
base = "http://127.0.0.1:8000"
case = httpx.get(base + "/customers/1001", trust_env=False).json()
result = httpx.post(base + "/retention-plan", json={"case": case, "model": "tabular", "use_llm": False}, trust_env=False).json()
print(result["risk"]["score"], result["plan"]["action"])
```

No endpoint executes offers or contacts customers. The included FastAPI server is a local demo, not an authenticated production API.

## Project layout

```text
customer-retention-engine/
├── retention/          # Annotated feature, train, inference, agent & API modules
├── dashboard.py        # Streamlit dashboard over FastAPI
├── web/                # Lightweight hosted browser dashboard
├── policies/           # Fictional approved policy playbook
├── data/demo_cases.json # 12 original, fictional customers for demos
├── artifacts/demo/      # Trained models, preprocessors and metrics
├── docs/                # Methodology, model card and interview guide
├── notebooks/           # Walkthrough notebook
├── tests/               # Integration and safety tests
├── .github/workflows/   # Continuous integration
└── requirements*.txt
```

## Suggested resume wording (based on demonstrated results)

**AI-Driven Customer Retention & Churn Engine** | Python, XGBoost, SHAP, LangChain, FAISS, FastAPI, Streamlit
- Built and evaluated an end-to-end churn model on 594K labeled telecom records, achieving 0.915 ROC-AUC and 63.1% Recall@Top-20% on a 118.8K-customer holdout.
- Developed a LangChain + FAISS workflow translating TreeSHAP drivers into policy-grounded retention plans, with structured optional LLM extraction, eligibility guardrails, FastAPI serving and interactive Streamlit triage.
- Designed a paired support-feature ablation and uncertainty analysis; documented synthetic-log limitations and prerequisites for real-world uplift validation.

Do not claim an improvement from LLM extraction or reduced manual triage time until a real controlled evaluation is completed.
