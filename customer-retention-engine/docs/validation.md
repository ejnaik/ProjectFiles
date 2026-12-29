# Validation checklist

- Official Kaggle v2 archive checksum verified; source counts and individual CSV SHA-256s in metrics.json.
- Chronological maturation, one row per customer, review-answer cutoff, delivery timestamp gating.
- Full model ablation and matched weighted LLM pilot with 685 schema-valid local generations; 300 paired stratified bootstrap draws.
- Actual encoder inference; local CPU timing only, no claim of manual time saved.
- Forty-case qualitative text diagnostic; category accuracy 40%, no independent expert label.
- Seven model artifacts score 12 anonymized historical cases with native SHAP additivity verified.
- API, score, plan, unknown cases, validation, no original customer IDs/text, no-contact guard, metric arithmetic and model artifact tests.
- Render deployment uses the existing free service from the repository's main branch; public service is read-only advisory and never executes actions.

Local run: 17 tests, including a fixture proving that a future review, delivery and order are excluded from predictors. Regression fixtures also verify that interrupted downloads leave no partially published archive/model and that failed, corrupt or incomplete LLM cache entries are safely retried while existing valid outputs are reused.
