# Version 3: Olist retention research and decision optimization

**Purpose:** Extend the original Olist technical report with a reproducible data-science experiment, searchable held-out cohort, constrained business decisions and a prospective experimental design. Original historical performance is preserved, not overwritten.

## 1. Research definition and matching

The dataset contains first observed purchases, not subscription cancellation events. Use one customer snapshot 30 days after the first observed order; a repeat purchase means a placed order strictly after the cutoff and within the following horizon. Construct the features using only events observable by the cutoff (including deliveries and review response timestamps). Link people through the dataset's persistent customer identity internally. No customer hashes or review text are published in the full cohort artifact.

The original full 90-day model uses the May 2018 held-out cohort of 6,756 customers. It has ROC-AUC 0.5340 and inactivity Recall@20% 20.0747%, near the random 20% reference. The new matched-horizon study is separate: train cutoffs 2017-02-01 to 2017-07-01 (exclusive); test cutoffs 2018-01-01 to 2018-03-01 (exclusive). Every training 180-day label matures before any test cutoff. All test labels mature by 2018-08-31, and identical customers and feature columns are used for all horizons.

## 2. Measured model comparisons

11,100 training snapshots; 11,754 held-out snapshots. 28 tabular features. Train-only median imputation and scaling for logistic regression; imputation for random forest; native missing-value behavior for boosting. Four fixed model configurations, no search on the new test set. ROC-AUC intervals use 200 stratified test bootstraps. Repeat AP is the minority-event precision-recall summary; random expected AP is approximately repeat prevalence. Top-k uses ceil(20% × N), deterministic random tie-breaking, and ranks either repeat or inactivity explicitly.

| Days | Test repeat events | Model | ROC-AUC | Repeat AP | Repeat recall@20% | Inactivity recall@20% |
|---|---:|---|---:|---:|---:|---:|
| 60 | 78 | Logistic regression | 0.5377 | 0.841% | 29.49% | 20.03% |
| 60 | 78 | Random forest | 0.5381 | 0.912% | 24.36% | 20.02% |
| 60 | 78 | XGBoost | 0.5207 | 0.744% | 20.51% | 20.02% |
| 60 | 78 | LightGBM | 0.5169 | 0.670% | 16.67% | 20.00% |
| 90 | 107 | Logistic regression | 0.5196 | 1.024% | 20.56% | 20.04% |
| 90 | 107 | Random forest | 0.5502 | 1.169% | 23.36% | 20.04% |
| 90 | 107 | XGBoost | 0.4841 | 0.918% | 21.50% | 19.95% |
| 90 | 107 | LightGBM | 0.4874 | 0.882% | 19.63% | 19.98% |
| 180 | 168 | Logistic regression | 0.4889 | 1.541% | 21.43% | 19.97% |
| 180 | 168 | Random forest | 0.5469 | 1.717% | 24.40% | 20.07% |
| 180 | 168 | XGBoost | 0.5181 | 1.510% | 19.64% | 20.03% |
| 180 | 168 | LightGBM | 0.5148 | 1.570% | 19.64% | 20.05% |

**Finding:** Random forest had the highest AUC in this fixed comparison across all three horizons, but all AUC values are weak, and the uncertainty intervals remain broad. Higher AP at 180 days partly reflects increased repeat prevalence, not necessarily improved discrimination. The original May 90-day model remains available and is not replaced based on a different evaluation cohort. The data cannot establish reliable personalized retention treatment effects.

## 3. Full population explorer

In the local research build, the searchable SQL table contains all 6,756 historical test customers (12 featured plus 6,744 additional). IDs OL-001–OL-6756 are portfolio pseudonyms, not original identifiers. For each row, derived tabular features and the true fitted model's historical score are stored; runtime XGBoost and native TreeSHAP recompute actual predictions and contributions. The small featured subset keeps all previously available model representations; other customers support tabular only. Version 4 uses PostgreSQL through SQLAlchemy for scoped feature queries and persistence; a SHA-256-checked local archive forms the private full-cohort source. If no database URL is configured the demo explicitly uses in-memory records without persistence. See [the PostgreSQL/OpenAI guide](postgresql_openai.md). The public package falls back to the already published 12 examples when the local row-level feature archive is absent; full-cohort aggregate sensitivity results remain public. The API uses parameterized SQL, whitelisted sorting, pagination and bounded page sizes. Derived data are not asserted to be anonymous against all linkage attacks; no original customer hash or verbatim review is included. Do not use for identifying people.

## 4. Budget-constrained internal service review (simulation)

Candidate customers must have observable review/delivery evidence and a policy P01–P04 consistent with the LangChain route and FAISS retrieval. Positive, mixed, unclear or monitor-only cases do not receive simulated review allocation. Historical repeat outcomes are not used to select actions. Unknown consent means no customer contact.

For customer i and action a define binary x(i,a). Maximize sum x(i,a) × [assumed incremental repeat probability × RFM conditional spend proxy × assumed contribution margin − assumed review cost]. The value proxy is average payment per order × (1 + 0.5 × min(frequency − 1, 4)) × (1 − 0.25 × recency/lookback days), capped at BRL 1,000. Those coefficients are assumed, not fitted CLV. Frequent purchasing receives a higher conditional basket count, and recency raises the value proxy. ROI = net contribution / review cost.

Subject to:
- sum of review costs ≤ analyst budget in BRL;
- at most one action per customer;
- number of specialist reviews ≤ specialist slot limit;
- Each discretionary action must meet the configurable minimum simulated ROI (default 20%). Optional focus filters restrict candidates to recent or frequent, or both.
- x is binary; no action is always feasible. Normal service obligations and complaints are not denied based on value.

Standard review: BRL 2 internal cost and assumed +2 percentage points repeat; specialist: BRL 6 and assumed +5.5 points. Low/base/high sensitivity multipliers 0.5/1/1.5. Effect is capped at predicted inactivity probability to respect the probability bounds. These inputs are illustrative. No empirical treatment effect, cost, margin or future basket is available in Olist. The optimizer does not infer causal uplift from SHAP or use future outcomes. SciPy MILP (HiGHS) solves the binary problem; compare with contribution-per-cost greedy and a risk-only standard-review baseline without economic screening. If solver fails to return a better feasible incumbent, return the feasible greedy solution and report fallback. No claim of optimality without solver status or tolerance.

Aggregate results generated by the authorized local full-cohort run are included in [campaign_benchmark.json](../artifacts/demo/campaign_benchmark.json). Interactive public optimization uses the 12 existing examples unless an authorized full archive is installed.

Default 30-day cohort run (actual solver output under **assumed** treatment parameters): 927 policy-eligible customers, 51 meet the 20% action ROI floor, BRL 500 budget, 40 specialist slots, 30% margin, base scenario. Most are one-time purchasers (918 of 927); no eligible customer had purchased in the final 15 days of the first-purchase window.

| Targeting strategy | Reviews | Cost BRL | Simulated net BRL | Simulated ROI |
|---|---:|---:|---:|---:|
| Risk-only standard review | 250 | 500.00 | −301.18 | −60.24% |
| ROI-greedy | 51 | 102.00 | 97.49 | 95.58% |
| Value-first MILP | 51 | 262.00 | 237.24 | 90.55% |

MILP uses 11 standard and 40 specialist reviews; 876 policy-eligible customers do not meet the assumed ROI floor. Pure ratio maximization could leave profitable absolute value on the table. Maximize net contribution subject to a minimum ROI instead. Greedy has a slightly higher ratio but lower total simulated net value. None of these results are empirical ROI.

### Independent 180-day RFM portfolio: prioritize meaningful history

The original first-purchase proxy offers limited frequency variation. To study active and frequent customers directly, construct a second point-in-time portfolio on **1 May 2018** from real purchase events in the previous 180 days. No events after cutoff, no original IDs or individual records exported; review evidence is based on observed delay/overdue status or low rating. The 30-day risk model is not applied to this different population. Recency ≤30 days indicates recent activity; frequency ≥2 indicates repeat purchasing during the lookback. No assumption that these thresholds identify true lifetime loyalty.

40,304 customers; 883 frequent, 6,882 recent; 8,742 service-policy-eligible, including 312 frequent and 492 recent (44 both). The fixed baseline reviews the most recent policy-eligible customers first without ROI screening. Evaluate on the same actual past purchase records under 27 simulated settings (3 effect scenarios × 3 budgets × 3 focus modes). Default BRL 500, 40 specialist slots, 30% margin, 20% ROI floor:

| Targeting strategy | Reviews | Spend BRL | Simulated net BRL | Simulated ROI | Recent | Frequent |
|---|---:|---:|---:|---:|---:|---:|
| Recency-only standard review | 250 | 500.00 | −218.29 | −43.66% | 250 | 34 |
| Value-first MILP | 170 | 500.00 | 887.03 | 177.41% | 11 | 10 |
| Recent **or** frequent MILP | 73 | 306.00 | 297.90 | 97.35% | 45 | 35 |
| Recent **and** frequent MILP | 7 | 30.00 | 17.60 | 58.67% | 7 | 7 |

The unrestricted value-first approach maximizes simulated net contribution here; the recent-or-frequent approach deliberately focuses on the requested active/repeat segment but reduces total modeled value. The strict intersection is too narrow in this dataset. A real business should use actual contribution margin, validated incremental response, longer purchase history and consent; test economically screened prioritization prospectively. The results are simulations, not an observed ROI improvement or a reason to refuse legitimate support. [Aggregate portfolio results](../artifacts/demo/rfm_portfolio.json).

## 5. Prospective A/B validation, not a completed experiment

In a future authorized business setting, recruit eligible customers with valid permission, randomize 1:1 by persistent customer, stratify by issue type or risk band, compare standard business-as-usual vs an internally approved service review, analyze intention-to-treat. Primary outcome: repeat placed order within 90 days after randomization. Secondary metrics: margin net of intervention costs, resolution rate, adverse contacts/complaints and opt-outs. Pre-register exclusions, analysis and stopping rules; protect consent and privacy.

Illustrative power calculation: using the original full-cohort repeat baseline 0.9029%, assume +1 percentage point, two-sided alpha 0.05 and 80% power, normal approximation gives 2,171 customers per arm (4,342 total). This exceeds the 927 eligible customers in the historical full cohort. Recruit additional eligible consenting customers and re-estimate their baseline before initiating any actual trial; validate rare-event sample sizing and account for attrition.

## 6. Text extraction quality: what is and is not proved

Existing Qwen outputs are schema-valid, but the original 40-row single-rater diagnostic yielded 40% exact dominant-category agreement, macro-F1 0.240, complaints F1 0.800 vs rating baseline 0.833. Do not interpret issue labels as ground truth. For independent validation, use two bilingual reviewers, blinded to predictions and future order outcomes; sample a representative chronological cohort and separately identify rare issue strata, adjudicate disagreements, report inter-rater Cohen's kappa, per-class precision/recall and macro-F1 with uncertainty. Compare against rating and TF-IDF baselines; reserve adjudicated test data for evaluation, not prompt changes. This is a recommended protocol, not a completed new independent annotation study.

## 7. Interview narrative

The project tests whether observed service signals predict repeat purchasing, identifies the limits of the non-contractual churn proxy, explains actual model scores, then builds a safe resource-allocation prototype. Explain why high inactivity probability is not evidence of good discrimination, why AP and confidence intervals matter, and why a predictive risk score is distinct from uplift. This demonstrates statistical rigor, ML engineering, NLP evaluation, constrained optimization, SQL, APIs and responsible deployment. Future work should prioritize richer longitudinal data and randomized causal evidence rather than adding model complexity.

Rebuild the benchmark with `python -m retention.horizon_benchmark --raw data/raw --work artifacts/local/horizon --output artifacts/demo/horizon_benchmark.json`. Run `python -m retention.value_snapshot --raw data/raw --output artifacts/demo/rfm_portfolio.json` to reproduce the aggregate 180-day portfolio. Full cohort packaging commands and tests are in the README. Machine-readable results: [horizon_benchmark.json](../artifacts/demo/horizon_benchmark.json).
