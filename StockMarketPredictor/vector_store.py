"""Evidence retrieval using persistent Chroma and bounded point-in-time corpus."""
import os
os.environ.setdefault("ANONYMIZED_TELEMETRY","False")
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import HashingVectorizer
from nlp_router import classify
from data_store import ROOT,documents
from functools import lru_cache
VEC=HashingVectorizer(n_features=1024,alternate_sign=False,norm="l2",ngram_range=(1,2),stop_words="english")
@lru_cache(maxsize=1)
def collection():
    import chromadb
    client=chromadb.PersistentClient(path=str(ROOT/"artifacts"/"chroma"))
    return client.get_or_create_collection("financial_evidence_v3",metadata={"hnsw:space":"cosine"})
def retrieve(ticker,dataset,as_of,query,k=5):
    docs=documents(ticker,dataset,as_of)
    if not docs: return [],"no eligible documents"
    texts=[x["title"]+" "+x["text"] for x in docs]
    embeddings=VEC.transform(texts); q=VEC.transform([query])
    method="SQLite + exact hashed lexical cosine"
    # Chroma indexes eligible docs only; canonical score/ranking rechecks all eligible rows.
    try:
        c=collection()
        for start in range(0,len(docs),250):
            batch=docs[start:start+250]
            c.upsert(ids=[x["id"] for x in batch],embeddings=embeddings[start:start+len(batch)].toarray().tolist(),metadatas=[{"ticker":x["ticker"],"dataset":x["dataset"],"available_epoch":int(pd.Timestamp(x["available_at"]).timestamp())} for x in batch],documents=texts[start:start+len(batch)])
        # Constrain retrieval to ticker AND dataset and eligible canonical IDs.
        result=c.query(query_embeddings=q.toarray().tolist(),n_results=min(len(docs),max(k*5,k)),where={"$and":[{"ticker":ticker.upper()},{"dataset":dataset},{"available_epoch":{"$lte":int(pd.Timestamp(as_of).timestamp())}}]},include=["distances"])
        known={x["id"] for x in docs}; candidates=set(result["ids"][0])&known
        # A later indexed document may hide eligible hits; exact canonical re-ranking guarantees as-of safety.
        method="Chroma persistent hashed lexical retrieval + exact cosine re-ranking"
    except Exception:
        candidates={x["id"] for x in docs}
    similarities=(embeddings@q.T).toarray().ravel()
    order=sorted(range(len(docs)),key=lambda i:(similarities[i],docs[i]["available_at"]),reverse=True)
    selected=[]
    analyzer=VEC.build_analyzer(); query_terms=set(analyzer(query))
    for i in order:
        if docs[i]["id"] not in candidates or similarities[i]<.025 or not query_terms.intersection(analyzer(texts[i])): continue
        item=dict(docs[i]); item.update(classify(texts[i])); item["relevance"]=float(similarities[i]); selected.append(item)
        if len(selected)>=k: break
    return selected,method
