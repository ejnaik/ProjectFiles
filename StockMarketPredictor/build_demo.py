"""Build two isolated datasets: sourced historical AAPL and explicitly simulated DEMO."""
import numpy as np,pandas as pd
from data_store import ROOT,put_bars,put_documents,symbols
def seed():
    a=pd.read_csv(ROOT/"data"/"finance-charts-apple.csv")
    rows=[]
    for _,r in a.iterrows():
        d=pd.Timestamp(r.Date); avail=(d+pd.Timedelta(days=1)).tz_localize("UTC").isoformat()
        rows.append(dict(ticker="AAPL",dataset="historical",date=str(d.date()),available_at=avail,open=r["AAPL.Open"],high=r["AAPL.High"],low=r["AAPL.Low"],close=r["AAPL.Close"],volume=r["AAPL.Volume"],source="Plotly public finance-charts-apple.csv (raw close)"))
    put_bars(rows)
    rng=np.random.default_rng(42); dates=pd.bdate_range("2021-01-04",periods=700,tz="UTC"); p=100.; state=0.; prior=0.; data=[]; docs=[]
    for i,d in enumerate(dates):
        ret=.0002+.007*prior+.010*rng.normal(); o=p; p=o*np.exp(ret); hi=max(p,o)*(1+rng.uniform(.001,.007)); lo=min(p,o)*(1-rng.uniform(.001,.007))
        ts=(d+pd.Timedelta(hours=21)).isoformat(); data.append(dict(ticker="DEMO",dataset="synthetic",date=str(d.date()),available_at=ts,open=o,high=hi,low=lo,close=p,volume=int(rng.lognormal(14.5,.25)),source="SIMULATED seed 42; not traded"))
        state=.5*state+rng.normal(); prior=np.sign(state) if abs(state)>.35 else 0
        title,text={1:("Simulated earnings improvement","Simulated earnings beat guidance; strong growth, improved revenue and positive margin."),-1:("Simulated earnings weakness","Simulated earnings miss guidance; weak revenue, losses and downside warning."),0:("Simulated regular update","Simulated quarterly earnings and revenue update; management reviews results.")}[prior]
        publ=(d+pd.Timedelta(hours=18)).isoformat()
        docs.append(dict(ticker="DEMO",dataset="synthetic",published_at=publ,available_at=publ,title=title,text=text,source="Synthetic experiment: sentiment intentionally influences next session",url=""))
    put_bars(data); put_documents(docs)
    print(symbols())
if __name__=="__main__": seed()
