"""Retrospective public-market forecasting, isolated from the original SQLite datasets."""
from __future__ import annotations

import datetime as dt
import re
import time
from functools import lru_cache
from threading import Lock
from urllib.parse import quote

import numpy as np
import pandas as pd

from chart_utils import chart
from quant_baseline import backtest, feature_frame, forecast, risk_summary
from research_sources import date_cutoff, ticker_code

DATASET = "yahoo"
SOURCE = "Yahoo Finance via yfinance · adjusted daily OHLCV"
LIMITATION = (
    "Retrospective adjusted daily history, not a live quote. Prices may reflect later "
    "corporate-action adjustments; backtests are not point-in-time vendor reconstructions. "
    "Only sessions before the UTC cutoff date are used; no time-matched news is included. "
    "Forecast intervals are empirical, not guaranteed."
)
YEARS = (1, 3, 5)
CACHE_SECONDS = 900
_LOCK = Lock()


def _download(ticker: str, cutoff: dt.date, years: int):
    """Pull a bounded window; no implicit substitution of data if Yahoo fails."""
    try:
        import yfinance as yf

        obj = yf.Ticker(ticker)
        frame = obj.history(
            start=str(cutoff - dt.timedelta(days=366 * years)),
            end=str(cutoff),
            interval="1d",
            auto_adjust=True,
            actions=False,
            timeout=15,
            raise_errors=True,
        )
    except Exception:
        raise ValueError(
            "Yahoo Finance daily data unavailable. Check the ticker or try again later; "
            "no historical demo was substituted."
        ) from None
    if frame.empty:
        raise ValueError("Yahoo Finance returned no daily observations for this ticker and window.")

    # yfinance normally populates currency in history metadata from the same response.
    try:
        meta = obj.history_metadata
    except Exception:
        meta = {}
    raw_currency = str((meta or {}).get("currency", ""))
    currency = raw_currency if re.fullmatch(r"[A-Za-z]{3,4}", raw_currency) else None
    return frame, currency


def normalize_daily(frame: pd.DataFrame, ticker: str, cutoff: dt.date) -> pd.DataFrame:
    """Clean finite daily bars, enforce cutoff and reject insufficient usable history."""
    columns = ["Open", "High", "Low", "Close", "Volume"]
    if frame.empty or not set(columns).issubset(frame.columns):
        raise ValueError("Provider did not return complete daily OHLCV fields.")
    d = frame[columns].copy()
    d.columns = [x.lower() for x in columns]
    try:
        d["date"] = [pd.Timestamp(x).date().isoformat() for x in d.index]
    except (TypeError, ValueError):
        raise ValueError("Provider returned invalid session dates.") from None
    d = d.reset_index(drop=True)
    d = d[d["date"] < cutoff.isoformat()].sort_values("date")
    d = d.drop_duplicates(subset="date", keep="last")
    for col in ["open", "high", "low", "close", "volume"]:
        d[col] = pd.to_numeric(d[col], errors="coerce")
    values = d[["open", "high", "low", "close", "volume"]]
    valid = np.isfinite(values).all(axis=1)
    valid &= (
        (d.low > 0)
        & (d.low <= d[["open", "close"]].min(axis=1))
        & (d.high >= d[["open", "close"]].max(axis=1))
        & (d.volume >= 0)
    )
    d = d.loc[valid].copy().reset_index(drop=True)
    if len(d) < 171:
        raise ValueError("Insufficient completed, valid sessions; choose a longer lookback or another ticker.")
    # Conservative assumed availability based on date, never a recorded release timestamp.
    d["available_at"] = (pd.to_datetime(d.date, utc=True) + pd.Timedelta(days=1)).map(
        lambda v: v.isoformat()
    )
    d["ticker"], d["dataset"], d["source"] = ticker, DATASET, SOURCE
    return d


@lru_cache(maxsize=8)
def _snapshot(ticker: str, cutoff: dt.date, years: int, bucket: int):
    raw, currency = _download(ticker, cutoff, years)
    bars = normalize_daily(raw, ticker, cutoff)
    frame = feature_frame(bars, [])
    bt = backtest(frame)
    fc = forecast(frame, bt["selected_model"])
    risk = risk_summary(bars)
    now = dt.datetime.now(dt.timezone.utc)
    age = (cutoff - dt.date.fromisoformat(fc["date"])).days
    warning = LIMITATION
    if age > 7:
        warning += f" Latest returned session is {age} calendar days before the cutoff; data may be stale."
    unit = currency or "listing currency not supplied"
    summary = (
        f"{ticker}: latest eligible adjusted close {fc['close']:.2f} ({unit}) on {fc['date']}. "
        f"Model selected using folds 1–2: {fc['model']}. Next-session return estimate "
        f"{fc['return_pct']:+.2f}%; nominal 90% adjusted-price interval "
        f"{fc['lower_close']:.2f}–{fc['upper_close']:.2f}. "
        f"20-session annualized volatility {risk['annualized_volatility_pct']:.1f}%; "
        f"current drawdown {risk['current_drawdown_pct']:.1f}%. "
        "Price-only modelling; no timestamp-matched news was used. " + warning
    )
    return {
        "ticker": ticker, "dataset": DATASET, "as_of": cutoff.isoformat() + "T00:00:00+00:00",
        "currency": currency, "price_type": "Adjusted daily close",
        "years": years, "first_date": str(bars.date.iloc[0]), "last_date": fc["date"],
        "sessions": len(bars), "fetched_at": now.isoformat(),
        "source": SOURCE, "source_url": f"https://finance.yahoo.com/quote/{quote(ticker, safe='')}/history/",
        "warning": warning, "forecast": fc, "risk": risk,
        "backtest": {k: v for k, v in bt.items() if k != "predictions"},
        "predictions": bt["predictions"], "chart_image": chart(bars, fc),
        "evidence": [], "retrieval_method": "No timestamp-matched financial news",
        "brief_method": "Deterministic market forecast / validation",
        "financial_brief": summary,
    }


def market_analysis(ticker: str, years: int = 3, as_of: str | None = None, *, compact=False):
    ticker = ticker_code(ticker)
    if type(years) is not int or years not in YEARS:
        raise ValueError("Lookback must be 1, 3 or 5 years.")
    cutoff = date_cutoff(as_of)
    if not _LOCK.acquire(blocking=False):
        raise ValueError("A market forecast is already running. Please try again shortly.")
    try:
        result = _snapshot(ticker, cutoff, years, int(time.time() // CACHE_SECONDS))
        if compact:
            return {k: v for k, v in result.items() if k not in {"chart_image", "predictions"}}
        return result
    finally:
        _LOCK.release()
