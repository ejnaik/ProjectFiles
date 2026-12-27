"""Point-in-time features, chronological evaluation and a calibrated return forecast."""
import numpy as np,pandas as pd
from xgboost import XGBRegressor
from nlp_router import classify_sentiment
BASE=["r1","r2","momentum5","momentum10","momentum20","vol5","vol20","range","gap","vol_z"]
NEWS=["news_score","news_count","news_missing"]
def feature_frame(bars,docs):
    d=bars.copy(); d["date"]=pd.to_datetime(d.date); d=d.sort_values("date").reset_index(drop=True)
    r=np.log(d.close).diff(); d["r1"]=r; d["r2"]=r.shift(1)
    for w in (5,10,20): d[f"momentum{w}"]=np.log(d.close/d.close.shift(w))
    for w in (5,20): d[f"vol{w}"]=r.rolling(w).std()
    d["range"]=np.log(d.high/d.low); d["gap"]=np.log(d.open/d.close.shift(1))
    v=np.log1p(d.volume); d["vol_z"]=((v-v.rolling(20).mean())/v.rolling(20).std().replace(0,np.nan)).fillna(0)
    dates=pd.to_datetime(d.available_at,utc=True); indexed=sorted([(pd.Timestamp(x["available_at"]),classify_sentiment(x["title"]+" "+x["text"])["sentiment_score"]) for x in docs],key=lambda x:x[0])
    score=[]; count=[]; left=right=0
    for date in dates:
        while right<len(indexed) and indexed[right][0]<=date: right+=1
        while left<right and indexed[left][0]<date-pd.Timedelta(days=4): left+=1
        items=[s for _,s in indexed[left:right]]
        # Recency-weighted evidence; no documents explicitly distinguished from neutral.
        score.append(float(np.dot(items,np.exp(np.arange(len(items))-len(items)+1))/np.exp(np.arange(len(items))-len(items)+1).sum()) if items else 0.)
        count.append(len(items))
    d["news_score"]=score; d["news_count"]=count; d["news_missing"]=(d.news_count==0).astype(int)
    d["target"]=r.shift(-1); d["target_available"]=d.available_at.shift(-1)
    return d.dropna(subset=BASE).reset_index(drop=True)
def _model():
    return XGBRegressor(n_estimators=75,max_depth=3,learning_rate=.035,subsample=.85,colsample_bytree=.9,reg_lambda=6,min_child_weight=5,n_jobs=1,random_state=42,objective="reg:squarederror")
def _fit(train,features):
    return _model().fit(train[features],train.target)
def _q(residuals):
    a=np.sort(np.abs(residuals)); i=min(len(a)-1,int(np.ceil((len(a)+1)*.90))-1); return float(a[i])
def _metrics(y,p,lo,hi):
    y,p=np.array(y),np.array(p); nonzero=p!=0
    return {"mae_bps":float(10000*np.mean(np.abs(y-p))),"rmse_bps":float(10000*np.sqrt(np.mean((y-p)**2))),"direction_accuracy":float(np.mean(np.sign(y[nonzero])==np.sign(p[nonzero]))) if nonzero.any() else None,"interval_coverage":float(np.mean((y>=lo)&(y<=hi))) if len(lo) else None,"mean_interval_width_bps":float(np.mean(np.asarray(hi)-np.asarray(lo))*1e4) if len(lo) else None,"n":len(y)}
def backtest(frame):
    d=frame.dropna(subset=["target"]).reset_index(drop=True); n=len(d)
    if n<150: raise ValueError("At least 150 usable labelled sessions required after feature warmup")
    start=max(100,n//2); edges=np.linspace(start,n,4,dtype=int)
    news_enabled=bool((d.iloc[:start].news_count>0).mean()>=.2)
    variants={"zero_return":None,"price_only":BASE}
    if news_enabled: variants["price_news"]=BASE+NEWS
    all_rows=[]; folds=[]
    for f,(a,b) in enumerate(zip(edges[:-1],edges[1:]),1):
        cal_start=a-35
        train=d.iloc[:cal_start-1]; cal=d.iloc[cal_start:a-1]; test=d.iloc[a:b]
        assert train.target_available.max()<=cal.available_at.min() and cal.target_available.max()<=test.available_at.min()
        folds.append({"fold":f,"train_end":str(train.date.iloc[-1].date()),"calibration_end":str(cal.date.iloc[-1].date()),"test_start":str(test.date.iloc[0].date()),"test_end":str(test.date.iloc[-1].date()),"train_n":len(train),"calibration_n":len(cal),"test_n":len(test)})
        for name,cols in variants.items():
            if cols is None: cp=np.zeros(len(cal)); p=np.zeros(len(test))
            else:
                m=_fit(train,cols); cp=m.predict(cal[cols]); p=m.predict(test[cols])
            q=_q(cal.target.to_numpy()-cp)
            for j,(_,row) in enumerate(test.iterrows()): all_rows.append({"fold":f,"date":str(row.date.date()),"model":name,"actual":float(row.target),"prediction":float(p[j]),"lower":float(p[j]-q),"upper":float(p[j]+q)})
    o=pd.DataFrame(all_rows); metrics={name:_metrics(g.actual,g.prediction,g.lower,g.upper) for name,g in o.groupby("model")}
    selection_metrics={name:_metrics(g.actual,g.prediction,g.lower,g.upper) for name,g in o[o.fold<3].groupby("model")}
    selected=min(selection_metrics,key=lambda name:selection_metrics[name]["mae_bps"])
    holdout_metrics={name:_metrics(g.actual,g.prediction,g.lower,g.upper) for name,g in o[o.fold==3].groupby("model")}
    return {"metrics":metrics,"selection_metrics":selection_metrics,"selected_model":selected,"final_fold_metrics":holdout_metrics,"folds":folds,"news_ablation_available":news_enabled,"news_coverage":float((d.news_count>0).mean()),"predictions":all_rows,"method":"3 expanding chronological folds; 34-session prior calibration; finite-sample 90% absolute-residual interval, empirical not guaranteed"}
def forecast(frame,variant):
    d=frame.dropna(subset=["target"]).reset_index(drop=True); latest=frame.iloc[-1]
    if len(d)<150: raise ValueError("Insufficient history")
    cols=BASE+NEWS if variant=="price_news" else BASE
    # Train on earlier labels, reserve most recent labelled sessions to calibrate.
    tr=d.iloc[:-35]; cal=d.iloc[-34:]
    assert tr.target_available.max()<=cal.available_at.min() and cal.target_available.max()<=latest.available_at
    if variant=="zero_return": p=0.; cp=np.zeros(len(cal))
    else:
        m=_fit(tr,cols); cp=m.predict(cal[cols]); p=float(m.predict(frame.iloc[[-1]][cols])[0])
    q=_q(cal.target.to_numpy()-cp); price=float(latest.close)
    return {"model":variant,"return_pct":float(np.expm1(p)*100),"close":price,"projected_close":float(price*np.exp(p)),"lower_close":float(price*np.exp(p-q)),"upper_close":float(price*np.exp(p+q)),"date":str(latest.date.date()),"interval_nominal":.90,"calibration_n":len(cal),"news_count":int(latest.news_count),"news_score":float(latest.news_score)}
def risk_summary(bars):
    p=bars.close; r=np.log(p).diff().dropna(); draw=p/p.cummax()-1
    vol=float(r.tail(20).std()*np.sqrt(252)*100); hist=float(np.expm1(r.tail(252).quantile(.05))*100)
    recent=float(draw.iloc[-1]*100); maxdd=float(draw.min()*100); z=float((bars.volume.iloc[-1]-bars.volume.tail(20).mean())/max(1,bars.volume.tail(20).std()))
    alerts=[]
    if vol>=35: alerts.append("20-session annualized volatility exceeds illustrative 35% threshold.")
    if recent<=-10: alerts.append("Current drawdown exceeds illustrative 10% threshold.")
    if z>=2: alerts.append("Volume exceeds recent mean by at least two standard deviations.")
    return {"annualized_volatility_pct":vol,"current_drawdown_pct":recent,"max_drawdown_pct":maxdd,"historical_5pct_return":hist,"volume_z":z,"alerts":alerts,"threshold_note":"Illustrative alert thresholds, not trading or regulatory limits."}
