"""Train a real text classifier from separately labelled train and held-out CSV files."""
import argparse,json,re
from pathlib import Path
import pandas as pd, joblib
from sklearn.pipeline import make_pipeline
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report,f1_score
ROOT=Path(__file__).resolve().parent
def train(task,train_path,test_path,label_map=None):
    def read(path):
        a=pd.read_csv(path)
        if not {"text","label"}<=set(a): raise ValueError("CSV must have text,label columns")
        a=a.dropna(subset=["text","label"]).copy()
        a["text"]=a.text.astype(str).str.strip()
        a["key"]=a.text.map(lambda t:re.sub(r"\s+"," ",t.lower()))
        a=a[a.key!=""].drop_duplicates("key")
        a["label"]=a.label.astype(str).map(lambda v:label_map.get(v,v) if label_map else v)
        return a
    a,b=read(train_path),read(test_path); overlap=int(b.key.isin(a.key).sum()); b=b[~b.key.isin(a.key)]
    if task=="sentiment" and not (set(a.label)|set(b.label))<= {"bullish","bearish","neutral"}:
        raise ValueError("Map sentiment labels to bullish,bearish,neutral with --label-map")
    if len(a)<10 or len(b)<3 or a.label.nunique()<2 or not set(b.label)<=set(a.label): raise ValueError("Insufficient data or unseen labels")
    pipe=make_pipeline(TfidfVectorizer(ngram_range=(1,2),min_df=1,max_features=60000,sublinear_tf=True),LogisticRegression(max_iter=1000,class_weight="balanced",random_state=42))
    pipe.fit(a.text,a.label); pred=pipe.predict(b.text)
    report={"task":task,"method":"TF-IDF + logistic regression","train_rows":len(a),"test_rows":len(b),"test_duplicates_removed":overlap,
            "macro_f1":f1_score(b.label,pred,average="macro"),"weighted_f1":f1_score(b.label,pred,average="weighted"),
            "majority_macro_f1":f1_score(b.label,[a.label.mode()[0]]*len(b),average="macro"),"per_class":classification_report(b.label,pred,output_dict=True,zero_division=0)}
    out=ROOT/"artifacts"; out.mkdir(exist_ok=True); joblib.dump(pipe,out/f"{task}_model.joblib"); (out/f"{task}_metrics.json").write_text(json.dumps(report,indent=2)); return report
if __name__=="__main__":
    p=argparse.ArgumentParser(); p.add_argument("--task",choices=["topic","sentiment"],required=True); p.add_argument("--train",required=True); p.add_argument("--test",required=True); p.add_argument("--label-map",default="{}"); a=p.parse_args(); print(json.dumps(train(a.task,a.train,a.test,json.loads(a.label_map)),indent=2))
