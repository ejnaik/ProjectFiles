# Technical methodology and extension plan

## Problem formulation
Given a customer snapshot, estimate the probability of churn. The business has a finite contact capacity of 20% of the scored base. Rather than optimizing ordinary accuracy, rank scores descending and select the first K = ceil(0.2N) customers; ties are resolved by customer ID (never used as a predictive feature). Recall@20% is true churners in this set divided by all true churners in the holdout. Precision@20% is churners in the contact pool divided by K. Lift divides precision by overall churn prevalence. A random ranking captures roughly 20% of churners, so 63.09% capture is about 3.15× random at this budget.

PR-AUC is average precision on the full precision-recall curve; ROC-AUC measures ranking quality across thresholds. Brier measures squared probability error, not proof that the probability is calibrated. A quantile-based high tier (validation 80th percentile) approximates the budget; a medium tier is validation 50th–80th percentile. Live operations must recompute a batch ranking to enforce capacity exactly.

## Leakage and experiments
- No ID, target encoding, churn flag, age status, gender or household fields are passed to XGBoost.
- Fit one-hot encoder and median imputer solely on the training split. Unknown categories are ignored.
- Partition all labeled customers 60/20/20 using a fixed stratified seed, tune early stopping only on validation. Baseline and augmented models use identical rows and hyperparameters.
- Mock support notes depend on contract, internet, tenure/service and charges plus RNG. The target is not read by generation. This is a demonstration of integration, not an independent empirical support signal.
- Paired bootstrap resamples the same holdout rows for both competing models; the percentile interval estimates sampling variation in the ranking metric difference. No real LLM uplift or causal effect is inferred.
- No date information means temporal leakage cannot be fully assessed. Actual deployment requires genuine pre-cutoff snapshots, later churn labels, and chronological validation.

## Explainability
TreeSHAP returns additive contributions in log-odds. One-hot encoded columns are summed back to source features. Base log-odds + sum(SHAP) = logit(score) for the trees actually used by the early-stopped predictor. The unit test validates probability reconstruction. A positive contribution raises the model score relative to its base; it is not a causal explanation of churn.

## RAG and guardrails
Policy retrieval is restricted by risk band, opt-out and policy-specific eligibility before results are used. Cancellation intent is routed only to respectful cancellation assistance, and unresolved issues prioritize service or billing review. Discount eligibility requires consent, high risk, month-to-month, tenure >= 6 months, known prior-offer interval >=30 days, and no unresolved issue/cancellation. Medium-risk customers cannot receive monetary offers. Policy selection is validated again and canonical actions/amounts come only from the fictional playbook. Human review is mandatory before outreach. No action executes automatically. Real deployments must read verified account facts instead of trusting user input or extracted issue flags. Support text is untrusted; LLM draft insights are not authorization.

## Measuring actual business impact
**Prediction experiment:** obtain time-stamped support logs and future churn labels. Compare baseline vs LLM feature model on same chronological holdout with Recall@20%, PR-AUC, calibration and confidence intervals; compare offline heuristics vs LLM separately. Audit extraction against double-labeled samples, measuring per-field precision/recall, ordinal agreement, and failure rate.

**Analyst triage experiment:** randomly assign comparable cases to existing manual workflow vs agent-assisted workflow (balanced on risk tier and issue type). Log start/end, reviewer edits, policy violations, acceptance and escalations. Report median and p90 completion time, paired or stratified bootstrap uncertainty, and policy-compliance rates. Automated workflow latency, separately measured in this repository, is NOT analyst time saved.

**Intervention experiment:** randomized eligible customers to business-as-usual versus approved retention treatment; use an intention-to-treat churn outcome over a defined follow-up horizon. Measure incremental churn reduction, incremental profit, offer cost, complaint rate and opt-outs. Risk ranking is not treatment-uplift modeling: high-risk customers are not automatically the most persuadable. Only after treatment data is available consider uplift/causal models and offer optimization.

## Production checklist
Authentication/RBAC, encrypted transport, consent service, secrets manager, PII redaction and data retention controls, strict audit logging, human approvals, validated policy versioning, dataset lineage, calibration and drift monitoring, latency/rate limits, model registry, rollback, fairness slice evaluation, intervention experiment and cost/privacy review are required before deployment.
