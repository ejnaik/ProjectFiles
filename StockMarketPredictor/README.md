# FinIntel AI v3.0
**Financial Intelligence & Risk Monitoring Agent** — LangChain-only upgrade to the original StockMarketPredictor.

FinIntel combines a trained financial topic classifier, next-session research forecasts, risk monitoring, chronological validation, persistent Chroma retrieval, and a conversational financial research assistant. The chatbot uses **LangChain's tool-calling and streaming APIs**, never LangGraph. It runs locally without a key using deterministic analytical answers; with a valid new OpenAI key it streams conversational LLM responses.

## Quick start (Python 3.12 recommended)

PowerShell:
```powershell
cd StockMarketPredictor
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
python run.py
```
macOS/Linux:
```bash
cd StockMarketPredictor
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
# Edit .env locally to set a NEW OpenAI key; never commit it.
python run.py
```

Open:
- **http://127.0.0.1:8000/chat** — interactive research chatbot
- **http://127.0.0.1:8000/** — quantitative dashboard
- **http://127.0.0.1:8000/docs** — interactive API

The launcher initializes the included historical and synthetic datasets on first run. The trained topic classifier is included as an artifact, so no model training or external dataset download is necessary to start. Dependencies are pinned to the tested direct versions for compatibility with the serialized scikit-learn model.

## Configure the AI chatbot safely

Create a fresh key through https://platform.openai.com/api-keys, then put it in the **local .env file**:
```dotenv
FININTEL_LLM=1
FININTEL_LLM_MODEL=gpt-4o-mini
OPENAI_API_KEY=YOUR_NEW_KEY_HERE
FININTEL_BRIEF_LLM=0
```
Do not use an exposed key, store it in the HTML, or commit it to GitHub. Revoke any key that was pasted into chat or source control. .env is ignored by Git and Docker. Setting FININTEL_LLM=0 explicitly disables remote calls. By default the dashboard stays deterministic to avoid unsolicited API costs; the chat route uses the key when configured. The server never returns the API key to the browser. Remote calls may send the user's question, recent conversation and eligible evidence to the provider; only supply data you may share. The app has no authentication and is intended for localhost. Add authentication, quotas, secrets management and access control before public deployment.

## What the chat assistant can do
- Explain selected forecast, model selection, uncertainty and observable risks.
- Compare XGBoost with zero-return benchmark and news ablation where available.
- Retrieve point-in-time financial documents with source identifiers.
- Analyze a pasted financial headline using the **trained topic classifier** plus a separate, disclosed sentiment heuristic.
- Remember up to eight recent messages in the browser tab for follow-ups. Changing the dataset/as-of date clears conversation context.
- Use bounded, read-only LangChain tools for forecast, risk, validation, evidence, headline classification and topic-model metrics.
- Stream status and model draft through the NDJSON endpoint. If a remote call fails or citation IDs are invalid, the final answer becomes a clearly identified deterministic brief. Source-ID validation does not guarantee factual entailment.

Chat supports both historical AAPL and the synthetic DEMO asset; neither is a live stock feed. The chatbot is real-time conversational software, **not a real-time market data terminal**. For current data, import authorized dated market and news files or use the optional retrospective price connector.

### Example walkthrough
1. Select AAPL historical and ask "Compare XGBoost and the baseline on the held-out fold." The selected simple benchmark may outperform ML.
2. Follow up "What does the uncertainty interval mean?" Recent context is supplied to the chat agent.
3. Select DEMO synthetic and ask "What earnings signals and risks were available?" Inspect citations and the synthetic warning.
4. Paste "Federal Reserve raises interest rates as inflation remains stubborn" into headline analyzer; the trained classifier predicts Fed / Central Banks.
5. Ask "What is the financial topic classifier's weighted and macro F1?" The agent can inspect the real saved evaluation metrics.

## Financial NLP — actual uploaded-data training
Data supplied by the project owner: twitter_train_data.csv (16,990 rows), twitter_valid_data.csv (4,117 rows). These match the 20-category Twitter Financial News Topic taxonomy, not sentiment labels. Official metadata: https://huggingface.co/datasets/zeroshot/twitter-financial-news-topic and https://huggingface.co/datasets/zeroshot/twitter-financial-news-topic/blob/main/topic_dataset_meta.txt .

- Normalize HTML, links, case, handles and whitespace; remove ambiguous/duplicate texts.
- Choose between sparse word-only and word+character TF-IDF LinearSVC candidates on a stratified training-only internal split.
- Refit the selected model on the full cleaned training split; exclude normalized cross-split overlap from supplied validation.
- 15,334 cleaned training rows, 3,392 held-out validation rows, 579 normalized overlapping validation rows excluded.
- Actual held-out weighted F1 **0.8353**, macro F1 **0.8029**, accuracy **0.8358**. Majority weighted F1 **0.0783**.
- These are topic metrics. The uploaded CSVs contain no sentiment or event timestamps. They are not used as point-in-time market news, and no sentiment F1 is claimed.

The bundled artifact was generated by train_topic.py from the two uploaded CSVs. Only the trained model and aggregate evaluation results are included; raw uploaded text, hashes and per-record predictions are not republished. To retrain with your original files:
```bash
python train_topic.py --train /path/to/twitter_train_data.csv --valid /path/to/twitter_valid_data.csv
```
The optional train_classifier.py supports an independently labeled bullish/bearish/neutral sentiment dataset. See source metadata and verify dataset redistribution terms before republishing. Never load untrusted joblib artifacts. Build personal model artifacts locally if in doubt.

## Financial forecasting and RAG
Market data comes from the historical Plotly AAPL sample (506 sessions, 2015–2017) and a separately seeded simulated data series (700 sessions). XGBoost models next-session log return. Three chronological expanding folds, prior-only calibration, final held-out model selection evaluation, and baseline metrics are retained. The historical benchmark prefers zero return; synthetic price-plus-news ablation validates plumbing only. AAPL news is unavailable, so no simulated evidence contaminates historical data.

SQLite stores canonical prices and documents with publication and availability timestamps. Chroma persists hashed lexical vectors and retrieval enforces ticker, dataset and cutoff plus exact relevant term checks. Evidence is not a live web crawl or a semantic embedding model. Topic classifier is used solely for headline/evidence interpretation; it is not used to simulate historical model training or infer sentiment.

## Import own data
```csv
date,available_at,open,high,low,close,volume,source
2024-01-02,2024-01-03T00:00:00Z,100,104,99,103,1000000,Recorded feed
```
```csv
published_at,available_at,title,text,source,url
2024-01-02T13:00:00Z,2024-01-02T13:02:00Z,Quarterly update,Authorized short excerpt,Your source,https://example.com/source
```
```bash
python import_data.py bars YOURTICKER bars.csv
python import_data.py documents YOURTICKER docs.csv
```
Imports enter the user namespace; restart the API after import to clear caches. Require explicit timezone and at least 150 labeled trading sessions after feature warmup. Optional retrospective price connector:
```bash
pip install -r requirements-live.txt
python fetch_market.py MSFT --start 2018-01-01 --end 2025-01-01
```
The optional connector requires network/data-provider access and is not a verified live feed. Availability timestamps are assumed rather than captured from a real-time data vendor.

## API
| Method | Path | Function |
|---|---|---|
| GET | /chat | Chat interface |
| POST | /chat/stream | Streaming NDJSON conversational research |
| POST | /nlp/classify | Topic + separate sentiment classification |
| GET | /nlp/metrics | Trained classifier evaluation |
| GET | / | Analytics dashboard |
| POST | /predict | Research analysis and forecast |
| GET | /chart/{ticker} | Forecast chart |
| GET | /backtest/{ticker} | Walk-forward results |
| GET | /symbols | Available datasets |
| GET | /health | Status, not secret values |

Example NDJSON request:
```json
{"ticker":"DEMO","dataset":"synthetic","message":"Compare model performance and evidence","history":[]}
```
Streaming events: status, delta (remote model draft, when enabled), final (verified citation IDs or deterministic replacement), error. Conversation state is per browser tab; chat isn't stored server-side. The transparent local fallback still provides meaningful market and model results.

## Docker / AWS readiness
```bash
docker build -t finintel-ai:3.0 .
docker run --rm --env-file .env -p 127.0.0.1:8000:8000 finintel-ai:3.0
```
The Dockerfile is prepared with non-root execution, DB initialization and a healthcheck. Persistent SQL and Chroma volumes, authenticated reverse proxy/HTTPS, secret manager, resource quotas and monitoring are needed for production. Container build, remote API calls and actual cloud deployment were not executed during this upgrade.

## Tests
```bash
python build_demo.py
python -m unittest discover -s tests -v
python evaluate.py
```
Seventeen tests passed in the development environment, including classifier prediction, model score file, offline chat, simulated streaming and real tool execution via a mocked language-model client, citation rejection, chat input validation, time leakage, dataset isolation and API/chart consistency. No live OpenAI call was made with the exposed user key. JavaScript syntax checked; full visual browser testing could not be performed in the executor.

## Repository layout
This upgrade is confined to the StockMarketPredictor directory. The original project remains available through Git history. All generated runtime artifacts and credentials should stay local.
