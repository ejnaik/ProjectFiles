from functools import lru_cache
import pandas as pd
from data_store import bars,documents,symbols
from quant_baseline import feature_frame,backtest,forecast,risk_summary
from vector_store import retrieve
from financial_agent import brief
from chart_utils import chart
def resolve(ticker,dataset,as_of):
    candidates=[s for s in symbols() if s["ticker"]==ticker.upper() and (dataset is None or s["dataset"]==dataset)]
    if len(candidates)!=1: raise ValueError("Unknown or ambiguous ticker/dataset; choose from available symbols")
    s=candidates[0]; cutoff=pd.Timestamp(as_of or s["latest"])
    if cutoff.tzinfo is None: raise ValueError("as_of must include timezone")
    return s,cutoff.tz_convert("UTC").isoformat()
@lru_cache(maxsize=16)
def compute(ticker,dataset,cutoff):
    b=bars(ticker,dataset,cutoff); docs=documents(ticker,dataset,cutoff)
    frame=feature_frame(b,docs); bt=backtest(frame)
    # Model selection uses only *earlier* available labels in this research run.
    selected=bt["selected_model"]
    f=forecast(frame,selected); risks=risk_summary(b)
    return b,bt,f,risks,chart(b,f)
def analyze(ticker,dataset=None,as_of=None,query="earnings growth risk outlook"):
    s,cutoff=resolve(ticker,dataset,as_of); b,bt,f,risk,img=compute(s["ticker"],s["dataset"],cutoff)
    evidence,retrieval=retrieve(s["ticker"],s["dataset"],cutoff,query)
    summary,mode=brief(s["ticker"],s["dataset"],f,risk,evidence,bt["metrics"],query)
    return {"ticker":s["ticker"],"dataset":s["dataset"],"as_of":cutoff,"query":query,"forecast":f,"risk":risk,"backtest":{k:v for k,v in bt.items() if k!="predictions"},"evidence":evidence,"retrieval_method":retrieval,"brief_method":mode,"financial_brief":summary,"chart_image":img,"source":b.source.iloc[-1],"warning":"Synthetic experiment, not market observations." if s["dataset"]=="synthetic" else "Historical research dataset; not current market prices or investment advice."}
