"""Policy retrieval via vector search. Retrieval is not authorization."""
import json
import numpy as np
import faiss
from sklearn.feature_extraction.text import TfidfVectorizer
from .config import POLICY_PATH
from .llm import LLMClient

def eligible(policy, tier, row, consent, days_since_offer):
    # Always honor opt-out and never allow the generator to override deterministic constraints.
    if tier not in policy['tiers']: return False
    if not consent and policy['id']!='P07': return False
    # Explicit cancellation intent must go to respectful cancellation assistance.
    if tier in ('high','medium') and row.get('support_cancellation',0) and policy['id']!='P06': return False
    if policy['id']=='P03':
        return (row['Contract']=='Month-to-month' and int(row['tenure'])>=6
                and days_since_offer is not None and days_since_offer>=30
                and not bool(row.get('support_unresolved',0)))
    if policy['id']=='P05': return int(row['tenure'])<=6
    if policy['id']=='P06': return bool(row.get('support_cancellation',0))
    return True

class Playbook:
    def __init__(self,path=POLICY_PATH,embedding='tfidf'):
        source=json.loads(path.read_text(encoding='utf-8'))
        self.version=source['version']; self.docs=source['policies']; self.embedding=embedding
        self.client=LLMClient() if embedding=='remote' else None
        texts=[p['title']+' '+p['text'] for p in self.docs]
        if self.client:
            vectors=np.asarray(self.client.embed(texts),dtype=np.float32)
        else:
            self.vectorizer=TfidfVectorizer(ngram_range=(1,2),sublinear_tf=True)
            vectors=self.vectorizer.fit_transform(texts).toarray().astype(np.float32)
        vectors=np.ascontiguousarray(vectors)
        faiss.normalize_L2(vectors)
        self.index=faiss.IndexFlatIP(vectors.shape[1]); self.index.add(vectors)

    def retrieve(self,query,tier,row,consent,days_since_offer,k=3):
        if self.client: vector=np.array(self.client.embed([query]),dtype=np.float32)
        else: vector=self.vectorizer.transform([query]).toarray().astype(np.float32)
        vector=np.ascontiguousarray(vector); faiss.normalize_L2(vector)
        scores,indices=self.index.search(vector,len(self.docs))
        candidates=[]
        for idx,score in zip(indices[0],scores[0]):
            doc=self.docs[int(idx)]
            if eligible(doc,tier,row,consent,days_since_offer):
                candidates.append({**doc,'retrieval_score':round(float(score),4)})
        # Explicit issue evidence takes precedence over general semantic similarity.
        # This is deterministic policy routing, not a claimed causal relationship.
        priority=[]
        if row.get('support_cancellation',0): priority=['P06']
        elif row.get('support_unresolved',0):
            if row.get('support_reliability',0): priority.append('P01')
            if row.get('support_billing',0): priority.append('P02')
        candidates.sort(key=lambda d:priority.index(d['id']) if d['id'] in priority else len(priority))
        return candidates[:k]
