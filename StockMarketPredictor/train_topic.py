"""Financial topic classifier: compare sparse supervised candidates on training-only split."""
import argparse, hashlib,json,platform
from pathlib import Path
import joblib, numpy as np, pandas as pd, sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import Pipeline,FeatureUnion
from sklearn.svm import LinearSVC
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report,accuracy_score,f1_score,confusion_matrix
from topic_labels import TOPIC_LABELS
from text_features import normalize_financial_text
ROOT=Path(__file__).resolve().parent
def read_split(path):
    d=pd.read_csv(path).dropna(subset=["text","label"]).copy()
    d["label"]=pd.to_numeric(d.label,errors="raise").astype(int)
    if set(d.label)-set(TOPIC_LABELS): raise ValueError("Unknown topic label")
    d["key"]=d.text.map(normalize_financial_text)
    d=d[d.key!=""]
    # Exclude ambiguous normalized duplicates rather than arbitrarily choosing labels.
    ambiguous=set(d.groupby("key").label.nunique().loc[lambda x:x>1].index)
    return d[~d.key.isin(ambiguous)].drop_duplicates("key").reset_index(drop=True)
def candidate(hybrid,c):
    word=TfidfVectorizer(preprocessor=normalize_financial_text,ngram_range=(1,2),token_pattern=r"(?u)\b[\w$%]+\b",min_df=2,max_features=90000,sublinear_tf=True,dtype=np.float32)
    featurizer=FeatureUnion([("word",word),("char",TfidfVectorizer(preprocessor=normalize_financial_text,analyzer="char_wb",ngram_range=(3,5),min_df=3,max_features=125000,sublinear_tf=True,dtype=np.float32))],transformer_weights={"word":1.0,"char":.65}) if hybrid else word
    return Pipeline([("features",featurizer),("classifier",LinearSVC(C=c,class_weight=None,random_state=42,dual="auto",max_iter=2500))])
def train(train_path,valid_path,out=None):
    out=Path(out or ROOT/"artifacts");out.mkdir(parents=True,exist_ok=True)
    a,b=read_split(train_path),read_split(valid_path)
    overlap=b.key.isin(a.key);removed=int(overlap.sum());b=b[~overlap].reset_index(drop=True)
    labels=list(TOPIC_LABELS)
    tr,va=train_test_split(a,test_size=.2,random_state=42,stratify=a.label)
    scores=[]
    for hybrid,c in [(False,1.0),(True,1.0),(True,2.0)]:
        m=candidate(hybrid,c);m.fit(tr.text,tr.label);pred=m.predict(va.text)
        r={"word_char":hybrid,"C":c,"weighted_f1":float(f1_score(va.label,pred,average="weighted")),"macro_f1":float(f1_score(va.label,pred,average="macro"))};scores.append(r); print("Internal split",r,flush=True)
    selected=max(scores,key=lambda x:x["weighted_f1"])
    m=candidate(selected["word_char"],selected["C"]);m.fit(a.text,a.label);pred=m.predict(b.text)
    truth=b.label.to_numpy()
    report={"task":"financial topic classification (20 classes; not sentiment)","method":"TF-IDF "+("word + character n-grams" if selected["word_char"] else "word n-grams")+" + LinearSVC","selected_configuration":selected,"internal_validation":scores,"train_original":len(pd.read_csv(train_path)),"validation_original":len(pd.read_csv(valid_path)),"train_unique":len(a),"validation_unique_after_cross_split_exclusion":len(b),"cross_split_normalized_duplicates_removed":removed,"accuracy":float(accuracy_score(truth,pred)),"weighted_f1":float(f1_score(truth,pred,average="weighted")),"macro_f1":float(f1_score(truth,pred,average="macro")),"majority_weighted_f1":float(f1_score(truth,[int(a.label.mode().iloc[0])]*len(b),average="weighted")),"label_mapping":TOPIC_LABELS,"per_class":classification_report(truth,pred,labels=labels,target_names=list(TOPIC_LABELS.values()),output_dict=True,zero_division=0),"confusion_matrix":confusion_matrix(truth,pred,labels=labels).tolist(),"source_hashes":{"train_sha256":hashlib.sha256(Path(train_path).read_bytes()).hexdigest(),"validation_sha256":hashlib.sha256(Path(valid_path).read_bytes()).hexdigest()},"versions":{"python":platform.python_version(),"sklearn":sklearn.__version__},"limitations":"Random internal validation over training split; external validation is independently supplied, not a temporal market evaluation. No sentiment or event timestamp labels."}
    joblib.dump(m,out/"topic_model.joblib",compress=3)
    private_provenance={"source_hashes":report.pop("source_hashes")}
    (out/"topic_private_provenance.json").write_text(json.dumps(private_provenance,indent=2),encoding="utf-8")
    (out/"topic_metrics.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    pd.DataFrame({"actual_label":truth,"predicted_label":pred}).to_csv(out/"topic_predictions.csv",index=False)
    print("Final validation", {k:report[k] for k in ["train_unique","validation_unique_after_cross_split_exclusion","weighted_f1","macro_f1","accuracy"]},flush=True)
    return report
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--train",required=True);p.add_argument("--valid",required=True);a=p.parse_args();train(a.train,a.valid)
