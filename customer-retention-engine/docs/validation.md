# Delivery validation

- Full model training completed on 594,194 labeled rows with seeded 60/20/20 split.
- Both fitted models saved and reloaded from XGBoost JSON plus trusted fitted preprocessing artifacts.
- All 254,655 unlabeled test rows scored; verified unique IDs, valid [0,1] probabilities, and unique priority ranks. Individual predictions excluded from the archive.
- Sixteen integration tests passed, including SHAP additivity at 1e-5 precision, API schema, target-blind simulation, pre-cutoff filter and deterministic policy safeguards.
- Streamlit AppTest executed against the running FastAPI backend: loaded dashboard, selected customer, generated P06 cancellation-assistance plan, switched to opt-out case and generated P07 monitor-only plan. No app exceptions.
- Every code cell of the walkthrough notebook executed in one shared Python namespace.
- Warm local CPU latency measured on 36 calls. See benchmark.json. Remote LLM and remote embeddings are not live-tested (credentials unavailable); LangChain prompt/model/parser behavior is exercised using a fake chat model, and policy safeguards using mocked outputs. The default LCEL chain, API and Streamlit smoke test were rerun without the graph dependency.
- No actual emails, discounts, offers, account actions or public repository uploads performed.

Exact direct package versions: requirements-tested.txt.
