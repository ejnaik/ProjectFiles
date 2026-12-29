# Interview preparation

**Why change from telecom?** The earlier table had no genuine text. Olist has real written feedback and customer-linked order histories, so the text comparison is meaningful. It is non-contractual, so the target is a defined 90-day order-inactivity proxy rather than actual subscription cancellation.

**Why 30-day snapshot and chronological splits?** Prevent outcome leakage: only data known as of cutoff can be used. Leave a 90-day maturation gap before subsequent folds. Olist's order-specific customer_id must map to customer_unique_id for repeat activity.

**Why report repeat AP as well as inactivity recall?** About 99.1% are inactive in the full holdout, so majority precision and accuracy appear high even with random targeting. Repeat AP is sensitive to the rare event; random ranking has 0.903% AP.

**Why did LLM not improve?** A customer writes a review for a product or delivery experience; this isn't necessarily predictive of purchasing again. Sparse repeats, narrow observation and noisy issue labels limit utility. Four-way matched weighted test and uncertainty avoid unjustified improvement claims. Local Qwen did not outperform the baseline or rating-only complaint heuristic. A scientifically credible negative finding is preferable to invented lift.

**Where does LLM matter?** Extract structured topic hypotheses from genuine Portuguese review text, not generate synthetic logs. Policy grounding can help a reviewer identify appropriate support processes, but category accuracy was only 40% on a small audit and all decisions require human confirmation. Use LLM for language interpretation, not risk probability or offer authorization.

**What is RAG/SHAP?** FAISS retrieves a relevant illustrative policy, LangChain LCEL composes routing/retrieval/draft/validation. The public draft is a verified template, not live generation. XGBoost native TreeSHAP decomposes inactivity log-odds; attribution is predictive not causal.

**What next?** Larger longitudinal repeat cohort or actual subscription data, stronger multilingual model and human labels, uplift/causal treatment A/B test, compare outreach costs and retention outcomes.
