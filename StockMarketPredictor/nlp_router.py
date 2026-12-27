"""Financial topic classifier and separately identified sentiment method."""
import re
from functools import lru_cache
from pathlib import Path
import joblib
from topic_labels import TOPIC_LABELS
ROOT=Path(__file__).resolve().parent
POS=set("beat beats growth gains gain strong improved improves surge expansion positive profitable upgrade raised robust upside rises".split())
NEG=set("miss misses loss losses weak decline declines falling risk downgrade cut negative fraud litigation contraction slump downside warning".split())
TOPICS={"earnings":"earnings revenue profit margin results guidance quarter","market":"price market shares trading index stock rally","risk":"risk warning debt default litigation volatility fraud","macro":"inflation economy rates central bank recession policy","corporate":"merger acquisition dividend buyback management expansion"}
@lru_cache(maxsize=4)
def model(task):
    p=ROOT/"artifacts"/f"{task}_model.joblib"
    return joblib.load(p) if p.exists() else None
def classify_sentiment(text):
    s=set(re.findall(r"[a-z]+",text.lower()));m=model("sentiment")
    if m:
        label=str(m.predict([text])[0]);score={"bullish":1,"bearish":-1,"neutral":0}[label];method="trained-tfidf-logreg"
    else:
        score=(len(s&POS)-len(s&NEG))/max(1,len(s&(POS|NEG)))
        label="bullish" if score>0 else "bearish" if score<0 else "neutral";method="keyword-heuristic-v1"
    return {"sentiment":label,"sentiment_score":float(score),"sentiment_method":method}
def classify(text):
    result=classify_sentiment(text);t=model("topic")
    if t:
        label=t.predict([text])[0]
        try:topic=TOPIC_LABELS[int(label)]
        except (ValueError,KeyError):topic=str(label)
        tm="trained-tfidf-linearsvc" if "classifier" in getattr(t,"named_steps",{}) else "trained-topic-classifier"
        result.update(topic=topic,topic_method=tm)
    else:
        s=set(re.findall(r"[a-z]+",text.lower()));counts={k:len(s&set(v.split())) for k,v in TOPICS.items()}
        result.update(topic=max(counts,key=counts.get) if max(counts.values()) else "other",topic_method="keyword-heuristic-v1")
    return result
