// Run in Tabular Editor Advanced Scripting after tables are loaded.
var table = Model.Tables["Measures"];
// Creates/updates only the named project measures.
var m0 = table.Measures.FirstOrDefault(z => z.Name == "Ticket Sales");
if (m0 == null) { m0 = table.AddMeasure("Ticket Sales", "SUM(FactInterval[Sales])", "01 Demand"); }
m0.Expression = "SUM(FactInterval[Sales])";
m0.DisplayFolder = "01 Demand";
m0.FormatString = "#,0";
m0.Description = "Recorded ticket sales, not revenue.";
var m1 = table.Measures.FirstOrDefault(z => z.Name == "Ticket Redemptions");
if (m1 == null) { m1 = table.AddMeasure("Ticket Redemptions", "SUM(FactInterval[Redemptions])", "01 Demand"); }
m1.Expression = "SUM(FactInterval[Redemptions])";
m1.DisplayFolder = "01 Demand";
m1.FormatString = "#,0";
m1.Description = "Recorded usage proxy, not boarded headcount.";
var m2 = table.Measures.FirstOrDefault(z => z.Name == "Observed Intervals");
if (m2 == null) { m2 = table.AddMeasure("Observed Intervals", "COUNTROWS(FactInterval)", "01 Demand"); }
m2.Expression = "COUNTROWS(FactInterval)";
m2.DisplayFolder = "01 Demand";
m2.FormatString = "#,0";
m2.Description = "";
var m3 = table.Measures.FirstOrDefault(z => z.Name == "Observed Days");
if (m3 == null) { m3 = table.AddMeasure("Observed Days", "DISTINCTCOUNT(FactInterval[Date])", "01 Demand"); }
m3.Expression = "DISTINCTCOUNT(FactInterval[Date])";
m3.DisplayFolder = "01 Demand";
m3.FormatString = "#,0";
m3.Description = "";
var m4 = table.Measures.FirstOrDefault(z => z.Name == "Eligible Days");
if (m4 == null) { m4 = table.AddMeasure("Eligible Days", "CALCULATE([Observed Days], KEEPFILTERS(DimDate[EligibleFlag] = 1))", "01 Demand"); }
m4.Expression = "CALCULATE([Observed Days], KEEPFILTERS(DimDate[EligibleFlag] = 1))";
m4.DisplayFolder = "01 Demand";
m4.FormatString = "#,0";
m4.Description = "";
var m5 = table.Measures.FirstOrDefault(z => z.Name == "Eligible Redemptions");
if (m5 == null) { m5 = table.AddMeasure("Eligible Redemptions", "CALCULATE([Ticket Redemptions], KEEPFILTERS(DimDate[EligibleFlag] = 1))", "01 Demand"); }
m5.Expression = "CALCULATE([Ticket Redemptions], KEEPFILTERS(DimDate[EligibleFlag] = 1))";
m5.DisplayFolder = "01 Demand";
m5.FormatString = "#,0";
m5.Description = "";
var m6 = table.Measures.FirstOrDefault(z => z.Name == "Avg Eligible Day Demand");
if (m6 == null) { m6 = table.AddMeasure("Avg Eligible Day Demand", "DIVIDE([Eligible Redemptions], [Eligible Days])", "01 Demand"); }
m6.Expression = "DIVIDE([Eligible Redemptions], [Eligible Days])";
m6.DisplayFolder = "01 Demand";
m6.FormatString = "#,0.0";
m6.Description = "";
var m7 = table.Measures.FirstOrDefault(z => z.Name == "Redemptions to Sales Ratio");
if (m7 == null) { m7 = table.AddMeasure("Redemptions to Sales Ratio", "DIVIDE([Ticket Redemptions], [Ticket Sales])", "01 Demand"); }
m7.Expression = "DIVIDE([Ticket Redemptions], [Ticket Sales])";
m7.DisplayFolder = "01 Demand";
m7.FormatString = "0.0%";
m7.Description = "Aggregate flow ratio, not conversion.";
var m8 = table.Measures.FirstOrDefault(z => z.Name == "Peak Daily Demand");
if (m8 == null) { m8 = table.AddMeasure("Peak Daily Demand", "MAXX(VALUES(DimDate[Date]), CALCULATE([Ticket Redemptions]))", "01 Demand"); }
m8.Expression = "MAXX(VALUES(DimDate[Date]), CALCULATE([Ticket Redemptions]))";
m8.DisplayFolder = "01 Demand";
m8.FormatString = "#,0";
m8.Description = "";
var m9 = table.Measures.FirstOrDefault(z => z.Name == "Peak Interval Demand");
if (m9 == null) { m9 = table.AddMeasure("Peak Interval Demand", "MAX(FactInterval[Redemptions])", "01 Demand"); }
m9.Expression = "MAX(FactInterval[Redemptions])";
m9.DisplayFolder = "01 Demand";
m9.FormatString = "#,0";
m9.Description = "";
var m10 = table.Measures.FirstOrDefault(z => z.Name == "Mean Interval Demand");
if (m10 == null) { m10 = table.AddMeasure("Mean Interval Demand", "DIVIDE([Ticket Redemptions], [Observed Intervals])", "01 Demand"); }
m10.Expression = "DIVIDE([Ticket Redemptions], [Observed Intervals])";
m10.DisplayFolder = "01 Demand";
m10.FormatString = "#,0.0";
m10.Description = "";
var m11 = table.Measures.FirstOrDefault(z => z.Name == "P90 Interval Demand");
if (m11 == null) { m11 = table.AddMeasure("P90 Interval Demand", "PERCENTILE.INC(FactInterval[Redemptions], 0.9)", "01 Demand"); }
m11.Expression = "PERCENTILE.INC(FactInterval[Redemptions], 0.9)";
m11.DisplayFolder = "01 Demand";
m11.FormatString = "#,0.0";
m11.Description = "";
var m12 = table.Measures.FirstOrDefault(z => z.Name == "Weekend Avg Demand");
if (m12 == null) { m12 = table.AddMeasure("Weekend Avg Demand", "CALCULATE([Avg Eligible Day Demand], KEEPFILTERS(DimDate[WeekendFlag] = 1))", "02 Diagnostics"); }
m12.Expression = "CALCULATE([Avg Eligible Day Demand], KEEPFILTERS(DimDate[WeekendFlag] = 1))";
m12.DisplayFolder = "02 Diagnostics";
m12.FormatString = "#,0.0";
m12.Description = "";
var m13 = table.Measures.FirstOrDefault(z => z.Name == "Weekday Avg Demand");
if (m13 == null) { m13 = table.AddMeasure("Weekday Avg Demand", "CALCULATE([Avg Eligible Day Demand], KEEPFILTERS(DimDate[WeekendFlag] = 0))", "02 Diagnostics"); }
m13.Expression = "CALCULATE([Avg Eligible Day Demand], KEEPFILTERS(DimDate[WeekendFlag] = 0))";
m13.DisplayFolder = "02 Diagnostics";
m13.FormatString = "#,0.0";
m13.Description = "";
var m14 = table.Measures.FirstOrDefault(z => z.Name == "Weekend Demand Difference");
if (m14 == null) { m14 = table.AddMeasure("Weekend Demand Difference", "[Weekend Avg Demand] - [Weekday Avg Demand]", "02 Diagnostics"); }
m14.Expression = "[Weekend Avg Demand] - [Weekday Avg Demand]";
m14.DisplayFolder = "02 Diagnostics";
m14.FormatString = "#,0.0";
m14.Description = "Unadjusted difference within selection; not the matched-week bootstrap result.";
var m15 = table.Measures.FirstOrDefault(z => z.Name == "Weekend Demand Ratio");
if (m15 == null) { m15 = table.AddMeasure("Weekend Demand Ratio", "DIVIDE([Weekend Avg Demand], [Weekday Avg Demand])", "02 Diagnostics"); }
m15.Expression = "DIVIDE([Weekend Avg Demand], [Weekday Avg Demand])";
m15.DisplayFolder = "02 Diagnostics";
m15.FormatString = "0.00\"x\"";
m15.Description = "";
var m16 = table.Measures.FirstOrDefault(z => z.Name == "Rolling 7-Day Eligible Demand");
if (m16 == null) { m16 = table.AddMeasure("Rolling 7-Day Eligible Demand", "VAR EndDate = MAX(DimDate[Date])\nRETURN\n    CALCULATE(\n        [Avg Eligible Day Demand],\n        FILTER(ALL(DimDate), DimDate[Date] <= EndDate && DimDate[Date] >= EndDate - 6)\n    )", "02 Diagnostics"); }
m16.Expression = "VAR EndDate = MAX(DimDate[Date])\nRETURN\n    CALCULATE(\n        [Avg Eligible Day Demand],\n        FILTER(ALL(DimDate), DimDate[Date] <= EndDate && DimDate[Date] >= EndDate - 6)\n    )";
m16.DisplayFolder = "02 Diagnostics";
m16.FormatString = "#,0.0";
m16.Description = "Trailing calendar dates, excludes ineligible days. Intentionally ignores date slicer for prior history.";
var m17 = table.Measures.FirstOrDefault(z => z.Name == "Top 10% Interval Share");
if (m17 == null) { m17 = table.AddMeasure("Top 10% Interval Share", "VAR NumRows = MAX(1, ROUNDUP([Observed Intervals] * 0.1, 0))\nVAR TopIntervals =\n    TOPN(NumRows, FactInterval, FactInterval[Redemptions], DESC, FactInterval[IntervalID], ASC)\nRETURN DIVIDE(SUMX(TopIntervals, FactInterval[Redemptions]), [Ticket Redemptions])", "02 Diagnostics"); }
m17.Expression = "VAR NumRows = MAX(1, ROUNDUP([Observed Intervals] * 0.1, 0))\nVAR TopIntervals =\n    TOPN(NumRows, FactInterval, FactInterval[Redemptions], DESC, FactInterval[IntervalID], ASC)\nRETURN DIVIDE(SUMX(TopIntervals, FactInterval[Redemptions]), [Ticket Redemptions])";
m17.DisplayFolder = "02 Diagnostics";
m17.FormatString = "0.0%";
m17.Description = "";
var m18 = table.Measures.FirstOrDefault(z => z.Name == "Matched YoY Days");
if (m18 == null) { m18 = table.AddMeasure("Matched YoY Days", "VAR Matched =\n    FILTER(\n        VALUES(DimDate[Date]),\n        VAR CurrentDate = DimDate[Date]\n        VAR PriorDate = EDATE(CurrentDate, -12)\n        VAR CurrentOK = CALCULATE(MAX(DimDate[EligibleFlag])) = 1\n        VAR PriorOK = CALCULATE(MAX(DimDate[EligibleFlag]), REMOVEFILTERS(DimDate), DimDate[Date] = PriorDate) = 1\n        RETURN CurrentOK && PriorOK && NOT(MONTH(CurrentDate) = 2 && DAY(CurrentDate) = 29)\n    )\nRETURN IF(HASONEVALUE(DimDate[Year]), COUNTROWS(Matched))", "03 Matched YoY"); }
m18.Expression = "VAR Matched =\n    FILTER(\n        VALUES(DimDate[Date]),\n        VAR CurrentDate = DimDate[Date]\n        VAR PriorDate = EDATE(CurrentDate, -12)\n        VAR CurrentOK = CALCULATE(MAX(DimDate[EligibleFlag])) = 1\n        VAR PriorOK = CALCULATE(MAX(DimDate[EligibleFlag]), REMOVEFILTERS(DimDate), DimDate[Date] = PriorDate) = 1\n        RETURN CurrentOK && PriorOK && NOT(MONTH(CurrentDate) = 2 && DAY(CurrentDate) = 29)\n    )\nRETURN IF(HASONEVALUE(DimDate[Year]), COUNTROWS(Matched))";
m18.DisplayFolder = "03 Matched YoY";
m18.FormatString = "#,0";
m18.Description = "Eligible dates in both selected year and preceding year; excludes Feb 29.";
var m19 = table.Measures.FirstOrDefault(z => z.Name == "Matched Current Redemptions");
if (m19 == null) { m19 = table.AddMeasure("Matched Current Redemptions", "VAR Matched =\n    FILTER(\n        VALUES(DimDate[Date]),\n        VAR CurrentDate = DimDate[Date]\n        VAR PriorDate = EDATE(CurrentDate, -12)\n        VAR CurrentOK = CALCULATE(MAX(DimDate[EligibleFlag])) = 1\n        VAR PriorOK = CALCULATE(MAX(DimDate[EligibleFlag]), REMOVEFILTERS(DimDate), DimDate[Date] = PriorDate) = 1\n        RETURN CurrentOK && PriorOK && NOT(MONTH(CurrentDate) = 2 && DAY(CurrentDate) = 29)\n    )\nRETURN IF(HASONEVALUE(DimDate[Year]), SUMX(Matched,CALCULATE([Ticket Redemptions])))", "03 Matched YoY"); }
m19.Expression = "VAR Matched =\n    FILTER(\n        VALUES(DimDate[Date]),\n        VAR CurrentDate = DimDate[Date]\n        VAR PriorDate = EDATE(CurrentDate, -12)\n        VAR CurrentOK = CALCULATE(MAX(DimDate[EligibleFlag])) = 1\n        VAR PriorOK = CALCULATE(MAX(DimDate[EligibleFlag]), REMOVEFILTERS(DimDate), DimDate[Date] = PriorDate) = 1\n        RETURN CurrentOK && PriorOK && NOT(MONTH(CurrentDate) = 2 && DAY(CurrentDate) = 29)\n    )\nRETURN IF(HASONEVALUE(DimDate[Year]), SUMX(Matched,CALCULATE([Ticket Redemptions])))";
m19.DisplayFolder = "03 Matched YoY";
m19.FormatString = "#,0";
m19.Description = "";
var m20 = table.Measures.FirstOrDefault(z => z.Name == "Matched Prior Redemptions");
if (m20 == null) { m20 = table.AddMeasure("Matched Prior Redemptions", "VAR Matched =\n    FILTER(\n        VALUES(DimDate[Date]),\n        VAR CurrentDate = DimDate[Date]\n        VAR PriorDate = EDATE(CurrentDate, -12)\n        VAR CurrentOK = CALCULATE(MAX(DimDate[EligibleFlag])) = 1\n        VAR PriorOK = CALCULATE(MAX(DimDate[EligibleFlag]), REMOVEFILTERS(DimDate), DimDate[Date] = PriorDate) = 1\n        RETURN CurrentOK && PriorOK && NOT(MONTH(CurrentDate) = 2 && DAY(CurrentDate) = 29)\n    )\nRETURN IF(\n    HASONEVALUE(DimDate[Year]),\n    SUMX(Matched,\n        VAR PriorDate = EDATE(DimDate[Date], -12)\n        RETURN CALCULATE([Ticket Redemptions], REMOVEFILTERS(DimDate), DimDate[Date] = PriorDate)\n    )\n)", "03 Matched YoY"); }
m20.Expression = "VAR Matched =\n    FILTER(\n        VALUES(DimDate[Date]),\n        VAR CurrentDate = DimDate[Date]\n        VAR PriorDate = EDATE(CurrentDate, -12)\n        VAR CurrentOK = CALCULATE(MAX(DimDate[EligibleFlag])) = 1\n        VAR PriorOK = CALCULATE(MAX(DimDate[EligibleFlag]), REMOVEFILTERS(DimDate), DimDate[Date] = PriorDate) = 1\n        RETURN CurrentOK && PriorOK && NOT(MONTH(CurrentDate) = 2 && DAY(CurrentDate) = 29)\n    )\nRETURN IF(\n    HASONEVALUE(DimDate[Year]),\n    SUMX(Matched,\n        VAR PriorDate = EDATE(DimDate[Date], -12)\n        RETURN CALCULATE([Ticket Redemptions], REMOVEFILTERS(DimDate), DimDate[Date] = PriorDate)\n    )\n)";
m20.DisplayFolder = "03 Matched YoY";
m20.FormatString = "#,0";
m20.Description = "";
var m21 = table.Measures.FirstOrDefault(z => z.Name == "Matched YoY Growth");
if (m21 == null) { m21 = table.AddMeasure("Matched YoY Growth", "DIVIDE([Matched Current Redemptions] - [Matched Prior Redemptions], [Matched Prior Redemptions])", "03 Matched YoY"); }
m21.Expression = "DIVIDE([Matched Current Redemptions] - [Matched Prior Redemptions], [Matched Prior Redemptions])";
m21.DisplayFolder = "03 Matched YoY";
m21.FormatString = "0.0%";
m21.Description = "";
var m22 = table.Measures.FirstOrDefault(z => z.Name == "Calendar Days");
if (m22 == null) { m22 = table.AddMeasure("Calendar Days", "COUNTROWS(DimDate)", "04 Quality"); }
m22.Expression = "COUNTROWS(DimDate)";
m22.DisplayFolder = "04 Quality";
m22.FormatString = "#,0";
m22.Description = "";
var m23 = table.Measures.FirstOrDefault(z => z.Name == "Missing Calendar Days");
if (m23 == null) { m23 = table.AddMeasure("Missing Calendar Days", "CALCULATE(COUNTROWS(DimDate), KEEPFILTERS(DimDate[ObservedFlag] = 0))", "04 Quality"); }
m23.Expression = "CALCULATE(COUNTROWS(DimDate), KEEPFILTERS(DimDate[ObservedFlag] = 0))";
m23.DisplayFolder = "04 Quality";
m23.FormatString = "#,0";
m23.Description = "";
var m24 = table.Measures.FirstOrDefault(z => z.Name == "Sparse or Boundary Days");
if (m24 == null) { m24 = table.AddMeasure("Sparse or Boundary Days", "CALCULATE(COUNTROWS(DimDate), KEEPFILTERS(DimDate[SparseFlag] = 1))", "04 Quality"); }
m24.Expression = "CALCULATE(COUNTROWS(DimDate), KEEPFILTERS(DimDate[SparseFlag] = 1))";
m24.DisplayFolder = "04 Quality";
m24.FormatString = "#,0";
m24.Description = "";
var m25 = table.Measures.FirstOrDefault(z => z.Name == "Calendar Day Observation Rate");
if (m25 == null) { m25 = table.AddMeasure("Calendar Day Observation Rate", "DIVIDE([Observed Days],[Calendar Days])", "04 Quality"); }
m25.Expression = "DIVIDE([Observed Days],[Calendar Days])";
m25.DisplayFolder = "04 Quality";
m25.FormatString = "0.0%";
m25.Description = "Not service availability.";
var m26 = table.Measures.FirstOrDefault(z => z.Name == "Anomaly Candidates");
if (m26 == null) { m26 = table.AddMeasure("Anomaly Candidates", "COUNTROWS(Anomalies)", "04 Quality"); }
m26.Expression = "COUNTROWS(Anomalies)";
m26.DisplayFolder = "04 Quality";
m26.FormatString = "#,0";
m26.Description = "";
var m27 = table.Measures.FirstOrDefault(z => z.Name == "Cluster Days");
if (m27 == null) { m27 = table.AddMeasure("Cluster Days", "DISTINCTCOUNT(ClusterDays[Date])", "05 Profiles"); }
m27.Expression = "DISTINCTCOUNT(ClusterDays[Date])";
m27.DisplayFolder = "05 Profiles";
m27.FormatString = "#,0";
m27.Description = "";
var m28 = table.Measures.FirstOrDefault(z => z.Name == "Cluster Mean Daily Demand");
if (m28 == null) { m28 = table.AddMeasure("Cluster Mean Daily Demand", "AVERAGE(ClusterDays[Redemptions])", "05 Profiles"); }
m28.Expression = "AVERAGE(ClusterDays[Redemptions])";
m28.DisplayFolder = "05 Profiles";
m28.FormatString = "#,0.0";
m28.Description = "";
var m29 = table.Measures.FirstOrDefault(z => z.Name == "Cluster Median Daily Demand");
if (m29 == null) { m29 = table.AddMeasure("Cluster Median Daily Demand", "MEDIAN(ClusterDays[Redemptions])", "05 Profiles"); }
m29.Expression = "MEDIAN(ClusterDays[Redemptions])";
m29.DisplayFolder = "05 Profiles";
m29.FormatString = "#,0.0";
m29.Description = "";
var m30 = table.Measures.FirstOrDefault(z => z.Name == "Forecast Actual");
if (m30 == null) { m30 = table.AddMeasure("Forecast Actual", "IF(HASONEVALUE(ForecastTest[Model]),\n    SUM(ForecastTest[Actual])\n)", "06 Forecast"); }
m30.Expression = "IF(HASONEVALUE(ForecastTest[Model]),\n    SUM(ForecastTest[Actual])\n)";
m30.DisplayFolder = "06 Forecast";
m30.FormatString = "#,0";
m30.Description = "Select one model to avoid duplicated actuals.";
var m31 = table.Measures.FirstOrDefault(z => z.Name == "Forecast Prediction");
if (m31 == null) { m31 = table.AddMeasure("Forecast Prediction", "IF(HASONEVALUE(ForecastTest[Model]),\n    SUM(ForecastTest[Prediction])\n)", "06 Forecast"); }
m31.Expression = "IF(HASONEVALUE(ForecastTest[Model]),\n    SUM(ForecastTest[Prediction])\n)";
m31.DisplayFolder = "06 Forecast";
m31.FormatString = "#,0";
m31.Description = "Select one model to avoid duplicated actuals.";
var m32 = table.Measures.FirstOrDefault(z => z.Name == "Forecast MAE");
if (m32 == null) { m32 = table.AddMeasure("Forecast MAE", "IF(HASONEVALUE(ForecastTest[Model]),\n    AVERAGEX(ForecastTest, ABS(ForecastTest[Prediction] - ForecastTest[Actual]))\n)", "06 Forecast"); }
m32.Expression = "IF(HASONEVALUE(ForecastTest[Model]),\n    AVERAGEX(ForecastTest, ABS(ForecastTest[Prediction] - ForecastTest[Actual]))\n)";
m32.DisplayFolder = "06 Forecast";
m32.FormatString = "#,0.0";
m32.Description = "Select one model to avoid duplicated actuals.";
var m33 = table.Measures.FirstOrDefault(z => z.Name == "Forecast RMSE");
if (m33 == null) { m33 = table.AddMeasure("Forecast RMSE", "IF(HASONEVALUE(ForecastTest[Model]),\n    SQRT(AVERAGEX(ForecastTest, POWER(ForecastTest[Prediction] - ForecastTest[Actual], 2)))\n)", "06 Forecast"); }
m33.Expression = "IF(HASONEVALUE(ForecastTest[Model]),\n    SQRT(AVERAGEX(ForecastTest, POWER(ForecastTest[Prediction] - ForecastTest[Actual], 2)))\n)";
m33.DisplayFolder = "06 Forecast";
m33.FormatString = "#,0.0";
m33.Description = "Select one model to avoid duplicated actuals.";
var m34 = table.Measures.FirstOrDefault(z => z.Name == "Forecast WAPE");
if (m34 == null) { m34 = table.AddMeasure("Forecast WAPE", "IF(HASONEVALUE(ForecastTest[Model]),\n    DIVIDE(SUMX(ForecastTest,ABS(ForecastTest[Prediction]-ForecastTest[Actual])),SUM(ForecastTest[Actual]))\n)", "06 Forecast"); }
m34.Expression = "IF(HASONEVALUE(ForecastTest[Model]),\n    DIVIDE(SUMX(ForecastTest,ABS(ForecastTest[Prediction]-ForecastTest[Actual])),SUM(ForecastTest[Actual]))\n)";
m34.DisplayFolder = "06 Forecast";
m34.FormatString = "0.0%";
m34.Description = "Select one model to avoid duplicated actuals.";
var m35 = table.Measures.FirstOrDefault(z => z.Name == "Forecast Bias");
if (m35 == null) { m35 = table.AddMeasure("Forecast Bias", "IF(HASONEVALUE(ForecastTest[Model]),\n    DIVIDE(SUMX(ForecastTest,ForecastTest[Prediction]-ForecastTest[Actual]),SUM(ForecastTest[Actual]))\n)", "06 Forecast"); }
m35.Expression = "IF(HASONEVALUE(ForecastTest[Model]),\n    DIVIDE(SUMX(ForecastTest,ForecastTest[Prediction]-ForecastTest[Actual]),SUM(ForecastTest[Actual]))\n)";
m35.DisplayFolder = "06 Forecast";
m35.FormatString = "0.0%";
m35.Description = "Select one model to avoid duplicated actuals.";
var m36 = table.Measures.FirstOrDefault(z => z.Name == "Forecast Evaluation Days");
if (m36 == null) { m36 = table.AddMeasure("Forecast Evaluation Days", "IF(HASONEVALUE(ForecastTest[Model]),\n    COUNTROWS(ForecastTest)\n)", "06 Forecast"); }
m36.Expression = "IF(HASONEVALUE(ForecastTest[Model]),\n    COUNTROWS(ForecastTest)\n)";
m36.DisplayFolder = "06 Forecast";
m36.FormatString = "#,0";
m36.Description = "Select one model to avoid duplicated actuals.";
var m37 = table.Measures.FirstOrDefault(z => z.Name == "Winner Band Coverage");
if (m37 == null) { m37 = table.AddMeasure("Winner Band Coverage", "IF(\n    SELECTEDVALUE(ForecastTest[Model]) = \"Histogram gradient boosting\",\n    DIVIDE(COUNTROWS(FILTER(ForecastTest,ForecastTest[Actual]>=ForecastTest[Lower] && ForecastTest[Actual]<=ForecastTest[Upper])),COUNTROWS(ForecastTest))\n)", "06 Forecast"); }
m37.Expression = "IF(\n    SELECTEDVALUE(ForecastTest[Model]) = \"Histogram gradient boosting\",\n    DIVIDE(COUNTROWS(FILTER(ForecastTest,ForecastTest[Actual]>=ForecastTest[Lower] && ForecastTest[Actual]<=ForecastTest[Upper])),COUNTROWS(ForecastTest))\n)";
m37.DisplayFolder = "06 Forecast";
m37.FormatString = "0.0%";
m37.Description = "Validation-calibrated heuristic band; winner only.";
var m38 = table.Measures.FirstOrDefault(z => z.Name == "Benchmark WAPE");
if (m38 == null) { m38 = table.AddMeasure("Benchmark WAPE", "DIVIDE(SELECTEDVALUE(ModelMetrics[WAPE_pct]),100)", "06 Forecast"); }
m38.Expression = "DIVIDE(SELECTEDVALUE(ModelMetrics[WAPE_pct]),100)";
m38.DisplayFolder = "06 Forecast";
m38.FormatString = "0.0%";
m38.Description = "Fixed precomputed benchmark; use one model and split.";
var m39 = table.Measures.FirstOrDefault(z => z.Name == "Modeled Demand");
if (m39 == null) { m39 = table.AddMeasure("Modeled Demand", "IF(HASONEVALUE(DimScenario[Scenario]),\n    SUM(CapacityPlan[Demand])\n)", "07 Capacity"); }
m39.Expression = "IF(HASONEVALUE(DimScenario[Scenario]),\n    SUM(CapacityPlan[Demand])\n)";
m39.DisplayFolder = "07 Capacity";
m39.FormatString = "#,0";
m39.Description = "Hypothetical only; select one scenario.";
var m40 = table.Measures.FirstOrDefault(z => z.Name == "Planned Capacity");
if (m40 == null) { m40 = table.AddMeasure("Planned Capacity", "IF(HASONEVALUE(DimScenario[Scenario]),\n    SUM(CapacityPlan[Capacity])\n)", "07 Capacity"); }
m40.Expression = "IF(HASONEVALUE(DimScenario[Scenario]),\n    SUM(CapacityPlan[Capacity])\n)";
m40.DisplayFolder = "07 Capacity";
m40.FormatString = "#,0";
m40.Description = "Hypothetical only; select one scenario.";
var m41 = table.Measures.FirstOrDefault(z => z.Name == "Planned Dispatches");
if (m41 == null) { m41 = table.AddMeasure("Planned Dispatches", "IF(HASONEVALUE(DimScenario[Scenario]),\n    SUM(CapacityPlan[Dispatches])\n)", "07 Capacity"); }
m41.Expression = "IF(HASONEVALUE(DimScenario[Scenario]),\n    SUM(CapacityPlan[Dispatches])\n)";
m41.DisplayFolder = "07 Capacity";
m41.FormatString = "#,0";
m41.Description = "Hypothetical only; select one scenario.";
var m42 = table.Measures.FirstOrDefault(z => z.Name == "Uncovered Demand");
if (m42 == null) { m42 = table.AddMeasure("Uncovered Demand", "IF(HASONEVALUE(DimScenario[Scenario]),\n    SUM(CapacityPlan[Uncovered])\n)", "07 Capacity"); }
m42.Expression = "IF(HASONEVALUE(DimScenario[Scenario]),\n    SUM(CapacityPlan[Uncovered])\n)";
m42.DisplayFolder = "07 Capacity";
m42.FormatString = "#,0";
m42.Description = "Hypothetical only; select one scenario.";
var m43 = table.Measures.FirstOrDefault(z => z.Name == "Served Modeled Demand");
if (m43 == null) { m43 = table.AddMeasure("Served Modeled Demand", "IF(HASONEVALUE(DimScenario[Scenario]),[Modeled Demand]-[Uncovered Demand])", "07 Capacity"); }
m43.Expression = "IF(HASONEVALUE(DimScenario[Scenario]),[Modeled Demand]-[Uncovered Demand])";
m43.DisplayFolder = "07 Capacity";
m43.FormatString = "#,0";
m43.Description = "";
var m44 = table.Measures.FirstOrDefault(z => z.Name == "Modeled Coverage");
if (m44 == null) { m44 = table.AddMeasure("Modeled Coverage", "DIVIDE([Served Modeled Demand],[Modeled Demand])", "07 Capacity"); }
m44.Expression = "DIVIDE([Served Modeled Demand],[Modeled Demand])";
m44.DisplayFolder = "07 Capacity";
m44.FormatString = "0.0%";
m44.Description = "Not observed passenger service level.";
var m45 = table.Measures.FirstOrDefault(z => z.Name == "Modeled Capacity Loading");
if (m45 == null) { m45 = table.AddMeasure("Modeled Capacity Loading", "DIVIDE([Served Modeled Demand],[Planned Capacity])", "07 Capacity"); }
m45.Expression = "DIVIDE([Served Modeled Demand],[Planned Capacity])";
m45.DisplayFolder = "07 Capacity";
m45.FormatString = "0.0%";
m45.Description = "Not actual vessel utilization.";
var m46 = table.Measures.FirstOrDefault(z => z.Name == "Capacity Coverage Color");
if (m46 == null) { m46 = table.AddMeasure("Capacity Coverage Color", "SWITCH(TRUE(), ISBLANK([Modeled Coverage]), \"#DAE5E8\", [Modeled Coverage]>=0.95, \"#007E87\", [Modeled Coverage]>=0.80, \"#E4AE52\", \"#C85C4D\")", "08 Presentation"); }
m46.Expression = "SWITCH(TRUE(), ISBLANK([Modeled Coverage]), \"#DAE5E8\", [Modeled Coverage]>=0.95, \"#007E87\", [Modeled Coverage]>=0.80, \"#E4AE52\", \"#C85C4D\")";
m46.DisplayFolder = "08 Presentation";
m46.FormatString = "General";
m46.Description = "Illustrative coverage thresholds; field-value formatting.";
var m47 = table.Measures.FirstOrDefault(z => z.Name == "Demand Intensity Color");
if (m47 == null) { m47 = table.AddMeasure("Demand Intensity Color", "SWITCH(TRUE(), ISBLANK([Mean Interval Demand]), \"#DAE5E8\", [Mean Interval Demand]>=250, \"#075063\", [Mean Interval Demand]>=100, \"#55B8B0\", \"#EDF8F5\")", "08 Presentation"); }
m47.Expression = "SWITCH(TRUE(), ISBLANK([Mean Interval Demand]), \"#DAE5E8\", [Mean Interval Demand]>=250, \"#075063\", [Mean Interval Demand]>=100, \"#55B8B0\", \"#EDF8F5\")";
m47.DisplayFolder = "08 Presentation";
m47.FormatString = "General";
m47.Description = "Illustrative heatmap thresholds, not capacity limits.";
