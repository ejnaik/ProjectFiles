# Original repository migration
Source: https://github.com/ejnaik/ProjectFiles/tree/main/StockMarketPredictor

- Replaced LangGraph orchestration with LangChain-only tool calling in chat_agent.py and optional financial_agent.py dashboard briefs.
- Replaced random NLP fallback with real bundled supervised topic model; kept sentiment honest and separate.
- Added /chat, /chat/stream, /nlp/classify and /nlp/metrics while retaining /predict, /health, /chart and /backtest.
- Added responsive HTML chat with recent conversation history, actionable status, evidence, headline analysis and cancellation.
- Restored a reproducible trained model with aggregate evaluation metadata; raw training input, per-record predictions and dataset hashes remain private.
- Added secure .env example, credential exclusion, ready-to-run launcher and tests.
- The user-provided key was deliberately not stored, transmitted, or committed. Rotate the exposed key and use a replacement locally.
- The FinIntel AI migration affects only StockMarketPredictor; other repository project folders are unchanged. Obsolete LangGraph code and superseded setup instructions are removed from the upgraded tree while remaining in Git history.
