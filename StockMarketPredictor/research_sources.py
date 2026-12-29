"""Bounded, read-only external financial data adapters; no secrets or private files sent to providers."""
from __future__ import annotations
import datetime as dt, math, os, re
from functools import lru_cache
import time
import numpy as np
import pandas as pd
import httpx
from scipy import stats

TICKER=re.compile(r"^[A-Z0-9][A-Z0-9.\-^=]{0,17}$")
SERIES={"FEDFUNDS":"Effective federal funds rate (%)","DFF":"Effective federal funds daily rate (%)","CPIAUCSL":"Consumer price index (index)","UNRATE":"Unemployment rate (%)","GDP":"Nominal GDP (billions USD)","GDPC1":"Real GDP (billions chained USD)","DGS10":"10-year Treasury yield (%)","DGS2":"2-year Treasury yield (%)","T10Y2Y":"10y–2y Treasury spread (percentage points)"}
def ticker_code(ticker):
    t=ticker.strip().upper()
    if not TICKER.fullmatch(t):raise ValueError("Supply a public ticker, e.g. AAPL or RELIANCE.NS.")
    return t
def date_cutoff(value=None):
    if value:
        t=pd.Timestamp(value)
        if t.tzinfo is None:raise ValueError("As-of timestamp requires timezone.")
        d=t.tz_convert("UTC").date()
    else:d=dt.datetime.now(dt.timezone.utc).date()
    if d>dt.datetime.now(dt.timezone.utc).date():raise ValueError("Future research cutoffs are not supported.")
    return d
def provider_status():
    return {"yahoo":{"available":True,"label":"Yahoo Finance (daily retrospective prices)"},
            "sec":{"available":bool(os.getenv("SEC_USER_AGENT","").strip()),"label":"SEC EDGAR (configure SEC_USER_AGENT)"},
            "fred":{"available":bool(os.getenv("FRED_API_KEY","").strip()),"label":"FRED / ALFRED (configure FRED_API_KEY)"},
            "news":{"available":bool(os.getenv("NEWSAPI_KEY","").strip()),"label":"NewsAPI headlines (configure NEWSAPI_KEY)"}}
def _json(url,params=None,headers=None):
    try:
        with httpx.Client(timeout=httpx.Timeout(14,connect=7),follow_redirects=False) as cli:
            r=cli.get(url,params=params,headers=headers)
            if r.status_code!=200:raise ValueError(f"Provider returned HTTP {r.status_code}; no usable result.")
            if len(r.content)>35*1024*1024:raise ValueError("Provider response exceeds size limit.")
            return r.json()
    except (httpx.HTTPError,ValueError) as e:
        # Never include URLs, params, credentials, or raw provider error bodies in the LLM payload.
        if isinstance(e,ValueError) and str(e).startswith("Provider "):raise
        raise ValueError("Provider unavailable or returned invalid data. No current data inferred.") from None
def _sec_headers():
    ua=os.getenv("SEC_USER_AGENT","").strip()
    if not ua or "@" not in ua: raise ValueError("Configure SEC_USER_AGENT with app name and contact email before using SEC EDGAR.")
    return {"User-Agent":ua,"Accept":"application/json","Accept-Encoding":"gzip, deflate"}
@lru_cache(maxsize=2)
def _sec_map(bucket):
    raw=_json("https://www.sec.gov/files/company_tickers.json",headers=_sec_headers())
    return {x["ticker"].upper():x for x in raw.values() if isinstance(x,dict) and "ticker" in x}
def sec_id(ticker):
    t=ticker_code(ticker)
    info=_sec_map(int(time.time()//3600)).get(t)
    if not info:raise ValueError("Ticker is not in the SEC company map. Use US SEC-reporting issuer tickers or upload statements.")
    return str(info["cik_str"]).zfill(10),str(info["title"])
@lru_cache(maxsize=24)
def _companyfacts(cik,bucket):
    return _json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json",headers=_sec_headers())
def _facts(xbrl,tags,cut,flow=False):
    # Select the latest filing available for each period, never summing overlapping durations.
    result={}
    for priority,tag in enumerate(tags):
        for x in xbrl.get(tag,{}).get("units",{}).get("USD",[]):
            end=x.get("end","");filed=x.get("filed","");form=x.get("form","")
            if not end or not filed or filed>cut or end>cut or form not in {"10-K","10-K/A","20-F","20-F/A","40-F","40-F/A"}:continue
            if flow:
                try:days=(dt.date.fromisoformat(end)-dt.date.fromisoformat(x.get("start",""))).days
                except ValueError:continue
                if not 330<=days<=400:continue
            elif "start" in x:continue
            val=x.get("val")
            if not isinstance(val,(int,float)) or not math.isfinite(val):continue
            row={"value":val,"tag":tag,"filed":filed,"start":x.get("start"),"accession":x.get("accn",""),"priority":priority}
            old=result.get(end)
            if old is None or (priority,-int(filed.replace("-",""))) < (old["priority"],-int(old["filed"].replace("-",""))):result[end]=row
    return result
TAGS={
    "revenue":(["RevenueFromContractWithCustomerExcludingAssessedTax","Revenues","SalesRevenueNet"],True),
    "net_income":(["NetIncomeLoss","ProfitLoss"],True),
    "assets":(["Assets"],False),"equity":(["StockholdersEquity"],False),"liabilities":(["Liabilities"],False),
    "debt_current":(["LongTermDebtAndFinanceLeaseObligationsCurrent","LongTermDebtCurrent"],False),
    "debt_noncurrent":(["LongTermDebtAndFinanceLeaseObligationsNoncurrent","LongTermDebtNoncurrent"],False),
    "total_debt":(["LongTermDebtAndFinanceLeaseObligations","LongTermDebt"],False),
    "operating_cash_flow":(["NetCashProvidedByUsedInOperatingActivities"],True)}
def _divide(a,b):return float(a/b) if a is not None and b is not None and b>0 else None
def fundamentals(ticker,cutoff,years=5):
    ticker=ticker_code(ticker);years=max(1,min(int(years),12));cik,name=sec_id(ticker)
    raw=_companyfacts(cik,int(time.time()//3600));x=raw.get("facts",{}).get("us-gaap",{})
    facts={k:_facts(x,tags,cutoff.isoformat(),flow) for k,(tags,flow) in TAGS.items()}
    ends=sorted(set(facts["net_income"])|set(facts["revenue"]),reverse=True)[:years]
    rows=[]
    for end in ends:
        used={k:v[end] for k,v in facts.items() if end in v}
        vals={k:used[k]["value"] if k in used else None for k in TAGS}
        # Debt definition is long-term borrowings incl current portion; don't add total to components.
        debt=vals["total_debt"]
        if debt is None and vals["debt_current"] is not None and vals["debt_noncurrent"] is not None:debt=vals["debt_current"]+vals["debt_noncurrent"]
        row={"ticker":ticker,"fiscal_end":end,"fiscal_start":used.get("net_income",used.get("revenue",{})).get("start"),
             **{k:vals[k] for k in ["revenue","net_income","assets","equity","liabilities","operating_cash_flow"]},
             "reported_long_term_debt":debt,"long_term_debt_basis":"reported total or current + noncurrent; excludes other short-term obligations",
             "net_margin":_divide(vals["net_income"],vals["revenue"]),
             "roa_ending_assets":_divide(vals["net_income"],vals["assets"]),"roe_ending_equity":_divide(vals["net_income"],vals["equity"]),
             "liabilities_to_assets":_divide(vals["liabilities"],vals["assets"]),"long_term_debt_to_equity":_divide(debt,vals["equity"]),
             "filed_latest":max([v["filed"] for v in used.values()],default=None),
             "reported_tags":{k:{"tag":v["tag"],"filed":v["filed"],"accession":v["accession"]} for k,v in used.items()}}
        rows.append(row)
    if not rows:raise ValueError("No comparable annual US-GAAP USD facts available before cutoff; upload appropriate statements.")
    return {"ticker":ticker,"company":name,"currency":"USD","as_of_date":str(cutoff),"records":rows,
            "source":"SEC EDGAR Company Facts","url":f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json",
            "limitation":"Annual USD US-GAAP facts available by filing date; ratios use ending assets/equity, not averages. Missing facts remain null. Latest eligible reported/restated values selected; not audited by FinIntel. Filing date has day precision."}
def filings(ticker,cutoff):
    cik,name=sec_id(ticker);data=_json(f"https://data.sec.gov/submissions/CIK{cik}.json",headers=_sec_headers());recent=data.get("filings",{}).get("recent",{})
    rows=[]
    for i,day in enumerate(recent.get("filingDate",[])):
        if day>str(cutoff):continue
        acc=recent["accessionNumber"][i];doc=recent["primaryDocument"][i]
        if not re.fullmatch(r"[A-Za-z0-9._-]+",doc):continue
        rows.append({"form":recent["form"][i],"filing_date":day,"report_date":recent["reportDate"][i],"accession":acc,
                     "url":f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-','')}/{doc}"})
        if len(rows)>=12:break
    return {"company":name,"as_of_date":str(cutoff),"records":rows,"source":"SEC EDGAR Submissions (filing metadata only)","url":f"https://data.sec.gov/submissions/CIK{cik}.json"}
def macro(series_id,cutoff,years=5):
    series_id=series_id.upper()
    if series_id not in SERIES:raise ValueError("Supported FRED series: "+", ".join(SERIES))
    key=os.getenv("FRED_API_KEY","").strip()
    if not key:raise ValueError("Configure FRED_API_KEY to query macroeconomic history.")
    years=max(1,min(int(years),15));start=cutoff-dt.timedelta(days=366*years)
    params={"series_id":series_id,"api_key":key,"file_type":"json","observation_start":str(start),"observation_end":str(cutoff),"realtime_start":str(cutoff),"realtime_end":str(cutoff),"limit":10000}
    raw=_json("https://api.stlouisfed.org/fred/series/observations",params=params)
    records=[]
    for row in raw.get("observations",[]):
        try: val=float(row["value"]);day=dt.date.fromisoformat(row["date"])
        except (ValueError,KeyError):continue
        if math.isfinite(val) and day<=cutoff:records.append({"date":str(day),"value":val})
    if not records:raise ValueError("FRED returned no observations for this vintage/window.")
    return {"series":series_id,"label":SERIES[series_id],"vintage":str(cutoff),"records":records,"source":"FRED / ALFRED observations as of requested vintage","url":f"https://fred.stlouisfed.org/series/{series_id}"}
def market(ticker,cutoff,years=1):
    ticker=ticker_code(ticker);years=max(1,min(int(years),10));start=cutoff-dt.timedelta(days=366*years)
    try:
        import yfinance as yf
        f=yf.Ticker(ticker).history(start=str(start),end=str(cutoff+dt.timedelta(days=1)),auto_adjust=True,actions=False,timeout=12,raise_errors=True)
    except Exception:raise ValueError("Yahoo daily data unavailable. Check ticker, network and provider permissions.") from None
    if f.empty or "Close" not in f:raise ValueError("Yahoo returned no daily observations.")
    s=f["Close"].dropna();today=dt.datetime.now(dt.timezone.utc).date()
    # Exclude current UTC date to avoid presenting an unfinished session as a closing value.
    s=s[[idx.date()<=cutoff and idx.date()<today for idx in s.index]]
    s=s[s>0]
    if len(s)<2:raise ValueError("Insufficient completed-session prices.")
    returns=s.pct_change().dropna();dd=s/s.cummax()-1
    return {"ticker":ticker,"as_of_date":str(cutoff),"first_date":str(s.index[0].date()),"last_date":str(s.index[-1].date()),"sessions":len(s),
            "first_adjusted_close":float(s.iloc[0]),"last_adjusted_close":float(s.iloc[-1]),"period_return_pct":float((s.iloc[-1]/s.iloc[0]-1)*100),
            "annualized_volatility_pct":float(returns.std()*np.sqrt(252)*100),"max_drawdown_pct":float(dd.min()*100),
            "recent_prices":[{"date":str(k.date()),"adjusted_close":float(v)} for k,v in s.tail(10).items()],
            "source":"Yahoo Finance via yfinance (adjusted daily prices)","url":f"https://finance.yahoo.com/quote/{ticker}/history/",
            "limitation":"Retrospective adjusted history; may contain subsequent corporate-action adjustments. Not point-in-time tick data or a live quote. Currency follows the listing."}
def news(ticker,cutoff):
    key=os.getenv("NEWSAPI_KEY","").strip()
    if not key:raise ValueError("Configure NEWSAPI_KEY for recent headline discovery (plan limits apply).")
    t=ticker_code(ticker);today=dt.datetime.now(dt.timezone.utc).date()
    if (today-cutoff).days>28:raise ValueError("Recent-headline adapter supports only the last 28 days; upload historical headlines for older periods.")
    query=t
    # Company name from public SEC map if configured, otherwise ticker.
    if os.getenv("SEC_USER_AGENT"):
        try:_,query=sec_id(t)
        except ValueError:pass
    r=_json("https://newsapi.org/v2/everything",params={"q":f'"{query}"',"language":"en","from":str(cutoff-dt.timedelta(days=7)),"to":str(cutoff),"pageSize":8,"sortBy":"publishedAt"},headers={"X-Api-Key":key})
    rows=[{"title":str(x.get("title") or "")[:500],"description":str(x.get("description") or "")[:400],"published_at":x.get("publishedAt"),"publisher":x.get("source",{}).get("name"),"url":x.get("url")} for x in r.get("articles",[]) if x.get("publishedAt") and x["publishedAt"][:10]<=str(cutoff)]
    return {"ticker":t,"as_of_date":str(cutoff),"records":rows,"source":"NewsAPI article metadata","url":"https://newsapi.org/","limitation":"Provider coverage and delay depend on plan. Snippet/headline, not full article or verified market-moving event."}

def regression(y,x,labels):
    y=np.asarray(y,float);x=np.asarray(x,float);n,p=x.shape
    if n<max(12,p+5) or np.linalg.matrix_rank(x)<p:raise ValueError("Insufficient complete observations or rank-deficient regressors.")
    inv=np.linalg.inv(x.T@x);coef=np.linalg.lstsq(x,y,rcond=None)[0];resid=y-x@coef
    h=np.sum((x@inv)*x,axis=1);adjusted=resid/np.clip(1-h,1e-8,None)
    cov=inv@((x.T*adjusted**2)@x)@inv;se=np.sqrt(np.maximum(np.diag(cov),0))
    t=np.divide(coef,se,out=np.full_like(coef,np.nan),where=se>0);pvals=2*stats.t.sf(abs(t),n-p)
    centered=np.sum((y-y.mean())**2);r2=1-float(resid@resid)/float(centered) if centered>0 else None
    return {"n":n,"r_squared":r2,"coefficients":[{"term":label,"coefficient":float(b),"hc3_se":float(s),"p_value":float(pv) if np.isfinite(pv) else None} for label,b,s,pv in zip(labels,coef,se,pvals)],"limitation":"Exploratory OLS with HC3 heteroskedasticity-robust errors; no firm-cluster correction, omitted-variable or endogeneity adjustment. Association, not causation."}

def leverage_study(tickers,cutoff,years=8,rate_threshold=3.0):
    tickers=list(dict.fromkeys(ticker_code(t) for t in tickers))
    if not 3<=len(tickers)<=6:raise ValueError("Select 3–6 SEC-reporting issuers for the illustrative panel.")
    years=max(4,min(int(years),10));series=macro("FEDFUNDS",cutoff,years+2)
    rates=pd.DataFrame(series["records"]);rates["date"]=pd.to_datetime(rates.date)
    rows=[];errors=[];sources=[]
    for ticker in tickers:
        try: data=fundamentals(ticker,cutoff,years);sources.append({"ticker":ticker,"url":data["url"]})
        except ValueError as e:errors.append({"ticker":ticker,"reason":str(e)});continue
        for row in data["records"]:
            if not row["fiscal_start"] or row["liabilities_to_assets"] is None or row["roa_ending_assets"] is None:continue
            start,end=pd.Timestamp(row["fiscal_start"]),pd.Timestamp(row["fiscal_end"])
            s=rates[(rates.date>=start.replace(day=1))&(rates.date<=end)]["value"]
            if len(s)<10:continue
            rows.append({"ticker":ticker,"fiscal_end":row["fiscal_end"],"leverage":row["liabilities_to_assets"],"roa":row["roa_ending_assets"],"rate":float(s.mean()),"filed_latest":row["filed_latest"]})
    if len({r["ticker"] for r in rows})<3:raise ValueError("Fewer than three issuers have compatible complete rows.")
    f=pd.DataFrame(rows);high=(f.rate>=rate_threshold).astype(float);l=f.leverage
    if high.nunique()!=2 or min(high.sum(),len(high)-high.sum())<4:raise ValueError("Both interest-rate regimes need at least four observations.")
    # Firm fixed effects absorb time-invariant heterogeneity; no time FE or causal identification.
    dummies=pd.get_dummies(f.ticker,drop_first=True,dtype=float)
    X=np.column_stack([np.ones(len(f)),l,high,l*high,dummies.to_numpy()])
    fit=regression(f.roa,X,["intercept","liabilities/assets","high-rate","leverage × high-rate"]+["issuer "+x for x in dummies.columns])
    fit.update({"cutoff":str(cutoff),"rate_threshold_pct":rate_threshold,"low_rate_leverage_slope":fit["coefficients"][1]["coefficient"],
                "high_rate_leverage_slope":fit["coefficients"][1]["coefficient"]+fit["coefficients"][3]["coefficient"],
                "panel":rows,"omitted_issuers":errors,"sources":sources+[{"ticker":"FEDFUNDS","url":series["url"]}],
                "method":"Annual issuer-year panel; liabilities/assets proxy for leverage, net income/ending assets for ROA, fiscal-period mean FEDFUNDS (cutoff vintage). Firm fixed effects and exploratory HC3 inference; explicitly not causal."})
    return fit
