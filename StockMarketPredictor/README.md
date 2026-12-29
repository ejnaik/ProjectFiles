# FinIntel AI v4.0 — Multi-Source Financial Research & Intelligence Agent
**Multi-source financial research workbench** — LangChain-only upgrade to the original StockMarketPredictor.

FinIntel combines a trained financial topic classifier, next-session research forecasts, risk monitoring, chronological validation, persistent Chroma retrieval, and a conversational financial research assistant. The chatbot uses **LangChain's tool-calling and streaming APIs**, never LangGraph. It runs locally without a key using deterministic analytical answers; with a valid new OpenAI key it streams conversational LLM responses.

## Live Demo

**[Launch FinIntel AI — Research Assistant](https://finintel-ai-qsdh.onrender.com/)**

- [Forecasting Dashboard](https://finintel-ai-qsdh.onrender.com/forecasts)
- [Interactive API Documentation](https://finintel-ai-qsdh.onrender.com/docs)

Hosted on Render's free plan in local (deterministic) mode. The first request may take longer after inactivity. This is an unauthenticated portfolio demo; use sample or non-sensitive data only.

## Forecast public stocks with Yahoo Finance

Open the **[Forecasting Dashboard](https://finintel-ai-qsdh.onrender.com/forecasts)**, choose **Yahoo Finance · daily history**, enter a ticker (e.g. `AAPL`, `MSFT`, `NVDA`, `RELIANCE.NS`, `TCS.NS`, `INFY.NS`), select 1, 3 or 5 years, and click **Analyze**. The default lookback is 3 years; the optional cutoff date is interpreted as midnight UTC. Only trading sessions strictly before that UTC date are eligible; the current UTC day's bar is never used.

- The app requests retrospective, adjusted daily OHLCV from Yahoo Finance via yfinance on demand. The displayed close and forecast interval use the listing's currency where the provider supplies it. See returned session dates, data retrieval time, source link and stale-data warnings.
- Daily returns, lagged momentum, volatility, trading range, volume and gaps feed the existing XGBoost model. A zero-return benchmark is evaluated alongside it with three expanding time-series folds. Model selection uses folds 1–2; fold 3 remains the selection holdout. The final forecast is recalibrated with prior labels. The baseline is allowed to win.
- This is price-only forecasting, not current-news-driven prediction or a live exchange feed. Retrospective adjusted prices can reflect subsequent corporate actions, so the evaluation is not a strictly point-in-time reconstruction. No trading recommendations or guaranteed confidence coverage.
- Download the walk-forward predictions as CSV. Select **Original datasets · benchmark** to reproduce the bundled AAPL 2015–2017 and synthetic DEMO examples; Yahoo results are never substituted with those datasets or mixed into their storage.
- Forecast requests are serialized on the free instance; successful snapshots are cached in memory (up to eight, 15-minute cache buckets). A provider failure, invalid symbol or insufficient history returns an explicit error. No paid provider account is required, but availability and permissions are not guaranteed.
- In the Research Assistant, with external sources enabled, enter `Forecast AAPL` or `Forecast RELIANCE.NS using 3 years`. These explicit commands work in local mode; with OpenAI configured, the LangChain agent also has a dedicated `external_forecast` tool for natural-language questions. It uses the same retrospective source and methodology, with source citations.

API: `POST /market/forecast`

```json
{"ticker":"RELIANCE.NS","years":3}
```

Optional `as_of` must include a timezone. Results include source and freshness metadata, forecast, risk, validation metrics, chart and out-of-time predictions. Tests use mocked provider-shaped observations; they do not establish uninterrupted provider availability.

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
- **http://127.0.0.1:8000/** (or `/chat`) — interactive research chatbot
- **http://127.0.0.1:8000/forecasts** — quantitative dashboard
- **http://127.0.0.1:8000/docs** — interactive API

The launcher initializes missing historical and synthetic datasets on first run. The trained topic classifier is included as an artifact, so no model training or external dataset download is necessary to start. Dependencies are pinned to the tested direct versions for compatibility with the serialized scikit-learn model.

## Research workspace (v4)

The chat page has a focused two-column layout: sentiment and trained topic classification on the left (20% on desktop), and the research assistant on the right. On narrow screens the panels stack. Click **+** in the composer to attach documents, **Files** to manage selected files and local calculations, and **Settings** for research scope and provider status. The forecast dashboard remains a separate page.

Open `/` (or `/chat`). In **Settings**, select **Multi-source intelligence** (the default) for external data and uploaded materials; select **Historical dataset analysis** for the original isolated backtest and risk workflow. The existing dashboard, validated topic model, Chroma retrieval, and XGBoost/baseline evaluation remain available.

| Source/tool | Capability | Setup |
|---|---|---|
| Yahoo Finance via yfinance | Retrospective adjusted daily prices, period returns, volatility, max drawdown; includes tickers such as RELIANCE.NS | No key; provider/network access required |
| SEC EDGAR | Annual USD US-GAAP company facts, filing metadata and links, profitability/leverage ratios and peer comparisons | `SEC_USER_AGENT` (descriptive app name and real contact email); no API key |
| FRED / ALFRED | Rates, CPI, unemployment, Treasury yields and GDP by requested vintage | `FRED_API_KEY` |
| NewsAPI | Recent article metadata and source links (not article bodies) | `NEWSAPI_KEY`; plan coverage and delay apply |
| PDF | Extracted text, local TF-IDF relevance and page citations | Upload text-based PDF |
| Excel / CSV | Workbook sheets, schema, null counts, descriptive stats, grouped aggregates, correlation and exploratory regressions | Upload XLSX, XLS or CSV |

Configure external keys as GitHub Codespaces secrets for this repository, or local environment variables. `SEC_USER_AGENT=FinIntel research (your real contact email)` is a template, not a real contact. See the [SEC API documentation](https://www.sec.gov/search-filings/edgar-application-programming-interfaces), [FRED observations API](https://fred.stlouisfed.org/docs/api/fred/series_observations.html), [NewsAPI documentation](https://newsapi.org/docs/endpoints/everything) and [yfinance documentation](https://ranaroussi.github.io/yfinance/reference/api/yfinance.download.html). A configured connector is not a guarantee that a provider will respond. Market data is daily retrospective history, not a live trade feed.

### PDF, Excel and CSV workflow
1. Click **+** in the composer, choose one or more files, or drop files onto the composer. Up to 12 files/workspace, 15 MB/file; PDF at most 250 pages and 1M extracted characters; workbook at most 12 sheets, 20,000 data rows/sheet, 80 columns, 400,000 cells total.
2. Uploaded files appear as removable chips in the composer. Use **Files** to select previously uploaded files, detach them from the current scope, or delete the server copy. PDF text is indexed locally; worksheet names and column names are preserved. First rows are interpreted as headers. XLSX formulas are not executed; cached values only. Scanned/image-only or encrypted PDFs must be converted to text first (no OCR).
3. Without enabling AI file access, selected files are summarized locally and calculations can be run through **Analyze a table locally**. To allow OpenAI to receive selected excerpts, table profiles, or computed results, explicitly check **Use selected files in AI responses**. Raw upload files are not sent to external market providers. Standard chat questions and recent history are sent to OpenAI when the LLM is enabled.
4. Ask "What are the main risks described in this PDF? Cite the page.", "Sum revenue by region in the uploaded workbook.", or "Regress profitability on leverage and interest rates using the selected CSV." Use exact column names when possible.
5. Expand the source cards and export the final response as Markdown. The exported brief may contain sensitive user information.
6. Remove files when done. Parsed data persists in local SQLite under `data/research_private/` (ignored by Git and Docker); an unguessable workspace token scopes files to that browser tab/session. This is **not multi-tenant authentication**, encryption at rest, malware scanning, or a retention policy. Keep the Codespaces port private and don't expose this server publicly. Browser session loss may leave inaccessible local parsed data requiring administrative cleanup.

### Demonstration: leverage × interest-rate regimes
Download the **simulated panel** in the chat sidebar or `web/sample_financial_panel.csv` (32 synthetic observations, fictional issuers). Upload it, select it, consent to AI use and ask:
> Run an exploratory regime regression with roa as outcome, leverage as the predictor, policy_rate_pct as the rate variable, 3 as the threshold, and issuer fixed effects. Interpret the interaction coefficient, sample and limitations.

For a real-company study, configure SEC and FRED then ask:
> Estimate the association between liabilities/assets and ROA across rate regimes using AAPL, MSFT, GOOGL and META over eight years; use a 3% Fed funds threshold. Report sample selection, coefficients, robust errors and caveats.

The tool joins annual issuer financial records by fiscal period with monthly FEDFUNDS from a cutoff vintage, uses liabilities/assets and net income/ending assets, and fits an exploratory OLS interaction with issuer fixed effects and HC3 standard errors. It is not a causal study, lacks firm-clustered inference and does not represent all listed companies. SEC facts are USD US-GAAP and annual only, so use uploaded statements for unsupported issuers/markets, missing obligations or different definitions. Source cutoffs have day precision, not exact intraday release timestamps. Yahoo data may have subsequent corporate-action adjustments and is never mixed into original point-in-time forecasting. The uploads feature does not retrain the existing forecaster; the separate Yahoo Finance forecast route fits on eligible public market history.

### Research API
- `POST /research/workspaces`: create an opaque workspace token.
- `GET /research/providers`: provider configuration (no secret values).
- `POST /research/files`: multipart field `file`, header `X-Research-Workspace`.
- `GET /research/files`, `DELETE /research/files/{id}`: scoped file metadata/removal.
- `POST /research/table`: bounded numerical operations using table ID, selected upload IDs, operation and column names.
- `POST /chat/stream`: set `research_mode="multi"`, optionally `workspace_token`, `upload_ids`, `allow_upload_llm`, `external_enabled`. Existing requests default to v3 dataset mode for compatibility.

The agent uses LangChain tool calling (no LangGraph), a maximum of 12 tool calls per turn, read-only provider adapters and whitelisted structured operations. It does not execute model-generated SQL or Python. PDF/Excel/CSV file content is untrusted evidence; source-ID validation is not a guarantee of factual correctness. External connectors depend on provider terms/service, network and secrets. Verify provider outputs before use.

## Configure the AI chatbot safely

Create a fresh key through https://platform.openai.com/api-keys, then put it in the **local .env file**:
```dotenv
FININTEL_LLM=1
FININTEL_LLM_MODEL=gpt-4o-mini
OPENAI_API_KEY=YOUR_NEW_KEY_HERE
FININTEL_BRIEF_LLM=0
```
Do not use an exposed key, store it in the HTML, or commit it to GitHub. Revoke any key that was pasted into chat or source control. .env is ignored by Git and Docker. Setting FININTEL_LLM=0 explicitly disables remote calls. By default the dashboard stays deterministic to avoid unsolicited API costs; the chat route uses the key when configured. The server never returns the API key to the browser. Remote calls may send the user's question, recent conversation and eligible evidence to the provider; only supply data you may share. The app has no authentication and is intended for localhost. Add authentication, quotas, secrets management and access control before public deployment.

## Original dataset research mode: capabilities
- Explain selected forecast, model selection, uncertainty and observable risks.
- Compare XGBoost with zero-return benchmark and news ablation where available.
- Retrieve point-in-time financial documents with source identifiers.
- Analyze a pasted financial headline using the **trained topic classifier** plus a separate, disclosed sentiment heuristic.
- Remember up to eight recent messages in the browser tab for follow-ups. Changing the dataset/as-of date clears conversation context.
- Use bounded, read-only LangChain tools for forecast, risk, validation, evidence, headline classification and topic-model metrics.
- Stream status and model draft through the NDJSON endpoint. If a remote call fails or citation IDs are invalid, the final answer becomes a clearly identified deterministic brief. Source-ID validation does not guarantee factual entailment.

Dataset mode supports both historical AAPL and the synthetic DEMO asset; neither is a live stock feed. The chatbot is real-time conversational software, **not a real-time market data terminal**. For current data, import authorized dated market and news files or use the optional retrospective price connector.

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
| GET | / and /chat | Chat interface |
| POST | /chat/stream | Streaming NDJSON conversational research |
| POST | /nlp/classify | Topic + separate sentiment classification |
| GET | /nlp/metrics | Trained classifier evaluation |
| GET | /forecasts | Analytics dashboard |
| POST | /predict | Original dataset research analysis and forecast |
| POST | /market/forecast | On-demand Yahoo daily history analysis and validation |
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
docker build -t finintel-ai:4.0 .
docker run --rm --env-file .env -p 127.0.0.1:8000:8000 finintel-ai:4.0
```
The Dockerfile is prepared with non-root execution, DB initialization and a healthcheck. Persistent SQL and Chroma volumes, authenticated reverse proxy/HTTPS, secret manager, resource quotas and monitoring are needed for production. A free-tier Render demo is now available (see Live Demo above); it is not a production deployment. Full remote LLM access requires securely configured credentials and appropriate access controls.

## Tests
```bash
python build_demo.py
python -m unittest discover -s tests -v
python evaluate.py
```
For v3, seventeen tests passed in the development environment, including classifier prediction, model score file, offline chat, simulated streaming and real tool execution via a mocked language-model client, citation rejection, chat input validation, time leakage, dataset isolation and API/chart consistency. No live OpenAI call was made with the exposed user key. JavaScript syntax checked; full visual browser testing could not be performed in the executor.

For v4, `python -m unittest discover -s tests -p "test_research.py" -v` validates local CSV/Excel/PDF parsing, scoped storage, numeric operations, illustrative regression and mocked provider responses. The additional `test_research_api.py` covers HTTP uploads and LangChain tool orchestration with a mocked LLM. Test sources are synthetic or mocks, not proof of a live provider connection. Actual connector availability must be verified with the configured credentials in your deployment.

## Repository layout
This upgrade is confined to the StockMarketPredictor directory. The original project remains available through Git history. All generated runtime artifacts and credentials should stay local.
