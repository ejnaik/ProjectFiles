"""Predeclared fixed-hyperparameter, matched-cohort horizon sensitivity study.
Repeat is the rare positive outcome; inactivity is its complement. No tuning
on this test set and no claims about retention-treatment effects.
"""
import argparse, json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import average_precision_score, roc_auc_score
from xgboost import XGBClassifier
from lightgbm import LGBMClassifier
from .snapshots import build, load, BASE, OBS_END

SPLITS = {"train": ("2017-02-01", "2017-07-01"), "test": ("2018-01-01", "2018-03-01")}
HORIZONS = [60, 90, 180]

def targets(frame, raw):
    orders=load(raw,"orders",usecols=["customer_id","order_purchase_timestamp"])
    ids=load(raw,"customers",usecols=["customer_id","customer_unique_id"])
    orders=orders.merge(ids,on="customer_id",validate="many_to_one")
    orders["purchase"]=pd.to_datetime(orders.order_purchase_timestamp,errors="coerce")
    events=orders.merge(frame[["cutoff"]],left_on="customer_unique_id",right_index=True)
    events=events[events.purchase>events.cutoff]
    days=(events.purchase-events.cutoff).dt.total_seconds()/86400
    first=events.assign(days=days).groupby("customer_unique_id").days.min().reindex(frame.index)
    return {h:first.le(h).astype(int) for h in HORIZONS}

def evaluate(y, p, seed=42):
    # Stable pseudorandom tie-breaking prevents order-dependent top-k metrics.
    rng=np.random.default_rng(seed); tie=rng.random(len(y)); k=int(np.ceil(.2*len(y)))
    a=np.lexsort((tie,p))[:k]; b=np.lexsort((tie,-p))[:k]
    inactive=1-y
    auc=roc_auc_score(y,p); ap=average_precision_score(y,p)
    # Stratified bootstrap: uncertainty conditional on the observed class mix.
    pos=np.flatnonzero(y); neg=np.flatnonzero(1-y); draws=[]
    for _ in range(200):
        ix=np.r_[rng.choice(pos,len(pos),replace=True),rng.choice(neg,len(neg),replace=True)]
        draws.append(roc_auc_score(y[ix],p[ix]))
    return {"roc_auc":float(auc),"roc_auc_ci95":[float(x) for x in np.quantile(draws,[.025,.975])],
            "repeat_ap":float(ap),"repeat_lift_over_prevalence":float(ap/y.mean()),
            "inactivity_recall_top20":float(inactive[a].sum()/inactive.sum()),
            "repeat_recall_top20":float(y[b].sum()/y.sum())}

def run(raw, work, output):
    frame=build(raw,work,splits=SPLITS)
    assert frame.cutoff.max()+pd.Timedelta(days=180)<=OBS_END
    train=frame.split=="train"; test=frame.split=="test"
    assert frame.loc[train,"cutoff"].max()+pd.Timedelta(days=180)<frame.loc[test,"cutoff"].min()
    y_all=targets(frame,raw); X=frame[BASE].astype(float)
    out={"study":"Matched temporal cohorts, tabular only; fixed hyperparameters; independent sensitivity experiment.",
         "train_period":SPLITS["train"],"test_period":SPLITS["test"],"seed":42,
         "train_n":int(train.sum()),"test_n":int(test.sum()),
         "feature_cutoff_days":30,"horizons":{},"versions":{}}
    import sklearn, xgboost, lightgbm
    out["versions"]={"scikit-learn":sklearn.__version__,"xgboost":xgboost.__version__,"lightgbm":lightgbm.__version__}
    for h,y in y_all.items():
        yt=y[train].to_numpy(); yv=y[test].to_numpy()
        assert 0<yt.sum()<len(yt) and 0<yv.sum()<len(yv)
        models={
            "Logistic regression":make_pipeline(SimpleImputer(strategy="median",add_indicator=True),StandardScaler(),LogisticRegression(C=1,max_iter=1000,random_state=42)),
            "Random forest":make_pipeline(SimpleImputer(strategy="median",add_indicator=True),RandomForestClassifier(n_estimators=120,max_depth=6,min_samples_leaf=40,n_jobs=2,random_state=42)),
            "XGBoost":XGBClassifier(n_estimators=100,max_depth=3,learning_rate=.05,min_child_weight=10,subsample=.8,colsample_bytree=.8,n_jobs=2,random_state=42),
            "LightGBM":LGBMClassifier(n_estimators=100,num_leaves=12,max_depth=4,learning_rate=.05,min_child_samples=50,n_jobs=2,verbosity=-1,random_state=42),
        }
        r={"train_repeats":int(yt.sum()),"test_repeats":int(yv.sum()),"repeat_prevalence":float(yv.mean()),"models":{}}
        for name,model in models.items():
            model.fit(X[train],yt); p=model.predict_proba(X[test])[:,1]
            r["models"][name]=evaluate(yv,p)
            print(h,name,r["models"][name],flush=True)
        out["horizons"][str(h)]=r
    Path(output).write_text(json.dumps(out,indent=2)+"\n")
    return out

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--raw",required=True);p.add_argument("--work",required=True);p.add_argument("--output",required=True)
    a=p.parse_args();run(a.raw,a.work,a.output)
