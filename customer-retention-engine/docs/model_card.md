# Model card — Telecom churn risk, version 1.0

**Intended use:** educational portfolio and offline decision-support prototype for telecom churn triage. Not a real customer contact system or automatically authorized retention engine.

**Training source:** user-provided `train (3).csv`, 594,194 rows; `test (2).csv`, 254,655 unlabeled rows; snapshot-style telecom churn data. The supplied notebook uses GPU-based Logistic Regression, XGBoost and MLP for a Kaggle competition; this repository uses independently implemented CPU-first XGBoost. Exact original dataset provenance and redistribution terms were not independently verified. Raw data is excluded from Git.

**Models:** tabular XGBoost (recommended) and experimental XGBoost with simulated support signals. Input includes tenure, monthly and total charges, contract, payment method and services. Categorical one-hot encoding and numeric median imputation; XGBoost objective binary logistic. Demographic and household fields excluded, but indirect proxies may remain. Score probability is not independently calibrated.

**Evaluation:** full metrics and environment versions in `artifacts/demo/metrics.json`. On 118,839 held-out rows, tabular ROC-AUC 0.91488, Recall@20% 0.63091; augmented Recall@20% 0.63031. Delta −0.060 percentage points, 95% paired bootstrap interval crosses zero. Fairness diagnostics in JSON measure independent within-group 20% retrieval, not a global contact policy or proof of equitable treatment.

**Limitations:** no genuine support text, snapshot dates, actual eligibility data, customer treatment/outcomes or analyst timings. Synthetic support features cannot prove real LLM value. Optional live LLM and external embeddings require configured endpoints and authorization; not exercised in this delivery. Dashboard cases are fictional. Expected deployment drift, score calibration, fairness, temporal data quality, privacy and policy accuracy need validation. No automated actions. Predictions are associations.

**Data handling:** no raw CSVs or actual customer text in the project. Remote calls are explicit opt-in and configured with environment secrets. Basic masking isn't enough to guarantee anonymization. Cache stores parsed support signals keyed by text digest, still treat it as sensitive. Joblib files must only be loaded from trusted sources.

**Recommended next step:** obtain historical support data and labels with valid time cutoff; establish chronological splits, compare rule/LLM extractors, assess real uplift and run a controlled analyst time study. Review dataset terms before public redistribution of trained artifacts.
