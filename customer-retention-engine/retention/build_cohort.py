"""Package the full historical test set, excluding customer hashes and review text.
The 12 existing showcases retain their model representations and IDs; all other
customers receive tabular scoring only. No additional text vectors are published.
"""
import argparse, gzip, json, sqlite3, tempfile
from pathlib import Path
import numpy as np
import pandas as pd

def build(snapshots, trained, llm, out):
    from .text_features import CODES
    out=Path(out); frame=pd.read_parquet(snapshots)
    pred=np.load(Path(trained)/"full_tabular_pred.npz",allow_pickle=False)
    pilot=np.load(Path(trained)/"pilot_llm_pred.npz",allow_pickle=False)
    codes={int(d["row"]):int(d["issue_code"]) for d in map(json.loads,Path(llm).read_text().splitlines()) if d["status"]=="ok"}
    pool=sorted(pilot["indices"].tolist()); selected=[]
    for cat in range(8):
        subset=[i for i in pool if codes[i]==cat and i not in selected]
        if subset:selected.append(subset[0])
    for y in [1,0]:
        selected.extend([i for i in pool if frame.iloc[i].repeat_order_90d==y and i not in selected][:2])
    selected=selected[:10]
    selected.extend([int(i) for i in pred["indices"] if frame.iloc[i].has_review_text==0][:2])
    featured=json.loads((out/"cases.json").read_text()); assert len(selected)==len(featured)==12
    lookup={int(i):j for j,i in enumerate(pred["indices"])}
    ordered=selected+[int(i) for i in pred["indices"] if i not in selected]
    for old,i in zip(featured,selected):
        a=np.array(old["models"]["full_tabular"]["vector"],dtype=float)
        assert np.allclose(a,pred["X"][lookup[i]],equal_nan=True)
    risk=1-pred["pred"]; weights=pred["w"]
    def finite(v):return float(v) if pd.notna(v) and np.isfinite(v) else None
    with tempfile.TemporaryDirectory() as td:
        db=Path(td)/"cohort.sqlite"; conn=sqlite3.connect(db)
        conn.execute("CREATE TABLE cases (id TEXT PRIMARY KEY, risk REAL NOT NULL, issue TEXT, evidence INTEGER NOT NULL, summary TEXT NOT NULL, vector BLOB NOT NULL)")
        for n,i in enumerate(ordered,1):
            j=lookup[i]; row=frame.iloc[i]; own=risk[j]
            case={"id":f"OL-{n:03d}","cutoff":str(row.cutoff.date()),"orders":int(row.orders_30d),
                  "total_payment":finite(row.total_payment),"review_score":finite(row.mean_review_score),
                  "has_text":bool(row.has_review_text),"review_issue":CODES[codes[i]] if i in codes else None,
                  "late_delivered":int(row.late_delivered_orders),"overdue_open":int(row.overdue_open_orders),
                  "mean_delivery_days":finite(row.mean_delivery_days),"observed_repeat":bool(row.repeat_order_90d),
                  "contact_consent":"unknown","risk_percentile":float(100*(weights[risk<own].sum()+.5*weights[risk==own].sum())/weights.sum())}
            case["available_models"]=list(featured[n-1]["models"]) if n<=12 else ["full_tabular"]
            evidence=bool(case["late_delivered"] or case["overdue_open"] or (case["review_score"] is not None and case["review_score"]<=2) or case["review_issue"] in ("delivery","quality","wrong_or_missing_item","service_or_refund","other_negative"))
            conn.execute("INSERT INTO cases VALUES(?,?,?,?,?,?)",(case["id"],float(own),case["review_issue"],int(evidence),json.dumps(case,separators=(",",":"),allow_nan=False),np.asarray(pred["X"][j],dtype="<f4").tobytes()))
        conn.execute("CREATE INDEX risk_idx ON cases(risk DESC,id)")
        conn.execute("CREATE INDEX evidence_idx ON cases(evidence,risk DESC)")
        conn.commit();assert conn.execute("SELECT COUNT(*) FROM cases").fetchone()[0]==6756
        conn.close()
        compressed=gzip.compress(db.read_bytes(),compresslevel=9,mtime=0)
    for p in out.glob("cohort.sqlite.gz.part*"):p.unlink()
    # Small deterministic parts keep git transport and free-host startup manageable.
    parts=[compressed[i:i+150000] for i in range(0,len(compressed),150000)]
    for i,part in enumerate(parts):(out/f"cohort.sqlite.gz.part{i:02d}").write_bytes(part)
    import hashlib
    (out/"cohort_manifest.json").write_text(json.dumps({"count":len(ordered),"parts":len(parts),"sha256":hashlib.sha256(compressed).hexdigest(),"feature_count":int(pred["X"].shape[1]),"scope":"Historical 90-day test cohort; tabular vectors, no verbatim review or original ID."},indent=2)+"\n")
    print("Packaged",len(ordered),"test customers;",len(compressed),"bytes;",len(parts),"parts")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("snapshots","trained","llm","out"):p.add_argument("--"+k,required=True)
    a=p.parse_args();build(a.snapshots,a.trained,a.llm,a.out)
