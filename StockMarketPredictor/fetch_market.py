"""Optional yfinance connector for retrospective user-mode price research.
Requires network and separate yfinance installation; never reports a failed fetch as fresh data.
"""
import argparse
import pandas as pd
from data_store import put_bars
def fetch(ticker,start,end):
    import yfinance as yf
    ticker=ticker.upper()
    data=yf.Ticker(ticker).history(start=start,end=end,auto_adjust=False,actions=False,raise_errors=True)
    if data.empty: raise RuntimeError("Provider returned no price observations")
    rows=[]
    for idx,r in data.iterrows():
        # Conservative assumed availability, not a recorded point-in-time ingestion timestamp.
        day=pd.Timestamp(idx.date()); available=(day+pd.Timedelta(days=2)).tz_localize("UTC").isoformat()
        rows.append(dict(ticker=ticker,dataset="user",date=str(day.date()),available_at=available,open=r.Open,high=r.High,low=r.Low,close=r.Close,volume=r.Volume,source="Yahoo Finance via yfinance; retrospective raw OHLCV; assumed two-day lag"))
    put_bars(rows); return len(rows)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("ticker");p.add_argument("--start",required=True);p.add_argument("--end",required=True);a=p.parse_args();print(f"Processed {fetch(a.ticker,a.start,a.end)} market sessions. Restart API to refresh cache.")
