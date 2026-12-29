// Each named block is a separate Power Query. Paste into Advanced Editor.
// GetCsv (function; disable load)
(path as text, optional compressed as nullable logical) as table =>
let
    Base = "https://raw.githubusercontent.com",
    B = Web.Contents(Base,[RelativePath="ejnaik/ProjectFiles/main/Toronto_Ferry_Operations_Analytics/" & path]),
    Content = if compressed = true then Binary.Decompress(B, Compression.GZip) else B,
    Rows = Csv.Document(Content,[Delimiter=",",Encoding=65001,QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Rows,[PromoteAllScalars=true])
in Headers

// FactInterval (261,538 rows; one row per recorded 15-minute interval)
let
    Source = Table.Combine(List.Transform({2015..2025},each GetCsv("data/raw/ferry_" & Text.From(_) & ".csv.gz",true))),
    Renamed = Table.RenameColumns(Source,{{"_id","IntervalID"},{"Redemption Count","Redemptions"},{"Sales Count","Sales"}}),
    Typed = Table.TransformColumnTypes(Renamed,{{"IntervalID",Int64.Type},{"Timestamp",type datetime},{"Sales",Int64.Type},{"Redemptions",Int64.Type}},"en-US"),
    Dates = Table.AddColumn(Typed,"Date",each Date.From([Timestamp]),type date),
    Quarters = Table.AddColumn(Dates,"Quarter",each Time.Hour(DateTime.Time([Timestamp]))*4+Number.IntegerDivide(Time.Minute(DateTime.Time([Timestamp])),15),Int64.Type)
in Quarters

// DimDate (3,888 contiguous date rows; includes explicit flags)
let
    Source = GetCsv("outputs/bi/daily.csv"),
    Keep = Table.SelectColumns(Source,{"date","year","month","weekday","season","weekend","observed","eligible","low_coverage","observed_buckets"}),
    Renamed=Table.RenameColumns(Keep,{{"date","Date"},{"year","Year"},{"month","MonthNumber"},{"weekday","WeekdayNumber"},{"season","Season"},{"weekend","Weekend"},{"observed","Observed"},{"eligible","Eligible"},{"low_coverage","Sparse"},{"observed_buckets","ObservedBuckets"}}),
    Typed = Table.TransformColumnTypes(Renamed,{{"Date",type date},{"Year",Int64.Type},{"MonthNumber",Int64.Type},{"WeekdayNumber",Int64.Type},{"ObservedBuckets",Int64.Type}},"en-US"),
    Booleans = Table.TransformColumns(Typed,{{"Weekend",each if Text.Lower(Text.From(_))="true" then 1 else 0,Int64.Type},{"Observed",each if Text.Lower(Text.From(_))="true" then 1 else 0,Int64.Type},{"Eligible",each if Text.Lower(Text.From(_))="true" then 1 else 0,Int64.Type},{"Sparse",each if Text.Lower(Text.From(_))="true" then 1 else 0,Int64.Type}}),
    Names=Table.RenameColumns(Booleans,{{"Weekend","WeekendFlag"},{"Observed","ObservedFlag"},{"Eligible","EligibleFlag"},{"Sparse","SparseFlag"}}),
    MonthName=Table.AddColumn(Names,"MonthName",each Date.ToText([Date],"MMM","en-US"),type text),
    WeekdayName=Table.AddColumn(MonthName,"WeekdayName",each Date.ToText([Date],"ddd","en-US"),type text),
    DayType=Table.AddColumn(WeekdayName,"DayType",each if [WeekendFlag]=1 then "Weekend" else "Weekday",type text),
    SeasonOrder=Table.AddColumn(DayType,"SeasonOrder",each List.PositionOf({"Winter","Spring","Summer","Autumn"},[Season])+1,Int64.Type)
in SeasonOrder

// DimTime
let
    Source=Table.FromList({0..95},Splitter.SplitByNothing(),{"Quarter"}),
    Typed=Table.TransformColumnTypes(Source,{{"Quarter",Int64.Type}}),
    Hours=Table.AddColumn(Typed,"Hour",each Number.IntegerDivide([Quarter],4),Int64.Type),
    Label=Table.AddColumn(Hours,"TimeLabel",each Text.PadStart(Text.From([Hour]),2,"0")&":"&Text.PadStart(Text.From(Number.Mod([Quarter],4)*15),2,"0"),type text)
in Label

// ForecastTest (351 days x 5 models; Model must be single-select for scalar measures)
let
    Source=GetCsv("outputs/bi/test_predictions.csv"),
    Typed=Table.TransformColumnTypes(Source,{{"date",type date},{"actual",type number},{"prediction",type number},{"lower_90_heuristic",type number},{"upper_90_heuristic",type number},{"Weekly naive",type number},{"Annual naive",type number},{"Ridge",type number},{"Random forest",type number},{"Histogram gradient boosting",type number}},"en-US"),
    Remove=Table.RemoveColumns(Typed,{"prediction"}),
    Long=Table.Unpivot(Remove,{"Weekly naive","Annual naive","Ridge","Random forest","Histogram gradient boosting"},"Model","Prediction"),
    Renamed=Table.RenameColumns(Long,{{"date","Date"},{"actual","Actual"},{"lower_90_heuristic","Lower"},{"upper_90_heuristic","Upper"}})
in Renamed

// ForecastFuture (historical seven-day recursive outlook; no relationship to DimDate)
let
    Source=GetCsv("outputs/bi/forecast_7day.csv"),
    Typed=Table.TransformColumnTypes(Source,{{"date",type date},{"prediction",type number},{"lower_90_heuristic",type number},{"upper_90_heuristic",type number}},"en-US")
in Typed

// ModelMetrics (fixed original validation + test score table)
let
    Source=GetCsv("outputs/bi/model_metrics.csv"),
    Typed=Table.TransformColumnTypes(Source,{{"MAE",type number},{"RMSE",type number},{"WAPE_pct",type number},{"bias_pct",type number},{"days",Int64.Type}},"en-US")
in Typed

// DimScenario
let
    Source=GetCsv("outputs/bi/capacity_scenarios.csv"),
    Keep=Table.SelectColumns(Source,{"scenario","demand_multiplier","assumed_seats_per_dispatch","max_dispatches_per_hour","dispatch_budget"}),
    Names=Table.RenameColumns(Keep,{{"scenario","Scenario"}}),
    Typed=Table.TransformColumnTypes(Names,{{"demand_multiplier",type number},{"assumed_seats_per_dispatch",Int64.Type},{"max_dispatches_per_hour",Int64.Type},{"dispatch_budget",Int64.Type}},"en-US")
in Typed

// CapacityPlan (4 alternative scenarios x 24 hours)
let
    Source=GetCsv("outputs/bi/capacity_plan.csv"),
    Names=Table.RenameColumns(Source,{{"scenario","Scenario"},{"hour","Hour"},{"demand","Demand"},{"dispatches","Dispatches"},{"capacity","Capacity"},{"uncovered_demand","Uncovered"}}),
    Typed=Table.TransformColumnTypes(Names,{{"Hour",Int64.Type},{"Demand",type number},{"Dispatches",Int64.Type},{"Capacity",type number},{"Uncovered",type number}},"en-US")
in Typed

// ClusterDays
let
    Source=GetCsv("outputs/bi/demand_cluster_days.csv"),
    Names=Table.RenameColumns(Source,{{"date","Date"},{"cluster","Cluster"},{"redemptions","Redemptions"},{"window_redemptions","WindowRedemptions"}}),
    Typed=Table.TransformColumnTypes(Names,{{"Date",type date},{"Cluster",Int64.Type},{"Redemptions",type number},{"WindowRedemptions",type number}},"en-US")
in Typed

// ClusterProfiles (long-form learned centers)
let
    Source=GetCsv("outputs/bi/demand_cluster_profiles.csv"),
    Long=Table.UnpivotOtherColumns(Source,{"cluster"},"Hour","Share"),
    Typed=Table.TransformColumnTypes(Long,{{"cluster",Int64.Type},{"Hour",Int64.Type},{"Share",type number}},"en-US")
in Typed

// ClusterValidation
let
    Source=GetCsv("outputs/bi/cluster_validation.csv"),
    Typed=Table.TransformColumnTypes(Source,{{"k",Int64.Type},{"silhouette",type number}},"en-US")
in Typed

// Anomalies (precomputed from historical same-weekday rolling median/MAD)
let
    Source=GetCsv("outputs/bi/anomalies.csv"),
    Names=Table.RenameColumns(Source,{{"date","Date"},{"redemptions","Redemptions"},{"trailing_weekday_median","TrailingMedian"},{"robust_z","RobustZ"}}),
    Typed=Table.TransformColumnTypes(Names,{{"Date",type date},{"Redemptions",type number},{"TrailingMedian",type number},{"RobustZ",type number}},"en-US")
in Typed
