# Olist Retention Intelligence — AI-driven customer retention research

**Python • XGBoost • scikit-learn • TreeSHAP • multilingual E5 • Qwen • LangChain • FAISS • FastAPI • Streamlit**

This replaces the earlier telecom/synthetic complaint experiment with a fresh, evidence-led study on Olist's real anonymized purchase and review records. The application investigates whether genuine customer feedback improves prediction of future purchasing inactivity and supports human-reviewed service recovery. It is **not a production churn or marketing system**.

[Live browser dashboard](https://customer-retention-engine-zxdz.onrender.com) · [FastAPI documentation](https://customer-retention-engine-zxdz.onrender.com/docs) · [Technical project report (PDF)](docs/Olist_Retention_Engine_Technical_Report.pdf)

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
FastAPI / HTML dashboard / local Streamlit / human review
```

The free Render service uses seven small fitted XGBoost model artifacts and precomputed feature vectors for 12 anonymized historical cases. It does **not** load the E5 or Qwen model at runtime, expose raw reviews, store original customer hashes, execute outreach, or make paid remote calls. Selecting a case executes real XGBoost inference and exact native TreeSHAP; the LCEL policy workflow executes on demand. The eight-category text classifier is only measured in the matched pilot. Optional private live draft generation is available through `RetentionAgent.optional_llm_draft` with an explicitly authorized OpenAI-compatible model endpoint; its draft is unverified and human-reviewed.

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

Open http://127.0.0.1:8000/ and http://127.0.0.1:8000/docs. To run Streamlit and all tests/training, install `requirements.txt`:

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
python -m unittest discover -s tests -v
```

The model weights and Olist archive are not shipped. On some systems Kaggle may require a free authenticated download; use the [official data page](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce), extract the same v2 CSV files to data/raw, and verify hashes in `metrics.json`. New downloads are checksum-verified before publication at the final path, so interrupted transfers can be retried. If the LLM extraction command fails, rerun it with the same snapshot and output path: valid cached rows are retained and unsuccessful rows retried. Embedding inference was approximately 151 s and final 685-review Qwen inference 116 s on the measured local CPU; actual runtimes vary. The package command includes the fixed qualitative audit; those labels are not training inputs. Because model generation and CPU libraries vary, exact outputs are not guaranteed on another platform.

## Dataset license and attribution

This independent non-commercial portfolio project credits Olist and collaborators for the [Brazilian E-Commerce Public Dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce), license [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). The derived Olist artifacts and report are shared under the same CC BY-NC-SA 4.0 terms; raw records are not redistributed. The actual dataset has anonymized commercial orders and reviews submitted by customers, with company identifiers replaced. The original source is not an Olist endorsement.

Encoder: [Xenova multilingual-e5-small](https://huggingface.co/Xenova/multilingual-e5-small), based on [intfloat multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small). Local generative model: [Qwen2.5-0.5B-Instruct-GGUF](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF). Refer to corresponding model license cards for independent model-weight use.

## CV-ready bullets (truthful, no unmeasured uplift)

- Engineered temporal customer inactivity models on 99,441 Olist orders, benchmarking behavioral and genuine review features.
- Evaluated XGBoost, multilingual embeddings and Qwen complaint extraction using chronological holdouts, ablations and bootstrap uncertainty.
- Developed LangChain RAG workflows with FAISS, native TreeSHAP explanations and human-reviewed service recovery recommendations.
- Deployed FastAPI inference and interactive dashboards on Render, validating leakage safeguards and model attribution consistency.

**Author:** Ejisaya Naik · December 2026 · Independent portfolio research
