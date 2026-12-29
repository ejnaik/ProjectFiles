# Research methodology

## Population and target
Olist v2 covers approximately 99k placed orders from 2016–2018. Each order has its own customer_id; the persistent customer_unique_id links repeat orders. One customer contributes one point-in-time snapshot 30 days after their earliest recorded order. All orders placed during the first 30 days are eligible predictors; the outcome is any placed order strictly after cutoff and through cutoff + 90 days, including orders that were later cancelled (final status is never used as a pre-cutoff predictor). Inactivity = 1 - repeat. This proxy captures the absence of another recorded order, not a permanent lost subscription.

Observation is restricted to Aug 31, 2018, before sparse tail dates. Train snapshots Oct 1, 2016–Sep 30, 2017 (22,643, 223 repeats); validation Jan 1–31, 2018 (5,298, 45 repeats); test May 2–31, 2018 (6,756, 61 repeats). The last train label matured Dec 29, 2017 and last validation label May 1, 2018, before the next cohort; last test label matured Aug 29. All other cutoffs are excluded. Requiring nonoverlapping label windows makes evaluation genuinely forward in time.

## Feature availability and assumptions
- Payments and item details are grouped by order_id before customer aggregation. Data contains no payment or item event timestamps; we assume these transaction descriptors were recorded at order placement. Payment amount is not actual customer profitability.
- Delivery time and delay are calculated only for deliveries timestamped at or before cutoff; overdue open orders use estimated delivery date. Final order status is excluded.
- Review title and message are combined; review_answer_timestamp must be >= purchase time and <= cutoff. Ratings and review counts are pre-cutoff. The latest available written review feeds each text method; missing text receives zero representation, plus an explicit availability flag.
- Exclude raw identifiers, location, names and demographic proxies from predictors. Missing numerical values are native XGBoost missing values.
- Date-of-purchase weekday/hour, delivery, order, payment, product and rating features total 28.

## Models
Internally learn rare repeat event using XGBoost binary logistic objective, initial base_score equal to weighted training prevalence, depth 3, max 250 trees, learning rate 0.045, subsample/colsample 0.85, regularization lambda 4, min_child_weight 2, seed 42. Validation repeat PR-AUC controls early stopping (patience 30); saved native boosters sliced to chosen number of trees. Inactivity risk = 1 - repeat probability. Full models train on identical rows:
- plain 28 behavioral/rating features;
- char 3–5 gram TF-IDF fitted on training reviews, min_df 3, 12k features + SVD 32 dims;
- XLM-R-family multilingual E5-small 384-d quantized ONNX mean-pooled normalized embeddings, max 80 tokens, 32-dimensional train-only PCA. No fine-tuning or supervision on labels.

Matched pilot of 685 written-review customers: per split include all repeaters (96/10/29) and seed-42 simple random sample of inactive reviewers (230/90/230). Weight by inverse within-class/sample inclusion probability for model fitting, validation and test metrics. Qwen2.5-0.5B-Instruct Q4_K_M generates one of eight named issue categories under grammar constraints and Pydantic range validation, without customer labels or ratings in its prompt. One-hot encode categories. Compare all four variants within this same sample and weights. The pilot is review-bearing only; do not pool its performance with full cohort. Label-stratified selection affects sample prevalence but weighted estimates target the written-review population. The cutoff-stage extraction is target blind.

## Metrics and uncertainty
ROC-AUC on inactivity and the inverse repeat score equivalent; AP (not trapezoidal PR-AUC) for rare repeat purchases and for inactivity; Brier for inactivity and constant training prior reference. Recall@20% = number of observed inactive in highest-risk 20% / total observed inactive. Precision@20% = inactive selected / all selected. Lift = precision / overall inactivity prevalence. Rank by score descending, stable row order for ties. Use ceil(0.2N) for unweighted tests; weighted pilot has fractional last-row inclusion to hit exact weighted budget. For rare repeat ranking use the inverse score. Paired, class-stratified 300 bootstrap draws use the same resampled individuals and fixed inverse inclusion weights to quantify AP difference; interval conditional on observed class composition, not evidence of intervention effect.

## Text quality and policy
Early numeric prompt produced severe category collapse in development; fixed named-label prompt before test audit. Rating-stratified 40-case test diagnostic manually annotated by a single assistant; categories subjective, not an expert gold standard. Compare dominant issue agreement and binary actionable complaint F1 against rating<=3 (same audit cases). See metrics json. No rule-fallback output presented as model generation.

Use SHAP native XGBoost TreeSHAP in log odds: negate repeat margin and each contribution to get inactivity effects. Group latent TF-IDF and encoder components rather than pretending latent features are human-readable. LangChain LCEL composes risk-context routing, FAISS over illustrative policy descriptions, canonical draft, hard consent guard. Human validation of the original review and policy eligibility is required. No discount, refund, outreach or treatment effect is inferred or performed. 
