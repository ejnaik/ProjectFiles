"""LangChain LCEL policy retrieval, deterministic safeguards, optional LLM drafting."""
from pathlib import Path
import json, os
import numpy as np
from pydantic import BaseModel, Field
from sklearn.feature_extraction.text import TfidfVectorizer
from langchain_core.runnables import RunnableLambda
import faiss

class Draft(BaseModel):
    policy_id: str
    message: str = Field(max_length=500)

class RetentionAgent:
    def __init__(self,path):
        spec=json.loads(Path(path).read_text());self.policies=spec["policies"];self.version=spec["version"]
        self.disclaimer=spec["disclaimer"]
        self.v=TfidfVectorizer(ngram_range=(1,2)).fit([p["title"]+" "+p["text"]+" "+" ".join(p["issues"]) for p in self.policies])
        vs=self.v.transform([p["title"]+" "+p["text"]+" "+" ".join(p["issues"]) for p in self.policies]).toarray().astype("float32")
        faiss.normalize_L2(vs);self.index=faiss.IndexFlatIP(vs.shape[1]);self.index.add(vs)
        self.chain=RunnableLambda(self._route)|RunnableLambda(self._retrieve)|RunnableLambda(self._draft)|RunnableLambda(self._guard)

    def _route(self,x):
        c=x["case"]
        issue=c["review_issue"]
        if not issue:
            if c["late_delivered"] or c["overdue_open"]:issue="delivery"
            elif c["review_score"] is not None and c["review_score"]<=2:issue="other_negative"
            else:issue="no_text"
        # Unknown consent defaults to no outreach. Issue-specific recommendation is advisory only.
        x=dict(x,issue=issue,route="Service review" if issue not in ("positive","no_text","unclear","neutral_or_mixed") else "Monitor or review")
        return x

    def _retrieve(self,x):
        issue=x["issue"];q=self.v.transform([issue.replace("_"," ")+" customer support "+issue]).toarray().astype("float32")
        faiss.normalize_L2(q);scores,ids=self.index.search(q,len(self.policies))
        eligible=[(self.policies[int(i)],float(v)) for v,i in zip(scores[0],ids[0]) if i>=0 and issue in self.policies[int(i)]["issues"]]
        policy,sim=eligible[0] if eligible else (self.policies[-1],0.)
        return dict(x,policy=policy,retrieval_similarity=sim)

    def _draft(self,x):
        p=x["policy"];return dict(x,draft=p["message"])

    def _guard(self,x):
        c=x["case"];p=x["policy"]
        # Human review always required; unknown consent cannot be treated as consent.
        return {"route":x["route"],"issue":x["issue"],"policy_id":p["id"],"policy_title":p["title"],
            "policy_text":p["text"],"recommended_action":p["action"],"draft_message":x["draft"],
            "contact_consent":c["contact_consent"],"contact_authorized":False,"offer_executed":False,
            "retrieval_similarity":x["retrieval_similarity"],"workflow":"LangChain LCEL + FAISS + deterministic guard",
            "draft_mode":"Canonical policy template (not a live LLM call)","human_review_required":True,"evidence_warning":"LLM issue classification is unverified; reviewer must check the underlying review before considering a policy. No causal or treatment claim.",
            "disclaimer":self.disclaimer,"policy_version":self.version}

    def plan(self,case,scored):
        return self.chain.invoke({"case":case,"scored":scored})

    def optional_llm_draft(self,case,scored,base_url=None,model=None,api_key=None):
        """Private, explicitly configured LLM draft. Never executes or authorizes an offer.
        Return the structured draft separately for human review; do not replace the canonical policy.
        Supports a local llama.cpp OpenAI-compatible endpoint or authorized private provider.
        """
        from langchain_openai import ChatOpenAI
        from langchain_core.prompts import ChatPromptTemplate
        from langchain_core.output_parsers import PydanticOutputParser
        base=self.plan(case,scored)
        if not (base_url or os.getenv("OPENAI_API_KEY")):
            raise ValueError("Provide a private local endpoint or explicitly authorized API key")
        llm=ChatOpenAI(base_url=base_url,api_key=api_key or os.getenv("OPENAI_API_KEY") or "local",
            model=model or "gpt-4o-mini",temperature=0,max_tokens=250)
        parser=PydanticOutputParser(pydantic_object=Draft)
        prompt=ChatPromptTemplate.from_messages([("system","Draft a short, non-monetary support message. No commitments, discounts, refunds, claims of intent or contact authorization. Use only the provided policy and structured evidence. {format}"),("human","Policy {policy_id}: {policy}\nIssue {issue}. Existing review evidence {score}.")])
        result=(prompt|llm|parser).invoke({"format":parser.get_format_instructions(),"policy_id":base["policy_id"],"policy":base["policy_text"],"issue":base["issue"],"score":case.get("review_score")})
        if result.policy_id!=base["policy_id"]:raise ValueError("LLM selected a different policy")
        base["unverified_llm_draft"]=result.message
        base["draft_mode"]="Optional private LLM draft; unverified and never automatically sent"
        return base
