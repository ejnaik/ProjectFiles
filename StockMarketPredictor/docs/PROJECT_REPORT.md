# FinIntel AI v3 — evidence-based evaluation
This upgrade extends the original GitHub StockMarketPredictor and the earlier FinIntel v2.0. The primary change is the trained financial topic model and an interactive contextual LangChain chatbot.

## NLP experiment (real uploaded data)
| Metric | Value |
|---|---:|
| Raw training rows | 16,990 |
| Raw validation rows | 4,117 |
| Unique unambiguous normalized training rows | 15,334 |
| Validation rows after normalization and overlap exclusion | 3,392 |
| Cross-split duplicates excluded | 579 |
| Accuracy | 83.58% |
| Weighted F1 | 83.53% |
| Macro F1 | 80.29% |
| Majority baseline weighted F1 | 7.83% |

Internal training-only 80/20 model selection:
| Configuration | Weighted F1 | Macro F1 |
|---|---:|---:|
| Word TF-IDF, LinearSVC C=1 | 79.22% | 76.44% |
| Word + char TF-IDF C=1 | 80.29% | 77.26% |
| Word + char TF-IDF C=2 (selected) | 80.54% | 77.87% |

The held-out scores come from real model execution. The raw CSVs are 20-class financial topic data, not sentiment. There is no comparable real sentiment F1, whether from the original project or this one. The original model's reportedly 0.81 weighted F1 used a different workflow and cannot be directly compared after normalization and overlap exclusions. See artifacts/topic_metrics.json for full per-class scores and confusion matrix.

## Market forecast comparison retained from v2
| Dataset | Model | Final-fold MAE (bps) |
|---|---|---:|
| Historical AAPL | Zero-return (selected) | 72.52 |
| Historical AAPL | Price-only XGBoost | 77.36 |
| Synthetic DEMO | Zero-return | 93.99 |
| Synthetic DEMO | Price-only XGBoost | 93.46 |
| Synthetic DEMO | Price + news XGBoost (selected) | 76.68 |

These metrics are separate from NLP F1. The synthetic news effect is by design and does not demonstrate live market outperformance. Historical AAPL has no time-matched news archive. Sentiment is deterministic heuristic unless separate supervised sentiment data is supplied.

## Chat architecture and verification
FastAPI serves a responsive chat page. Browser tab retains recent chat history (up to 8 messages), the user can switch between datasets, set an as-of cutoff, inspect cited documents, evaluate pasted headlines and cancel the browser stream. ChatOpenAI binds six LangChain read-only tools. The agent can use up to two bounded tool rounds followed by streamed synthesis. Final citation IDs are validated against current evidence; invalid response or model outage falls back to canonical facts. A streaming draft may be visible before final validation: verify content against the sources. The optional live LLM requires a new key in an ignored local .env file. No credential is bundled.

17 automated tests passed. Mocked model clients verify the actual LangChain tool execution and streaming event mechanics without incurring API charges or exposing credentials. Real classifier inference and market calculations were executed. The hosted OpenAI response was not verified; visual browser inspection could not be completed because Chromium executable was unavailable. Docker and real cloud deployment remain untested.

## CV language (if independently run and understood)
- Trained a 20-class financial-news classifier using TF-IDF and LinearSVC, achieving 83.53% held-out weighted F1.
- Integrated a contextual LangChain chatbot with forecast, risk, model-validation, financial NLP and point-in-time evidence tools.
- Delivered a FastAPI web workbench with streaming responses, Chroma retrieval, SQLite storage and automated integration tests.

Do not claim a sentiment F1 score, real-time trading data, live LLM test, or deployment that has not happened. Label post-internship extensions independently.
