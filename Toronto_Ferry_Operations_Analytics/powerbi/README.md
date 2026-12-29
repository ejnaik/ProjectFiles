# FerryOps | Power BI report authoring kit

A consistent, editable semantic-model package for the **executive overview, demand diagnostics, forecast validation, capacity planning, segmentation and quality** pages. The Streamlit app implements the same decision workflow; Power BI is designed for an analyst-friendly native report.

## 1. Create the Power Query tables

Open Power BI Desktop → Transform data → New source → Blank query → Advanced Editor. Paste each named block in `power_query.m` into its own query and give it exactly the indicated name. Create **GetCsv** and **FactInterval** first. GetCsv reads the public project assets via one static GitHub host; select Anonymous authentication for this public data. Disable load for GetCsv. Data stays historical, not live.

Connect the model in Model view:

| One side | Many side | Direction |
|---|---|---|
| DimDate[Date] | FactInterval[Date] | Single, date to intervals |
| DimTime[Quarter] | FactInterval[Quarter] | Single, time to intervals |
| DimDate[Date] | ForecastTest[Date] | Single, date to test |
| DimDate[Date] | ClusterDays[Date] | Single, date to profiles |
| DimDate[Date] | Anomalies[Date] | Single |
| DimScenario[Scenario] | CapacityPlan[Scenario] | Single |

Mark DimDate[Date] as date table. Sort MonthName by MonthNumber, WeekdayName by WeekdayNumber, Season by SeasonOrder and TimeLabel by Quarter. Do not connect ForecastFuture, ModelMetrics, ClusterProfiles or ClusterValidation to unrelated date dimensions. They have different grains.

## 2. Import measures and appearance

Import `FerryOps_Theme.json` using View → Themes → Browse for themes. Create a dedicated measure table (Enter data → one placeholder row, name `Measures`; hide placeholder column). Use the DAX expressions in `measures.dax` as individual measures. `measure_catalog.csv` includes format strings and display folders. If Tabular Editor is installed, use its Advanced Scripting window to run `create_measures.csx` once (creates or updates measures in Measures table). This is optional; no external code or credentials required.

Review DAX expected values using `validation.csv`. Native Power BI evaluation must still be performed after import; the expected values were checked against the project's Python data and SQL reconciliation.

## 3. Build the report pages

Use page ratio 16:9, 1280x720 or 1440x810. Light off-white background (#F2F6F7), navy header (#123247), teal selected visuals (#007E87), warm amber peaks (#E4AE52), muted blue comparison (#366F9F). Consistent type sizes: 24 pt page heading, 12 pt chart title and 26–32 pt KPI value; no heavy decorative borders. Place slicers along left rail or top in a single row. Use an Overview/Demand/Profiles/Forecast/Capacity/Quality page navigator in a consistent location.

| Page | KPI row | Main visual layout |
|---|---|---|
| Executive overview | Ticket Sales, Ticket Redemptions, Avg Eligible Day Demand, Observed Days | Monthly sales + redemptions line, day-type & season bar, top dates, date/season/weekday slicers |
| Demand diagnostics | Peak Daily Demand, Peak Interval Demand, Top 10% Interval Share | Weekday × quarter matrix with background color on Mean Interval Demand, hourly profile, sales/redemptions scatter by date, season/weekend comparison |
| Demand profiles | Cluster Days, Cluster Mean Daily Demand | Cluster assignment counts, profile centers (hour/share), silhouette by k; filter with single date/season slicer on assignments only |
| Forecast validation | Forecast MAE, RMSE, WAPE, Forecast Bias | Actual and predicted line by Date; use single-select Model slicer; benchmark bars by ModelMetrics[Split]; separate historical future table |
| Capacity planning | Modeled Demand, Modeled Coverage, Uncovered Demand, Planned Dispatches | Hourly demand/capacity clustered columns + shortage line; scenario coverage comparison by DimScenario; single-select scenario controls when cards aggregate |
| Data quality | Observed Days, Eligible Days, Sparse/Boundary Days, Missing Calendar Days | Observed bucket timeline, anomaly candidate matrix and flagged date table |

Use `HASONEVALUE` guard on forecast and capacity measures to prevent aggregation across alternative models or scenarios. Add tooltips: "Recorded demand proxy", "Modeled only", and "Unobserved does not mean zero". Matched-year measures require a single selected year, exclude 29 February, and use eligible dates in both years.

For conditional formatting, use the `Capacity Coverage Color` field-value measure on scenario coverage, and `Demand Intensity Color` on the mean-interval heatmap (thresholds are illustrative). Plot percentages as percentages, not on a 0–100 raw scale; use `ModelMetrics` source fields for fixed benchmark values (WAPE_pct stored in percentage points).

## Limitations

This is an authoring kit, not a saved or already-published .pbix report. No actual route-level utilization, fleet movements, revenue or ticket-cohort conversion can be inferred. Source: City of Toronto open data, Open Government Licence – Toronto.
