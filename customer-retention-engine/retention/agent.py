"""LangChain LCEL policy retrieval, deterministic safeguards, optional LLM drafting."""
from pathlib import Path
import json, os
import numpy as np
from pydantic import BaseModel, Field, ConfigDict
from sklearn.feature_extraction.text import TfidfVectorizer
from langchain_core.runnables import RunnableLambda
import faiss

class Draft(BaseModel):
    policy_id: str
    message: str = Field(max_length=500)

class OpenAIDraft(BaseModel):
    model_config=ConfigDict(extra="forbid")
    policy_id:str
    message:str
    explanation:str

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

    @staticmethod
    def openai_evidence(case,scored,base):
        """Keep the paid prompt specific to this case's actual SHAP directions.

        Use coarse contribution bands rather than exact raw feature values.
        Small/zero contributions must not be described as meaningful drivers.
        """
        drivers=[]
        for d in scored["drivers"][:4]:
            magnitude=abs(d["contribution"])
            drivers.append({"feature":d["feature"],
                "direction":"higher model risk" if d["contribution"]>0 else "lower model risk" if d["contribution"]<0 else "neutral",
                "magnitude":"not material" if magnitude<0.005 else "small" if magnitude<0.05 else "larger"})
        return {"issue_category":base["issue"],
                "low_rating":case.get("review_score") is not None and case["review_score"]<=2,
                "delay_observed":bool(case["late_delivered"] or case["overdue_open"]),"model_drivers":drivers}

    def openai_draft(self,case,scored,base):
        """Bounded, structured OpenAI draft after deterministic retrieval.

        The provider receives illustrative policy + coarse, derived evidence;
        never original IDs, review text, exact payment, cutoff, or vector data.
        """
        from langchain_openai import ChatOpenAI
        from langchain_core.prompts import ChatPromptTemplate
        api_key=os.environ["OPENAI_API_KEY"]
        model=os.getenv("OPENAI_MODEL","gpt-4o-mini") or "gpt-4o-mini"
        llm=ChatOpenAI(base_url="https://api.openai.com/v1",api_key=api_key,model=model,
            temperature=0,max_tokens=350,timeout=15,max_retries=0,model_kwargs={"store":False})
        structured=llm.with_structured_output(OpenAIDraft,method="json_schema",strict=True)
        evidence=self.openai_evidence(case,scored,base)
        prompt=ChatPromptTemplate.from_messages([
            ("system","You draft an INTERNAL service-review note for a human operator. The retrieved policy is authoritative. Return the exact policy_id, a concise review message (max 500 characters), and a plain-English explanation (max 500 characters). Do not claim causality, certainty of churn, complaint text, eligibility, authorization, refunds, discounts, offers or actions taken. No customer outreach. In the explanation, mention the most relevant named SHAP driver(s) and their direction only if material; if the supplied drivers are all not material, say that evidence is weak. Distinguish observed service evidence from model associations. Never claim churn certainty. If evidence is limited, say so."),
            ("human","Policy ID: {policy_id}\nPolicy: {policy}\nPermitted action: {action}\nDerived evidence: {evidence}")])
        result=(prompt|structured).invoke({"policy_id":base["policy_id"],"policy":base["policy_text"],
            "action":base["recommended_action"],"evidence":json.dumps(evidence,allow_nan=False)})
        if not isinstance(result,OpenAIDraft):result=OpenAIDraft.model_validate(result)
        if result.policy_id!=base["policy_id"] or not (0<len(result.message)<=500 and 0<len(result.explanation)<=500):
            raise ValueError("Draft failed policy/length validation")
        return base|{"unverified_llm_draft":result.message,"openai_explanation":result.explanation,
                     "openai_model":model,"llm_status":"generated",
                     "draft_mode":"OpenAI structured internal draft — unverified, human review required"}
