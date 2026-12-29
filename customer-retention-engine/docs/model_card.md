# Model card — Olist inactivity research

**Intended use:** educational comparison of traditional, encoder and LLM-extracted features, historical ranking and review-based service recovery suggestions. **Not intended for:** production customer targeting, automated customer contact, monetary decisions, confirmed churn, credit, or causal claims.

Data: Olist v2 (CC BY-NC-SA 4.0), 99,441 placed orders. One 30-day snapshot per observed customer. Prediction target: absence of placed orders in the subsequent 90 days. Temporal cutoffs and future-label maturation gaps. Raw customer IDs and reviews not redistributed.

Baseline full test ROC-AUC 0.534, repeat AP 0.9734% vs random 0.9029%, inactivity Recall@20% 20.0747%, lift 1.0031x. The constant prior Brier is similar. TF-IDF and E5 do not improve full-test AP. Four-way weighted pilot on review-bearing subset: Qwen issue AP 1.0385% vs matched tabular 1.1022%; paired CI crosses zero. No reliable uplift. Very small trees are a consequence of validation early stopping; do not imply model sophistication improves data signal.

Qwen classification: 685 real responses parsed; format validity does not prove semantic validity. Exact issue agreement on 40 rating-stratified test cases 40%, actionable complaint F1 0.800 versus rating rule 0.833. Single assistant annotation, nonrepresentative sample. This strongly limits any automated complaint routing. Public suggestions must be verified by human review.

The label is a non-contractual inactivity proxy and the dataset has few repurchasers, truncated history, unknown activity outside the marketplace, unknown contact consent, missing written feedback, and no intervention results. Source payment/item timestamps are assumed order-time; causal delivery and review gating is performed. No fairness guarantee despite excluding demographics and identifiers.

Operational requirements before deployment at a real business: new time-stamped longitudinal data, independent expert complaint labels, out-of-time recalibration, capacity/cost-aware metrics, subgroup audits, a legally approved policy base, opt-in verification, and randomized retention treatment experiments.

Version 3: the same deployed 90-day tabular model now supports all 6,756 held-out cases in the local research build (public package defaults to 12 examples). The 12 original featured cases preserve their available text models. An independent fixed-hyperparameter 60/90/180-day benchmark does not replace the deployed model. Internal allocation is scenario-based only; neither treatment outcomes nor validated causal effects exist. See [version 3 report](decision_optimization.md).

The ROI-aware decision module uses an assumed RFM value proxy and per-action minimum ROI, not model-derived treatment propensity. The separate 180-day pre-cutoff portfolio does not use the 30-day predictive model. Published portfolio results contain aggregate statistics only. Required service support is independent of discretionary capacity prioritization.

Version 4.3: PostgreSQL persistence records model revisions and grouped SHAP explanations without altering model performance. OpenAI drafting is automatic for featured cases with a persistent bounded case/model-specific cache and explicit fresh generation, separate from measured Qwen features, and never overrides the canonical policy. See [deployment and security notes](postgresql_openai.md).
