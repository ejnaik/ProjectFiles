# Business findings & actionable recommendations

## 1. Executive view
The snapshot contains 261,538 valid observations across 3,882 recorded days. It records 12.97 million sales and 12.79 million redemptions. Annual totals are not comparable without qualifying 2015 and 2025 as partial years. There are 6 missing calendar dates and 24 days flagged as sparse/boundary (inclusive of the 6 missing dates). The 111,651 unobserved 15-minute calendar buckets can include closed or inactive periods and should not be classified automatically as failures.

## 2. Demand is highly concentrated
The top 10% of recorded intervals contribute **61.7%** of recorded redemptions. The largest day is July 1, 2018 (25,748 redemptions); the largest recorded single interval is August 15, 2023 (7,216, a candidate for data/operational review rather than an assumed passenger queue).

Eligible weekend days average **4,974** recorded redemptions versus **2,645** on weekdays. In 540 complete eligible calendar weeks, the within-week weekend–weekday difference averages **2,359** redemptions with a 95% whole-week bootstrap interval of **2,067–2,671**. This is a demand association, not the causal impact of weekends.

**Recommendation:** prioritize summer/weekend demand monitoring, flexible resource planning, and review of unusually intense periods. Validate actual departure logs and service calendars before increasing real dispatch frequency.

The matched-date SQL comparison across 350 eligible dates in 2024 and 2025 reports **10.03%** more 2025 recorded redemptions (1,518,122 versus 1,379,742), avoiding unequal year-to-date coverage.

K-means selected **3 profiles** (silhouette 0.254). Among 3,114 comparable days, profile 1 is a small early-peak group (93 days, peak 10:00); profile 2 is a higher-volume late-morning profile (1,703 days, peak 11:00, median daily 4,192); profile 3 shows a later peak (1,318 days, peak 16:00, median daily 835). Moderate silhouette separation indicates overlap; do not treat profiles as definitive operating classes.

## 3. Sales and redemption dynamics
The eligible daily Spearman association is **0.9735**. This does not imply that the purchasers of the day boarded that day. Lag output supports exploratory sales-demand association; ticket-level matching would be necessary to estimate conversion, redemption delay or cancellation.

**Recommendation:** track both sales and redemption activity; seek anonymized ticket cohort linkage and product/channel detail to support genuine funnel and lead-time analytics.

## 4. Forecast results

| Model | 2024 validation MAE | 2025 test MAE | 2025 WAPE |
|---|---:|---:|---:|
| Weekly naive | 1,666 | 1,527 | 35.29% |
| Annual naive (364-day) | 1,454 | 1,474 | 34.07% |
| Ridge | 1,298 | 1,206 | 27.88% |
| Random Forest | 1,147 | 1,043 | 24.10% |
| Histogram Gradient Boosting | **1,141** | **1,028** | **23.76%** |

HGB improves the 2025 rolling holdout MAE by approximately **32.7%** against weekly naive. The validation-derived heuristic uncertainty band covers 88.9% of eligible 2025 test days, with a half-width of 2,619 tickets. The remaining error is operationally meaningful; external weather, holidays, Toronto events, vessel outages and actual schedules would likely be valuable features to test.

**Recommendation:** use the demand forecast as one planning input, not an autonomous dispatch system. Run rolling multi-horizon backtests when external inputs become available.

## 5. Prescriptive capacity sensitivity
The highest predicted held-out day is August 2, 2025 (19,609 modeled daily redemption-demand units). Hourly shares use matching weekday and season from 2022–2024. All dispatch and seat figures below are hypothetical, not actual vessel characteristics.

| Scenario | Planned dispatches | Hypothetical capacity | Modeled coverage | Modeled uncovered demand |
|---|---:|---:|---:|---:|
| Constrained | 35 | 12,250 | 62.47% | 7,359 |
| Reference | 45 | 18,000 | 91.17% | 1,732 |
| Surge (+25% demand) | 45 | 18,000 | 73.44% | 6,511 |
| Expanded (+25% demand) | 60 | 27,000 | 99.42% | 141 |

**Recommendation:** validate feasibility using true vessel capacities, turnaround times, port constraints and labor availability. Evaluate shortage penalties against costs and service targets. The illustration quantifies a demand-capacity tradeoff, not realized cost savings or actual service improvement.

## 6. Proposed decision framework
| Cadence | Report | Owner action |
|---|---|---|
| Daily | Demand forecast, exception flags | Review demand peaks and operational constraints |
| Weekly | Demand-shape segments, weekend profiles | Coordinate staffing and available capacity |
| Monthly | Matched-period trend, forecast performance | Review forecast drift, costs and service targets |
| Seasonal | Scenario coverage and dispatch tradeoffs | Develop alternative feasible fleet plans |

No A/B test is appropriate here without randomized interventions or credible quasi-experimental variation. Descriptive analysis, predictive backtesting and transparent scenario models are the suitable techniques for this dataset.
