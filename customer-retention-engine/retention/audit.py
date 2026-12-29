"""Small single-reviewer semantic audit, sampled by rating for coverage.
The labels are deliberately kept separate from fitting; no review text or IDs published.
Not a human expert-annotated gold standard; the reviewer's judgments are subjective.
"""
import json,argparse
from pathlib import Path
import pandas as pd
import numpy as np
from sklearn.metrics import accuracy_score,f1_score,precision_score,recall_score
from .text_features import CODES,pilot_indices
LABELS=[0,2,3,0,1,3,3,3,2,6,3,3,2,0,0,0,1,2,4,5,0,1,0,7,0,3,1,7,0,0,4,0,1,3,0,3,3,2,0,2]

def run(snapshots,llm,output):
    s=pd.read_parquet(snapshots);p=pilot_indices(s)
    q=p[p.split=="test"].merge(s[["mean_review_score","review_text"]].reset_index(),left_on="row",right_on="index")
    q["band"]=pd.cut(q.mean_review_score,[-1,2,3,5],labels=["low","mid","high"])
    parts=[]
    for b,n in [("low",16),("mid",8),("high",16)]:
        g=q[q.band==b];parts.append(g.sample(min(n,len(g)),random_state=91))
    a=pd.concat(parts).sample(frac=1,random_state=92).reset_index(drop=True)
    assert len(a)==len(LABELS)
    ds={int(x["row"]):x for x in [json.loads(l) for l in Path(llm).read_text().splitlines()]}
    pred=np.array([ds[int(i)]["issue_code"] for i in a.row])
    y=np.array(LABELS);active=lambda v:np.isin(v,[1,2,3,4,5]).astype(int)
    b=active(y);lp=active(pred);rp=(a.mean_review_score.to_numpy()<=3).astype(int)
    def stats(y,p):return {"accuracy":float(accuracy_score(y,p)),"precision":float(precision_score(y,p,zero_division=0)),"recall":float(recall_score(y,p,zero_division=0)),"f1":float(f1_score(y,p,zero_division=0))}
    result={"scope":"40 written-review pilot test cases, stratified by rating (16 low, 8 middle, 16 high); nonrepresentative diagnostic",
            "annotator":"Single assistant semantic annotation, not independent human-expert ground truth; reviewed text before matching predictions",
            "categories":CODES,"manual_labels":LABELS,"predicted_labels":pred.tolist(),
            "category_accuracy":float(accuracy_score(y,pred)),"category_macro_f1":float(f1_score(y,pred,labels=sorted(set(y)),average="macro",zero_division=0)),
            "actionable_complaint_llm":stats(b,lp),"actionable_complaint_rating_le_3":stats(b,rp),
            "limitations":"Mixed reviews may contain several issues; dominant issue subjective. Rating-balanced sample, no confidence in population accuracy. Not used to tune or train final model."}
    Path(output).write_text(json.dumps(result,indent=2));print(json.dumps({k:v for k,v in result.items() if k not in ["manual_labels","predicted_labels"]},indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--snapshots",required=True);p.add_argument("--llm",required=True);p.add_argument("--output",required=True);a=p.parse_args();run(a.snapshots,a.llm,a.output)
