# FerryOps | Toronto Ferry Demand & Operations Intelligence

**Business Intelligence • Data Analytics • Data Science • Supply Chain Analytics**

An end-to-end terminal-level decision-support project using a 10+ year historical ticket activity snapshot. The objective is to understand demand, identify operational peaks, forecast daily requirements, and evaluate hypothetical resource-allocation policies.

**Live Application:** [Launch FerryOps Intelligence — Streamlit](https://ferryops-intelligence.onrender.com)

[**Interactive offline dashboard**](outputs/dashboard.html) · [Exploratory notebook](notebooks/FerryOps_Analysis.ipynb) · [Business findings](docs/BUSINESS_FINDINGS.md) · [Methodology](docs/METHODOLOGY.md) · [SQL analysis](sql/analysis.sql) · [Power BI guide](docs/POWER_BI_GUIDE.md)

> Download the HTML dashboard and open it in a browser. GitHub's file preview displays the source; the downloaded dashboard works offline. No third-party JavaScript or API keys are required.

## Executive highlights

| Metric | Result |
|---|---:|
| Source records | 261,538 |
| Observation period | May 2015 – December 2025 |
| Total ticket sales | 12,972,051 |
| Total ticket redemptions | 12,785,293 |
| Observed calendar days | 3,882 |
| Highest daily redemptions | 25,748 (2018-07-01) |
| Top 10% observed buckets' demand share | 61.7% |
| Selected forecasting model | Histogram Gradient Boosting |
| 2025 holdout MAE / WAPE | 1,028 tickets / 23.76% |

These are recorded ticket counts, not verified passenger loads. No route, vessel, fare revenue, or actual capacity information is provided in the source. Capacity calculations are explicitly hypothetical.

## Results preview

### Demand seasonality and time-of-day pressure
![Monthly volumes](outputs/figures/01_monthly_trends.png)
![Intraday demand heatmap](outputs/figures/04_intraday_heatmap.png)

### Demand concentration and operating profiles
![Concentration](outputs/figures/07_pareto.png)
![Demand profiles](outputs/figures/14_demand_clusters.png)

### Forecasting and resource allocation
![Model comparison](outputs/figures/09_forecast_benchmark.png)
![Held-out forecast](outputs/figures/10_forecast_test.png)
![Illustrative capacity plan](outputs/figures/11_capacity_plan.png)

## Interactive Streamlit decision studio

**[Open the live Streamlit dashboard](https://ferryops-intelligence.onrender.com)** — hosted on Render Free (initial startup after inactivity may take time).

Run locally from this directory:

```bash
pip install -r requirements-web.txt
streamlit run streamlit_app.py
```

Eight connected pages: executive demand overview, EDA diagnostics, clustering, forecast intelligence, live MILP capacity planning, data quality, data explorer and methodology. No API keys, database or retraining required at runtime. Historical data and forecast artifacts are bundled.

For native Power BI authoring, open the [Power BI kit](powerbi/README.md): a calibrated theme, Power Query M tables, relationship design, 48 DAX measures with format catalog and optional Tabular Editor bulk script. The Power BI report itself requires access to a Power BI authoring environment.

## Analytical workflow

```mermaid
flowchart TD
    A[15-minute sales and redemptions] --> B[Data quality and validation]
    B --> C[SQLite dimensional model and BI extracts]
    B --> D[EDA and statistical analysis]
    D --> E[Temporal and demand-shape segmentation]
    B --> F[Strictly lagged forecasting features]
    F --> G[Train / validation / holdout benchmark]
    G --> H[Daily demand forecast]
    E --> I[Hourly profile]
    H --> J[Hypothetical dispatch MILP]
    I --> J
    C --> K[BI dashboard]
    D --> K
    G --> K
    J --> K
```

## Technical scope

| Career track | Demonstrated skills |
|---|---|
| Business Intelligence | KPI dictionary, dimensional modeling, SQLite views, SQL window functions, CSV data marts, interactive filtering/export, Power BI DAX blueprint |
| Data Analytics | Data quality profiling, time-series aggregates, seasonal and day-of-week segmentation, Pareto, rank correlation, bootstrap uncertainty, robust anomaly detection |
| Data Science | K-means / silhouette scoring, Ridge, Random Forest, Histogram Gradient Boosting, lag engineering, chronological validation, baseline benchmarking, held-out evaluation |
| Supply Chain / Operations | Demand planning, peak-load analysis, hourly demand disaggregation, capacity and shortage scenarios, integer dispatch allocation, sensitivity analysis |

## Run locally

Requires Python 3.10+; no network access is required for analysis after dependencies are installed.

```bash
cd Toronto_Ferry_Operations_Analytics
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python pipeline.py
python -m unittest discover -s tests -v
```

Open `outputs/dashboard.html` in your browser. Run `python pipeline.py --input "/path/to/Toronto Island Ferry Tickets (1).csv"` to reproduce using the original CSV. The supplied snapshot is bundled as annual compressed CSVs.

To use SQL:
```bash
sqlite3 -header -column outputs/ferry_analytics.db < sql/analysis.sql
```
SQLite DB is generated locally (not committed due to size). CSV marts and charts are committed for immediate review. For the notebook, install Jupyter separately (`pip install jupyterlab`) and open the notebook after running the pipeline.

## Repository contents

- `data/raw/`: reproducible historical snapshot and data provenance.
- `pipeline.py`: cleaning, feature engineering, statistics, clustering, forecasting, mixed-integer optimization, warehouse and charts.
- `dashboard.py`, `dashboard_template.html`: offline BI dashboard generator.
- `outputs/bi/`: ready-to-import data marts, model metrics, forecast, anomaly and dispatch outputs.
- `outputs/figures/`: 14 generated research-quality plots.
- `outputs/dashboard.html`: self-contained interactive dashboard.
- `sql/`: SQLite indexes, dimensional views and analytical queries.
- `notebooks/`: guided analytical walkthrough.
- `docs/`: interpretation, methodology, Power BI and DAX instructions.
- `tests/`: snapshot reconciliation, missing-date policy, leakage and optimization constraint checks.

## Source and limitations

[City of Toronto – Toronto Island Ferry Ticket Counts](https://open.toronto.ca/dataset/toronto-island-ferry-ticket-counts). Contains information licensed under the [Open Government Licence – Toronto](https://open.toronto.ca/open-data-licence/). This independent project uses the supplied snapshot through 2025-12-21, not a live feed. No City endorsement implied.

See the [methodology](docs/METHODOLOGY.md) for limitations and the precise meaning of all forecasting and operational metrics.
