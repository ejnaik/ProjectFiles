# Analytical methodology & business interpretation

## Problem definition
How can a ferry-terminal operations team use ticket activity to understand seasonality, anticipate demand, and compare hypothetical dispatch configurations? This is a descriptive and predictive portfolio case, not an official City operational study.

## Measurement hierarchy
- **Demand proxy:** recorded ticket redemptions. Sales are distinct purchase activity; they may precede redemption and include various fare products. Neither count identifies individual riders or actual boarded headcount.
- **Granularity:** 15-minute observations, aggregated to hours, days, months, seasons and calendar years. Counts are additive across non-overlapping time buckets. Mean bucket demand is normalized by observed interval count, not by assumed service hours.
- **Missingness:** no record is different from zero. Six calendar dates are totally unobserved; other gaps may reflect closure, off-hours or missing reporting. No interpolation/invented zeros in EDA. Boundary days and days with fewer than 24 records are flagged rather than silently deleted. Full raw totals include all valid observed rows.
- **Year boundaries:** 2015 and 2025 totals are incomplete calendar years. Use matched dates for year-over-year interpretation; the SQL queries demonstrate this.
- **Redemption-to-sales ratio:** a flow ratio, not cohort conversion, revenue, market share, unmet demand or utilization.

## Statistical analysis
- Daily sales–redemption Spearman correlation and lags from -7 to +7 days are descriptive association, not ticket matching or causal effects. Positive lag aligns earlier sales with current redemptions.
- Weekend uplift: difference in average redemptions for weekend versus weekdays within complete eligible calendar weeks. The 95% percentile interval resamples whole weeks (3,000 replicates, seed 42), partly accounting for within-week dependence. Longer-run temporal dependence is not fully addressed; descriptive interval, not a causal test.
- Robust deviations from previous 12 observations of the same weekday (median/MAD; minimum six); absolute robust z > 4 marks review candidates, not confirmed errors or disruptions. The detector does not control for holidays, weather or service changes.
- Pareto demand concentration: highest-volume 10% of recorded intervals as share of total redemptions. Interpret as observed concentration, not congestion or waiting.
- K-means demand-shape clustering: eligible dates with at least 3 observed quarters in every hour from 10:00 through 19:59; exclude zero-sum windows. Normalize each hour by the ten-hour total. Choose k from 2–6 by fixed-seed silhouette score on up to 1,500 days. These are operational time profiles, not customer clusters; clusters are descriptive over all history.

## Forecasting
Target is daily recorded redemptions on eligible days. Lag features 1/2/7/14/28/56/364 days, trailing mean and standard deviation windows, cyclical annual features, weekday and month. All target-derived features use strict past values; current-day sales do not leak into prediction. Missing targets remain NaN; sklearn imputers for Ridge/Random Forest are fitted on training only; HGB handles missing features natively.

- Training: June 2016–December 2023.
- Validation: 2024; select model by MAE.
- Test: 2025; rolling one-day-ahead evaluation with observed past values and fixed trained models, assessed on eligible days. No tuning on test errors.
- Benchmarks: weekly naive, annual (364-day) naive, Ridge, Random Forest, Histogram Gradient Boosting.
- Metrics: MAE, RMSE, WAPE (sum absolute error / sum actual), and bias (sum prediction minus actual / sum actual).
- Validation 90th-percentile absolute residual supplies a symmetric heuristic uncertainty band. Actual holdout coverage is reported; this is not a guaranteed predictive interval.
- Seven-day outlook is recursive beyond the last historical date and is a demonstration, not real-time forecasting. No weather, events, cancellations or current service schedules are used. Multi-step errors were not independently evaluated; do not interpret the heuristic bounds as calibrated.

## Dispatch optimization (prescriptive analytics)
The MILP allocates hypothetical dispatches by hour for the highest predicted demand date in the held-out 2025 period. Shares are estimated using matching season and weekday from 2022–2024 only. The instance is chosen retrospectively as an illustration.

For each hour h, choose integer dispatches x[h] and continuous uncovered modeled demand u[h]. Minimize sum(dispatch_cost*x[h] + shortage_penalty*u[h]) subject to:
- assumed seats per dispatch * x[h] + u[h] >= forecast demand[h]
- 0 <= x[h] <= assumed hourly dispatch limit
- total x[h] <= dispatch budget
- u[h] >= 0

Defaults (dimensionless costs): 1/dispatch, 0.02/uncovered unit. Scipy/HiGHS MILP solver. Coverage = served proxy / modeled demand; loading = served proxy / planned capacity. These are **scenario metrics**, never actual fleet utilization. No sailing/return schedules, vessel compatibility, travel times, weather, maintenance, or passenger queue are present. Independent hourly windows; no backlog allowed. For real use, incorporate actual capacity and route logs, minimum service, turnaround, staffed vessels, and delayed demand.
