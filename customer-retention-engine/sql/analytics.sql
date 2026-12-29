-- All examples target the retention schema only. Never query MediShift tables.
-- Execute on your local PostgreSQL database, or authorized shared instance.

-- 1. RFM segmentation with window-function percentiles of historical value.
WITH ranked AS (
  SELECT customer_id, orders, recency_days, total_payment,
         NTILE(3) OVER (ORDER BY total_payment NULLS FIRST, customer_id) AS monetary_tertile
  FROM retention.customer_features WHERE scope = 'featured_only'
)
SELECT monetary_tertile, COUNT(*) AS customers,
       ROUND(AVG(total_payment)::numeric,2) AS average_payment_brl,
       COUNT(*) FILTER (WHERE orders >= 2) AS repeat_purchasers
FROM ranked GROUP BY monetary_tertile ORDER BY monetary_tertile;

-- 2. Join model predictions to their top TreeSHAP explanations.
SELECT p.customer_id,p.model,p.inactivity_probability,
       s.feature,s.contribution,s.rank,p.last_scored_at
FROM retention.churn_predictions AS p
JOIN retention.shap_explanations AS s
  USING (scope,customer_id,model,model_revision)
WHERE p.scope='featured_only' AND s.rank<=3
ORDER BY p.last_scored_at DESC,s.rank;

-- 3. ROI-aware simulated campaign history, not observed treatment outcomes.
SELECT scenario,focus,budget_brl,net_brl,simulated_roi,runs,last_run_at,
       DENSE_RANK() OVER (ORDER BY net_brl DESC) AS value_rank
FROM retention.retention_campaigns WHERE scope='featured_only'
ORDER BY value_rank,last_run_at DESC;

-- 4. Retrieve sampled advisory allocations from a specific campaign.
SELECT a.action, a.policy, COUNT(*) AS sampled_customers,
       ROUND(SUM(a.cost_brl)::numeric,2) AS sampled_cost_brl
FROM retention.optimized_actions AS a
JOIN retention.retention_campaigns AS r USING (scope,run_id)
WHERE a.scope='featured_only'
  AND r.run_id=(SELECT run_id FROM retention.retention_campaigns
                WHERE scope='featured_only' ORDER BY last_run_at DESC LIMIT 1)
GROUP BY a.action,a.policy;

-- 5. Explain the indexed customer risk query without modifying any rows.
EXPLAIN SELECT customer_id,risk FROM retention.customer_features
WHERE scope='featured_only' ORDER BY risk DESC LIMIT 20;
