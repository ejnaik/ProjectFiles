# Olist Retention Intelligence — AI-driven customer retention research

**Python • XGBoost • LightGBM • scikit-learn • TreeSHAP • Qwen • OpenAI API • LangChain • FAISS • PostgreSQL • SQLAlchemy • SciPy/HiGHS MILP • FastAPI • Streamlit**

This replaces the earlier telecom/synthetic complaint experiment with a fresh, evidence-led study on Olist's real anonymized purchase and review records. The application investigates whether genuine customer feedback improves prediction of future purchasing inactivity and supports human-reviewed service recovery. It is **not a production churn or marketing system**.

[Live browser dashboard](https://customer-retention-engine-zxdz.onrender.com) · [FastAPI documentation](https://customer-retention-engine-zxdz.onrender.com/docs) · [Original technical report (PDF)](docs/Olist_Retention_Engine_Technical_Report.pdf) · [Version 3 research & decision report](docs/decision_optimization.md)

## Version 4.3 — PostgreSQL persistence and automatic OpenAI drafting

- PostgreSQL via SQLAlchemy/Psycopg, with separate customer, aggregate feature, model-vector, prediction, SHAP, plan and simulated campaign/action tables. Versioned upserts retain model provenance and counts, while public history exposes aggregate campaign summaries only.
- Real database queries drive customer exploration, inference and ROI allocation. The demo remains available without a configured database, explicitly non-persistent. Local full cohort data remain private; remote databases seed only the original 12 featured examples.
- One-click customer analysis runs XGBoost, native TreeSHAP, LangChain + FAISS retrieval and a structured OpenAI draft automatically (default GPT-4o mini). Changing the customer/model immediately clears the previous result and automatically runs the selected analysis. Each plan identifies its case/model; explicit **Regenerate AI draft** requests a fresh provider response instead of a cached one. The existing server-side API key and PostgreSQL are sufficient; visitors never paste a token or key. A case/model-specific persistent cache, a daily per-input allowance and fixed global quotas bound API spending; canonical plans remain authoritative and available if the LLM is unavailable.
- [PostgreSQL and OpenAI technical/deployment guide](docs/postgresql_openai.md) · [SQL query samples](sql/analytics.sql) · [Local Docker PostgreSQL](docker-compose.yml)

## Version 3 — stronger evidence and decision science

- **6,756 searchable held-out customers in the reproducible local research build**, including the original 12 featured cases. To avoid publishing customer-level derived records without specific authorization, the public package defaults to the 12 existing features and aggregate full-cohort results. Every locally packaged case is scored by the fitted tabular XGBoost model and native TreeSHAP; only featured cases retain their additional text-model vectors.
- **12 additional model/horizon benchmarks**: logistic regression, random forest, XGBoost and LightGBM, each evaluated at 60/90/180 days on the same 11,100 training and 11,754 test customers. Training labels fully mature before evaluation. No test-driven tuning.
- **ROI-aware capacity optimization**: SciPy/HiGHS binary MILP allocates hypothetical standard and specialist internal reviews using RFM conditional value, a configurable minimum action ROI, BRL budget, specialist cap and one-action-per-person constraint. Compare with risk-only and ROI-greedy baselines. Policy eligibility derives from observable evidence; normal support is never denied by economic ranking.
- **Independent 180-day portfolio**: 40,304 actual pre-cutoff customers; 883 frequent and 6,882 recent. Compare value-first, recent-or-frequent and strict recent-and-frequent focus across 27 scenario settings. At BRL 500, base assumptions give value-first 177.41% simulated ROI (BRL 887.03 net), versus recency-only −43.66% and focused recent-or-frequent 97.35%. These are not observed returns. [Aggregate RFM benchmark](artifacts/demo/rfm_portfolio.json).
- **Experiment planning**: prospective randomized-control sample-size calculation, with assumed effects explicitly separated from actual outcomes.

| Horizon | Test repeaters | Repeat baseline AP | Random forest ROC-AUC (95% CI) | Random forest repeat AP |
|---|---:|---:|---:|---:|
| 60 days | 78 | 0.664% | 0.538 (0.476–0.601) | 0.912% |
| 90 days | 107 | 0.910% | 0.550 (0.501–0.610) | 1.169% |
| 180 days | 168 | 1.429% | 0.547 (0.504–0.586) | 1.717% |

Random forest had the highest ROC-AUC among the four fixed models at all three horizons. This exploratory comparison does **not** establish strong discrimination or a production-ready model. The original 90-day May holdout and the new January–February sensitivity experiment are distinct; the deployed scoring model is unchanged. See [all 12 benchmark results](artifacts/demo/horizon_benchmark.json) and [aggregate full-cohort campaign sensitivity](artifacts/demo/campaign_benchmark.json). The original PDF documents the initial study; the version 3 report documents all additions and limitations.

## Results at a glance

- Official Olist v2: **99,441 orders, 96,096 unique customers, 99,224 review rows and 42,687 reviews with a title or written comment**.
- 34,697 eligible customer snapshots in three separated chronological folds; 13,273 have pre-cutoff written feedback.
- A snapshot is generated 30 days after a customer's first observed purchase. The target is no subsequently placed order in the next 90 days.
- **Only 61 of 6,756 full-test customers placed another order** (0.903%). Inactivity prevalence was 99.097%. This is a particularly difficult, severely imbalanced non-contractual retention proxy.
- **Real** multilingual E5-small ONNX embeddings were computed for 13,273 reviews; genuine local **Qwen2.5-0.5B-Instruct Q4_K_M** extracted a structured issue category from 685 actual reviews, with all outputs schema-validated. No synthetic conversations, paid LLM API, or fabricated text-feature uplift.
- Measured performance is weak. The LLM is best treated as an advisory review-understanding tool, not an automatic prediction improvement.

### Full chronological holdout (same 6,756 customers)

| Variant | ROC-AUC | Repeat AP | Inactivity Recall@20% | Inactivity Precision@20% | Lift@20% | Brier |
|---|---:|---:|---:|---:|---:|---:|
| Tabular XGBoost | 0.5340 | 0.9734% | 20.0747% | 99.4083% | 1.0031× | 0.008948 |
| Tabular + TF-IDF/SVD | 0.5138 | 0.9078% | 19.9701% | 98.8905% | 0.9979× | 0.008948 |
| Tabular + E5/PCA | 0.4640 | 0.8464% | 19.9253% | 98.6686% | 0.9957× | 0.008949 |

Random repeat-ranking AP is 0.9029%; comparing minority average precision is more informative than high majority precision. Random inactivity Recall@20% is about 20%. The baseline identifies 1,344 of 6,695 inactive customers among 1,352 selected customers. No strong targeting improvement is demonstrated (lift ~1.00×). The constant training-prevalence prediction has essentially the same test Brier score. The default score is the simplest full tabular model, **for research only**, not a recommended operational targeting model.

### Matched LLM pilot (259 test written-review customers; 29 repeat purchasers)

All four models trained and evaluated on the same outcome-stratified, review-bearing pilot. The pilot includes 326 training, 100 validation and 259 test examples. It retains all rare repeaters in each text-bearing split and a seeded random sample of inactive reviewers, weighting each observation by inverse inclusion probability. Thus, the weighted test population comprises 2,720 eligible written-review customers; repeat prevalence 1.0662%. Do not compare these weighted results directly to the full cohort.

| Variant | Weighted ROC-AUC | Weighted repeat AP | Weighted inactivity Recall@20% | Lift@20% |
|---|---:|---:|---:|---:|
| Tabular XGBoost | 0.4678 | 1.1022% | 19.9554% | 0.9978× |
| Tabular + TF-IDF/SVD | 0.5361 | 1.2461% | 20.2155% | 1.0108× |
| Tabular + E5/PCA | 0.5237 | 1.2245% | 20.2155% | 1.0108× |
| Tabular + Qwen issue | 0.4500 | 1.0385% | 19.8811% | 0.9941× |

Qwen minus baseline repeat AP: **−0.0638 percentage points**, paired stratified bootstrap 95% interval **−0.4814 to +0.4025 pp** (300 draws). No reliable improvement. Weights represent the complete review-bearing group, not all customers; limits include small sample, extremely rare repeat events and no intervention outcomes.

### Independent task: review interpretation

685 of 685 local Qwen generations passed a strict category schema, but format validity is not semantic correctness. A rating-stratified diagnostic sample of 40 test reviews was semantically annotated by a single assistant before predicted categories were matched. It is **not independent expert ground truth**, and the sampling is not representative. Exact dominant-issue agreement was 40% (macro-F1 0.240). For binary actionable complaint detection: Qwen precision 100%, recall 66.7%, F1 0.800; a simple rating ≤3 baseline had F1 0.833. The low exact-category agreement and missed complaints show why LLM classifications must remain unverified suggestions for a reviewer.

The initial numeric-code prompt collapsed mostly to one category on development samples; a named-label constrained prompt was used for the final fixed pilot. The test audit was not used to tune it.

[Machine-readable metrics](artifacts/demo/metrics.json) · [Audit labels and results](artifacts/demo/llm_audit.json) · [Local timing](artifacts/demo/benchmark.json) · [Methodology](docs/methodology.md) · [Model card](docs/model_card.md)

## Architecture

```text
Olist orders + customers + payments + items + reviews
   | customer_unique_id join, point-in-time cutoff, future label
   v
Numeric features ---- TF-IDF/SVD ---- multilingual E5/PCA ---- Qwen issue
   | same split for respective matched comparison; fit transforms on train only
   v
XGBoost repeat-event probabilities --> 1-p inactivity --> native TreeSHAP
   |
   v
LangChain LCEL route --> FAISS retrieval --> policy template --> guard
   |
   v
PostgreSQL (SQLAlchemy) → FastAPI / HTML dashboard / local Streamlit
   |
   v
Policy-eligible internal review → constrained MILP + experiment planning
   |
   v
PostgreSQL model-versioned predictions / SHAP / canonical plans / bounded AI draft cache / simulation history
```

The free Render service uses seven small fitted XGBoost model artifacts and precomputed vectors for 12 featured examples. The local research build supports all 6,756 historical test cases via a derived, locally generated private gzip JSON feature archive and local PostgreSQL (legacy SQLite archive import remains supported only for local compatibility). It does not load E5 or Qwen at runtime, expose raw reviews, store original customer hashes or execute outreach. Analyzing a case executes real XGBoost inference, exact native TreeSHAP and the LCEL policy workflow in one request. The eight-category Qwen classifier remains the measured pilot. Automatic OpenAI drafting is restricted to the fixed featured cases, has no arbitrary prompt input and is separate from model evaluation. Outputs remain unverified and require human review.

The service recovery playbook is educational, **not actual Olist policy**. Contact consent is unknown; the guard forbids automated outreach, discounts, refunds and authorizations. Review text categories are model suggestions, not confirmed issues or evidence of future cancellation.

## Quick start (no dataset, GPU, or LLM key required)

Python 3.12. Create a virtual environment and install the minimal runtime.

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements-render.txt
python -m uvicorn retention.api:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/ and http://127.0.0.1:8000/docs. To enable PostgreSQL, start `docker compose up -d postgres`, set `RETENTION_DATABASE_URL` as in [.env.example](.env.example), and restart the API. The optional OpenAI setup is documented in [the deployment guide](docs/postgresql_openai.md). To run Streamlit and all tests/training, install `requirements.txt`:

```bash
python -m pip install -r requirements.txt
python -m streamlit run dashboard.py
python -m unittest discover -s tests -v
python -m retention.benchmark
```

## Reproduce the actual research

Download the official Olist v2 dataset and local model weights. All downloads are checksum-verified. Raw data, weights, individual review text, individual IDs and fitted vocabularies are excluded from version control.

```bash
python scripts/download_data.py --dest data/raw
python scripts/download_models.py --dest models
python -m retention.snapshots --raw data/raw --out artifacts/local
python -m retention.text_features bert --snapshots artifacts/local/snapshots.parquet --model-dir models/e5 --output artifacts/local/bert.npy --threads 3
```

Download a CPU build of [llama.cpp](https://github.com/ggml-org/llama.cpp/releases/tag/b13792). Start its local server (the experiment used b13792 and Qwen GGUF; adapt threads to hardware):

```bash
llama-server -m models/qwen.gguf --host 127.0.0.1 --port 8090 -t 7 -tb 8 -c 12288 -np 16 --kv-unified --no-warmup
```

In another terminal:

```bash
python -m retention.text_features llm --snapshots artifacts/local/snapshots.parquet --output artifacts/local/llm.jsonl --workers 16
python -m retention.train --scope full --snapshots artifacts/local/snapshots.parquet --cohort artifacts/local/cohort.json --bert artifacts/local/bert.npy --out artifacts/local/trained
python -m retention.train --scope pilot --snapshots artifacts/local/snapshots.parquet --cohort artifacts/local/cohort.json --bert artifacts/local/bert.npy --llm artifacts/local/llm.jsonl --out artifacts/local/trained
python -m retention.package_demo --snapshots artifacts/local/snapshots.parquet --cohort artifacts/local/cohort.json --trained artifacts/local/trained --llm artifacts/local/llm.jsonl --out artifacts/demo
python -m retention.build_cohort --snapshots artifacts/local/snapshots.parquet --trained artifacts/local/trained --llm artifacts/local/llm.jsonl --out artifacts/demo
python -m retention.horizon_benchmark --raw data/raw --work artifacts/local/horizon --output artifacts/demo/horizon_benchmark.json
python -m retention.campaign_benchmark --output artifacts/demo/campaign_benchmark.json
python -m retention.value_snapshot --raw data/raw --output artifacts/demo/rfm_portfolio.json
python -m unittest discover -s tests -v
```

The model weights, Olist archive and additional row-level derived cohort database are not shipped. The hosted demo defaults to the existing 12 examples; complete the local packaging commands to unlock the full cohort. The aggregate nine-scenario benchmark uses all 6,756 held-out customers; the independent 180-day RFM snapshot evaluates 40,304 historical customers. Only aggregate results are shipped for these full cohorts. On some systems Kaggle may require a free authenticated download; use the [official data page](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce), extract the same v2 CSV files to data/raw, and verify hashes in `metrics.json`. New downloads are checksum-verified before publication at the final path, so interrupted transfers can be retried. If the LLM extraction command fails, rerun it with the same snapshot and output path: valid cached rows are retained and unsuccessful rows retried. Embedding inference was approximately 151 s and final 685-review Qwen inference 116 s on the measured local CPU; actual runtimes vary. The package command includes the fixed qualitative audit; those labels are not training inputs. Because model generation and CPU libraries vary, exact outputs are not guaranteed on another platform.

## Dataset license and attribution

This independent non-commercial portfolio project credits Olist and collaborators for the [Brazilian E-Commerce Public Dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce), license [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). The derived Olist artifacts and report are shared under the same CC BY-NC-SA 4.0 terms; raw records are not redistributed. The actual dataset has anonymized commercial orders and reviews submitted by customers, with company identifiers replaced. The original source is not an Olist endorsement.

Encoder: [Xenova multilingual-e5-small](https://huggingface.co/Xenova/multilingual-e5-small), based on [intfloat multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small). Local generative model: [Qwen2.5-0.5B-Instruct-GGUF](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF). Refer to corresponding model license cards for independent model-weight use.

## CV-ready bullets (truthful, no unmeasured uplift)

- Engineered temporal customer inactivity models on 99,441 Olist orders, benchmarking behavioral and genuine review features.
- Benchmarked logistic regression, random forest, XGBoost and LightGBM across three horizons using leakage-safe temporal evaluation.
- Developed LangChain RAG workflows with FAISS, native TreeSHAP explanations and human-reviewed service recovery recommendations.
- Optimized simulated retention allocation using RFM value segmentation, ROI-constrained MILP and randomized experimental design.

**Author:** Ejisaya Naik · December 2026 · Independent portfolio research
