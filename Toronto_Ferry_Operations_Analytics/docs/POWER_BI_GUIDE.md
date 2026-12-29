# Power BI implementation guide

## Import and data model

Run `python pipeline.py` from the project directory. The generated `outputs/bi` CSVs can be imported from **Get Data → Text/CSV**. For the main semantic model, select daily.csv (one row per date) and convert date to Date, observed/eligible/weekend to True/False, and counts to whole numbers except when blank. Create a calendar table using the DAX below; relate Calendar[Date] 1:* to daily[date] (single direction). Mark Calendar as a date table. Use Calendar slicers for demand visuals.

```dax
Calendar =
ADDCOLUMNS (
    CALENDAR ( MIN ( daily[date] ), MAX ( daily[date] ) ),
    "Year", YEAR ( [Date] ),
    "Month Number", MONTH ( [Date] ),
    "Month", FORMAT ( [Date], "MMM" ),
    "Day Number", WEEKDAY ( [Date], 2 ),
    "Day", FORMAT ( [Date], "ddd" )
)
```

Sort Month by Month Number, Day by Day Number. Avoid joining preaggregated tables at mismatching grains; use separate visual pages or appropriate conformed dimensions for year, season, weekday and hour. The SQLite fact model is also generated for SQL drill-through; do not join fact-level observations to multiple aggregate rows.

## Measures

```dax
Ticket Sales = SUM ( daily[sales] )
Ticket Redemptions = SUM ( daily[redemptions] )
Observed Days = CALCULATE ( COUNTROWS ( daily ), daily[observed] = TRUE () )
Eligible Days = CALCULATE ( COUNTROWS ( daily ), daily[eligible] = TRUE () )
Eligible Redemptions = CALCULATE ( [Ticket Redemptions], daily[eligible] = TRUE () )
Avg Eligible Day Demand = DIVIDE ( [Eligible Redemptions], [Eligible Days] )
Redemption / Sales Ratio = DIVIDE ( [Ticket Redemptions], [Ticket Sales] )
Peak Daily Demand = MAX ( daily[redemptions] )
Previous Year Redemptions = CALCULATE ( [Ticket Redemptions], SAMEPERIODLASTYEAR ( Calendar[Date] ) )
YoY Change % = DIVIDE ( [Ticket Redemptions] - [Previous Year Redemptions], [Previous Year Redemptions] )
Mean Hourly Bucket Demand = DIVIDE ( SUM ( hourly_segments[redemptions] ), SUM ( hourly_segments[observed_buckets] ) )
Modeled Demand Coverage % =
DIVIDE (
    SUM ( capacity_plan[demand] ) - SUM ( capacity_plan[uncovered_demand] ),
    SUM ( capacity_plan[demand] )
)
```

Format ratios and modeled coverage as Percentage; compare only equivalent periods and flag missing/partial dates. The sales ratio is not customer conversion. Do not average the hourly mean column across groups: use the weighted measure. `capacity_plan` rows for different scenarios represent alternatives, not additive records—use a single-select scenario slicer.

## Recommended report pages

| Page | Visuals | Fields and interaction |
|---|---|---|
| Executive Overview | KPI cards, line trend, year/season/day-type slicers | Daily measures; Calendar date hierarchy |
| Demand Diagnostics | Month box distribution (or percentile table), heatmap, day-type bars, Pareto | Daily and hourly_segments |
| Demand Profiles | Cluster size/median, line profile, peak hour | demand_cluster_summary, demand_cluster_profiles (unpivot hour columns in Power Query) |
| Forecast Accuracy | Actual vs prediction, model leaderboard, error cards | test_predictions, model_metrics; validate split independently |
| Capacity Planning | Single-select scenario, demand/capacity bars, shortage and dispatch table | capacity_plan, capacity_scenarios |
| Data Quality | Coverage flags, anomaly table, recorded interval counts | coverage_flags, anomalies, daily |

This is an implementation blueprint plus real generated CSVs/DAX, not a native PBIX file. The project includes a functioning offline HTML dashboard instead; it needs no paid BI tooling.
