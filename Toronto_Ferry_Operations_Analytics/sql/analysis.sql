-- Run after python pipeline.py: sqlite3 -header -column outputs/ferry_analytics.db < sql/analysis.sql
-- Yearly KPIs; ratio is not cohort conversion.
SELECT year, COUNT(*) AS calendar_days, COUNT(redemptions) AS observed_days,
 SUM(sales) AS sales, SUM(redemptions) AS redemptions,
 ROUND(1.0*SUM(redemptions)/NULLIF(SUM(sales),0),3) AS redemption_sales_ratio
FROM v_daily_demand GROUP BY year ORDER BY year;
-- Cumulative rolling demand; calendar missing records remain NULL.
WITH rolled AS (
 SELECT date, year, redemptions, ROUND(AVG(redemptions) OVER(
 ORDER BY date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW),1) AS moving_average
 FROM v_daily_demand
) SELECT date,redemptions,moving_average FROM rolled WHERE year=2025 ORDER BY date;
-- Most intense observed hour/day-type groups, normalized for differing interval coverage.
SELECT season, weekday,hour,SUM(redemptions) AS demand,
 ROUND(1.0*SUM(redemptions)/SUM(observed_buckets),2) AS mean_per_observed_bucket
FROM v_hourly_profile GROUP BY season,weekday,hour ORDER BY mean_per_observed_bucket DESC LIMIT 15;
-- Matched date year-over-year comparison: same month and day, no missing-day imputation.
WITH paired AS (
 SELECT a.date,a.redemptions AS current_redemptions,b.redemptions AS prior_redemptions
 FROM v_daily_demand a JOIN v_daily_demand b
 ON b.date=date(a.date,'-1 year')
 WHERE a.year=2025 AND a.eligible=1 AND b.eligible=1
)
SELECT COUNT(*) AS matched_days,SUM(current_redemptions) AS current_total,SUM(prior_redemptions) AS prior_total,
 ROUND(100.0*(SUM(current_redemptions)-SUM(prior_redemptions))/NULLIF(SUM(prior_redemptions),0),2) AS change_pct FROM paired;
-- Pareto: contribution of each observed day to annual demand.
WITH ranked AS (
 SELECT year,date,redemptions,
 SUM(redemptions) OVER(PARTITION BY year ORDER BY redemptions DESC,date ROWS UNBOUNDED PRECEDING) AS cumulative,
 SUM(redemptions) OVER(PARTITION BY year) AS annual FROM v_daily_demand WHERE redemptions IS NOT NULL
)
SELECT year,date,redemptions,ROUND(100.0*cumulative/NULLIF(annual,0),2) AS cumulative_pct
FROM ranked ORDER BY year,redemptions DESC LIMIT 25;
