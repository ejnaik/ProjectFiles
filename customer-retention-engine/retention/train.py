"""Chronological XGBoost benchmarks. Predict the rare repeat event internally,
then invert probability to rank inactivity. Identical cohort and fixed model
settings per comparison. All text transforms fit ONLY on training rows.
"""
from pathlib import Path
import argparse, gzip, json, math, time
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.decomposition import TruncatedSVD, PCA
from sklearn.metrics import roc_auc_score, average_precision_score, brier_score_loss
from xgboost import XGBClassifier
import joblib
from .snapshots import BASE
from .text_features import CODES, pilot_indices

def ranking(y,risk,w=None,budget=.2):
    y=np.asarray(y,dtype=int); p=np.asarray(risk); w=np.ones(len(y)) if w is None else np.asarray(w,float)
    # Exact weighted budget. Stable ties by row position; fractional last row only in weighted pilot.
    order=np.argsort(-p,kind="stable"); cap=math.ceil(budget*len(y)) if np.all(w==1) else budget*w.sum()
    total=0.; hits=0.
    for i in order:
        take=min(w[i],max(0.,cap-total));total+=take;hits+=take*y[i]
        if total>=cap-1e-10:break
    prev=np.average(y,weights=w)
    prec=hits/total
    return {"recall_top20":float(hits/np.dot(w,y)),"precision_top20":float(prec),
        "lift_top20":float(prec/prev),"captured":float(hits),"selected":float(total),
        "n":len(y),"inactive_weighted":float(np.dot(w,y)),"prevalence":float(prev)}

def measure(y_repeat,p_repeat,w=None):
    yi=1-y_repeat; risk=1-p_repeat
    return {"roc_auc":float(roc_auc_score(yi,risk,sample_weight=w)),
      "pr_auc_repeat":float(average_precision_score(y_repeat,p_repeat,sample_weight=w)),
      "pr_auc_inactive":float(average_precision_score(yi,risk,sample_weight=w)),
      "brier":float(brier_score_loss(yi,risk,sample_weight=w)),**ranking(yi,risk,w),
      "repeat_top20":ranking(y_repeat,p_repeat,w)}

def matrices(s,bert,train_idx,all_idx,method,llm=None):
    base=s.loc[all_idx,BASE].astype("float32").to_numpy()
    if method=="tabular": return base,BASE,None
    if method=="tfidf":
        v=TfidfVectorizer(analyzer="char_wb",ngram_range=(3,5),min_df=3,max_features=12000,sublinear_tf=True)
        train_text=v.fit_transform(s.loc[train_idx,"review_text"])
        rank=min(32,train_text.shape[1]-1,train_text.shape[0]-1)
        svd=TruncatedSVD(n_components=rank,random_state=42).fit(train_text)
        z=svd.transform(v.transform(s.loc[all_idx,"review_text"])).astype("float32")
        return np.column_stack([base,z]),BASE+[f"tfidf_svd_{i+1:02d}" for i in range(rank)],(v,svd)
    if method=="bert":
        ti=np.asarray(train_idx); tr=ti[s.loc[ti,"has_review_text"].to_numpy()==1]
        pca=PCA(n_components=min(32,len(tr)-1),random_state=42).fit(bert[tr])
        z=pca.transform(bert[all_idx]).astype("float32")
        z[s.loc[all_idx,"has_review_text"].to_numpy()==0]=0
        return np.column_stack([base,z]),BASE+[f"e5_pca_{i+1:02d}" for i in range(z.shape[1])],pca
    if method=="llm":
        code=np.array([llm[int(i)] for i in all_idx])
        z=np.eye(len(CODES),dtype="float32")[code]
        return np.column_stack([base,z]),BASE+["llm_"+c for c in CODES],None
    raise ValueError(method)

def fit_variant(s,bert,indices,weights,variant,scope,out,llm=None):
    out=Path(out)
    idx=np.asarray(indices,dtype=int); weights=np.asarray(weights,dtype=float)
    split=s.loc[idx,"split"].to_numpy();y=s.loc[idx,"repeat_order_90d"].to_numpy()
    tr,va,te=[np.where(split==k)[0] for k in ("train","validation","test")]
    X,names,transformer=matrices(s,bert,idx[tr],idx,variant,llm)
    kwargs=dict(n_estimators=250,max_depth=3,learning_rate=.045,min_child_weight=2,
      subsample=.85,colsample_bytree=.85,reg_lambda=4,random_state=42,n_jobs=3,
      tree_method="hist",eval_metric="aucpr",early_stopping_rounds=30,objective="binary:logistic",
      base_score=float(np.average(y[tr],weights=weights[tr])))
    model=XGBClassifier(**kwargs)
    model.fit(X[tr],y[tr],sample_weight=weights[tr],eval_set=[(X[va],y[va])],
      sample_weight_eval_set=[weights[va]],verbose=False)
    pred=model.predict_proba(X[te])[:,1]
    info=measure(y[te],pred,weights[te]);info["best_iteration"]=int(model.best_iteration)
    info["feature_count"]=len(names);info["variant"]=variant;info["scope"]=scope
    info["constant_train_prior_brier"]=float(brier_score_loss(y[te],np.full(len(te),np.average(y[tr],weights=weights[tr])),sample_weight=weights[te]))
    # Slice to early-stopped trees before serializing, keeping runtime scoring and SHAP consistent.
    booster=model.get_booster()[:model.best_iteration+1];booster.feature_names=names
    dest=out/f"{scope}_{variant}.json.gz"
    with gzip.open(dest,"wb",compresslevel=7) as f:f.write(booster.save_raw(raw_format="json"))
    if transformer is not None: joblib.dump(transformer,out/f"{scope}_{variant}_transform.joblib",compress=3)
    print(scope,variant,"AUC",round(info["roc_auc"],5),"repeat AP",round(info["pr_auc_repeat"],5),
          "Recall@20",round(info["recall_top20"],5),"trees",info["best_iteration"]+1,flush=True)
    return info,{"indices":idx[te],"X":X[te],"y":y[te],"w":weights[te],"pred":pred,"names":names}

def paired_bootstrap(a,b,rep=300):
    # One row per person; paired stratified bootstrap preserves the pilot sampling strata and weights.
    rng=np.random.default_rng(77);y=a["y"];n=len(y);vals=[]
    for _ in range(rep):
        i=np.concatenate([rng.choice(np.flatnonzero(y==k),size=int((y==k).sum()),replace=True) for k in (0,1)])
        vals.append(average_precision_score(y[i],b["pred"][i],sample_weight=a["w"][i])-
                    average_precision_score(y[i],a["pred"][i],sample_weight=a["w"][i]))
    if not vals:return None
    return {"metric":"repeat_average_precision","n_bootstrap":len(vals),
        "difference":float(average_precision_score(y,b["pred"],sample_weight=a["w"])-average_precision_score(y,a["pred"],sample_weight=a["w"])),
        "ci95":[float(x) for x in np.quantile(vals,[.025,.975])]}

def run(snapshots,cohort,bert_path,llm_path,out,scope):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    s=pd.read_parquet(snapshots);bert=np.load(bert_path) if bert_path and Path(bert_path).exists() else None
    if scope=="full": variants=["tabular","tfidf"]+(["bert"] if bert is not None else [])
    else: variants=["tabular","tfidf","bert","llm"]; assert bert is not None
    if scope=="full":
        idx=np.arange(len(s));w=np.ones(len(s));llm=None
    else:
        pilot=pilot_indices(s)
        rows={int(q["row"]):q for q in [json.loads(x) for x in Path(llm_path).read_text().splitlines() if x]}
        # Never substitute rule-based features for failed LLMs. Restrict matched pilot to successful outputs.
        pilot["status"]=pilot.row.map(lambda x:rows.get(x,{}).get("status","missing"))
        if (pilot.status!="ok").any(): raise RuntimeError(f"Pilot needs all valid outputs: {pilot.status.value_counts().to_dict()}")
        idx=pilot.row.to_numpy();w=pilot.weight.to_numpy()
        llm={int(i):int(rows[int(i)]["issue_code"]) for i in idx}
    start=time.monotonic();metrics={};records={}
    for v in variants:metrics[v],records[v]=fit_variant(s,bert,idx,w,v,scope,out,llm)
    counts={k:{"n":int((s.loc[idx,"split"]==k).sum()),"repeat":int(s.loc[idx].query("split==@k").repeat_order_90d.sum())} for k in ("train","validation","test")}
    summary={"scope":scope,"counts":counts,"metrics":metrics,"comparison":{k:paired_bootstrap(records["tabular"],v) for k,v in records.items() if k!="tabular"},
      "runtime_seconds":round(time.monotonic()-start,2)}
    if scope=="pilot":
        ratings=s.loc[idx,"mean_review_score"].to_numpy(); code_array=np.array([llm[int(i)] for i in idx]);
        summary["llm"]={"rating_agreement":{"high_rating_n":int((ratings>=4).sum()),"high_rating_positive":int(((ratings>=4)&(code_array==0)).sum()),"low_rating_n":int((ratings<=2).sum()),"low_rating_positive":int(((ratings<=2)&(code_array==0)).sum()),"note":"Star rating is a weak proxy; no human-annotated complaint ground truth."},"model":"Qwen2.5-0.5B-Instruct Q4_K_M via llama.cpp","codes":CODES,
          "inferred_rows":len(idx),"successful_outputs":len(idx),"counts_by_issue":{CODES[i]:int(sum(v==i for v in llm.values())) for i in range(len(CODES))},
          "sampling":"All repeaters with pre-cutoff written review; simple random sample of inactive reviewers per split; inverse-probability fitting and evaluation weights."}
    (out/f"{scope}_metrics.json").write_text(json.dumps(summary,indent=2))
    # Safe local prediction artifacts contain only features, scores, indices (never raw reviews).
    for k,v in records.items():
        np.savez_compressed(out/f"{scope}_{k}_pred.npz",indices=v["indices"],X=v["X"],y=v["y"],w=v["w"],pred=v["pred"],names=np.array(v["names"]))
    return summary

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--snapshots",required=True);p.add_argument("--cohort",required=True)
    p.add_argument("--bert");p.add_argument("--llm");p.add_argument("--scope",choices=["full","pilot"],required=True);p.add_argument("--out",default="artifacts/local")
    a=p.parse_args();run(a.snapshots,a.cohort,a.bert,a.llm,a.out,a.scope)
