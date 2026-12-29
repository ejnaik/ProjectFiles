-- Star-schema indexes and views built by pipeline.py.
CREATE UNIQUE INDEX ix_date ON dim_date(date);
CREATE UNIQUE INDEX ix_time ON dim_time(quarter);
CREATE UNIQUE INDEX ix_timestamp ON fact_ticket_interval(timestamp);
CREATE INDEX ix_fact_date ON fact_ticket_interval(date);
CREATE INDEX ix_fact_quarter ON fact_ticket_interval(quarter);
CREATE VIEW v_daily_demand AS
SELECT d.date, d.year, d.month, d.weekday, d.weekend, d.season, d.eligible,
       COUNT(f.timestamp) AS observed_buckets, SUM(f.sales) AS sales,
       SUM(f.redemptions) AS redemptions
FROM dim_date d LEFT JOIN fact_ticket_interval f ON d.date=f.date GROUP BY d.date;
CREATE VIEW v_hourly_profile AS
SELECT d.year, d.season, d.weekday, t.hour, COUNT(*) AS observed_buckets,
 SUM(f.sales) AS sales, SUM(f.redemptions) AS redemptions, AVG(f.redemptions) AS mean_per_observed_bucket
FROM fact_ticket_interval f JOIN dim_date d USING(date) JOIN dim_time t USING(quarter)
GROUP BY d.year,d.season,d.weekday,t.hour;
