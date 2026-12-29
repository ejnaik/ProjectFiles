"""Build a small, attribution-preserving inference bundle.
Never publish the raw review text, Olist customer IDs, or fitted text vocabulary.
The public demo uses anonymized historical examples and precomputed representations.
"""
import argparse, json, shutil
from pathlib import Path
import numpy as np
import pandas as pd
from .text_features import CODES

MODELS=["full_tabular","full_tfidf","full_bert","pilot_tabular","pilot_tfidf","pilot_bert","pilot_llm"]

def package(snapshots,cohort,trained,llm,out,embedding_seconds=None,llm_seconds=None):
    out=Path(out);out.mkdir(parents=True,exist_ok=True);trained=Path(trained)
    s=pd.read_parquet(snapshots)
    records={k:np.load(trained/f"{k}_pred.npz",allow_pickle=False) for k in MODELS}
    lookup={k:{int(i):j for j,i in enumerate(r["indices"])} for k,r in records.items()}
    codes={int(d["row"]):int(d["issue_code"]) for d in [json.loads(l) for l in Path(llm).read_text().splitlines()] if d["status"]=="ok"}
    pool=records["pilot_llm"]["indices"].tolist(); pool=sorted(pool)
    selected=[]
    # Select variety by actual issue code and observed outcome, not model correctness.
    for cat in range(8):
        subset=[i for i in pool if codes[i]==cat and i not in selected]
        if subset:selected.append(subset[0])
    for y in [1,0]:
        subset=[i for i in pool if s.iloc[i].repeat_order_90d==y and i not in selected]
        selected.extend(subset[:2])
    selected=selected[:10]
    no_text=[int(i) for i in records["full_tabular"]["indices"] if s.iloc[i].has_review_text==0]
    selected.extend(no_text[:2])
    cases=[]
    for n,i in enumerate(selected,1):
        row=s.iloc[i];model_features={}
        for k,r in records.items():
            j=lookup[k].get(i)
            if j is None:continue
            # Percentile relative to scores from the matching historical evaluation population.
            risk=1-r["pred"]; own=risk[j]; w=r["w"]
            pct=float(100*(w[risk<own].sum()+.5*w[risk==own].sum())/w.sum())
            model_features[k]={"vector":[float(v) if np.isfinite(v) else None for v in r["X"][j]],
              "expected_inactivity":float(own),"risk_percentile":pct}
        cases.append({"id":f"OL-{n:03d}","cutoff":str(row.cutoff.date()),"orders":int(row.orders_30d),
            "total_payment":round(float(row.total_payment),2),"review_score":float(row.mean_review_score) if pd.notna(row.mean_review_score) else None,
            "has_text":bool(row.has_review_text),"review_issue":CODES[codes[i]] if i in codes else None,
            "late_delivered":int(row.late_delivered_orders),"overdue_open":int(row.overdue_open_orders),
            "mean_delivery_days":float(row.mean_delivery_days) if pd.notna(row.mean_delivery_days) else None,
            "observed_repeat":bool(row.repeat_order_90d),"contact_consent":"unknown","models":model_features})
    for k in MODELS:shutil.copyfile(trained/f"{k}.json.gz",out/f"{k}.json.gz")
    payload={"source":"Olist Brazilian E-Commerce (Kaggle v2; CC BY-NC-SA 4.0)","cohort":json.loads(Path(cohort).read_text()),
            "full":json.loads((trained/"full_metrics.json").read_text()),
            "pilot":json.loads((trained/"pilot_metrics.json").read_text()),
            "note":"Historical non-purchase proxy, not permanent churn. Public cases anonymized, no original IDs or review text.",
            "case_count":len(cases)}
    from .audit import run as audit_run
    audit_run(snapshots,llm,out/"llm_audit.json")
    payload["llm_audit"]=json.loads((out/"llm_audit.json").read_text())
    payload["reproducibility"]={"dataset_zip_sha256":"967e41e04fc306fe604e2a693f488995a8b41e5047418f8a5c8e4abd6deca784",
         "e5_onnx_sha256":"f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193",
         "qwen_gguf_sha256":"74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db",
         "embedding_seconds":embedding_seconds,"llm_inference_seconds":llm_seconds,
         "runtime_description":"Local CPU wall time; not analyst time savings. 13,273 review embeddings, 685 classified reviews."}
    (out/"metrics.json").write_text(json.dumps(payload,indent=2))
    (out/"cases.json").write_text(json.dumps(cases,separators=(",",":"),allow_nan=False))
    print("Packaged",len(cases),"cases;",sum(f.stat().st_size for f in out.glob("*")),"bytes")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ["snapshots","cohort","trained","llm","out"]:p.add_argument("--"+name,required=True)
    p.add_argument("--embedding-seconds",type=float);p.add_argument("--llm-seconds",type=float)
    a=p.parse_args();package(a.snapshots,a.cohort,a.trained,a.llm,a.out,a.embedding_seconds,a.llm_seconds)
