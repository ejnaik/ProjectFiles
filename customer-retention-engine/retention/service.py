"""Lightweight inference service. XGBoost's native TreeSHAP is exact for the saved trees."""
from pathlib import Path
from functools import lru_cache
import gzip,json,math,os,hashlib
import numpy as np
import xgboost as xgb
from .agent import RetentionAgent
from .cohort import Cohort

ROOT=Path(__file__).resolve().parents[1]
LABELS={"orders_30d":"Orders in first 30 days","days_since_last_order":"Days since last order","total_payment":"Total payment (BRL)","mean_payment":"Mean payment","max_payment":"Largest payment","items":"Items purchased","distinct_products":"Distinct products","distinct_sellers":"Distinct sellers","distinct_categories":"Distinct categories","total_price":"Total item price","total_freight":"Total freight","freight_share":"Freight share","max_installments":"Payment installments","delivered_orders":"Delivered orders","pending_orders":"Orders not delivered at cutoff","mean_delivery_days":"Delivery duration","late_delivered_orders":"Late deliveries","overdue_open_orders":"Overdue open orders","mean_delay_days":"Average delivery delay","review_count":"Reviews available","mean_review_score":"Average rating","min_review_score":"Lowest rating","low_review_count":"Low ratings","has_review_text":"Written feedback present","days_since_review":"Days since review","payment_count":"Payment count","first_purchase_weekday":"Purchase weekday","first_purchase_hour":"Purchase hour"}

class Engine:
    def __init__(self,root=ROOT):
        self.root=Path(root);folder=self.root/"artifacts"/"demo"
        self.metrics=json.loads((folder/"metrics.json").read_text())
        featured_ids=[c["id"] for c in json.loads((folder/"cases.json").read_text())]
        self.bundles={};self.revisions={}
        for path in sorted(folder.glob("*.json.gz")):
            m=xgb.Booster(params={"nthread":1})
            m.load_model(bytearray(gzip.decompress(path.read_bytes())))
            name=path.name.removesuffix(".json.gz");self.bundles[name]=m
            self.revisions[name]=hashlib.sha256(path.read_bytes()).hexdigest()
        public=os.getenv("RETENTION_PUBLIC_DEMO","").lower() in ("1","true","yes")
        url=os.getenv("RETENTION_DATABASE_URL")
        if url:
            from .database import PostgresCohort
            self.cohort=PostgresCohort(folder,url,allow_full=not public)
        else:self.cohort=Cohort(folder,allow_full=not public)
        self.cases={id:self.cohort.get(id) for id in featured_ids}
        self.horizon_benchmark=json.loads((folder/"horizon_benchmark.json").read_text())
        self.agent=RetentionAgent(self.root/"policies"/"playbook.json")

    def case(self,id):
        return self.cohort.get(id)

    def summary(self,c):
        return {k:v for k,v in c.items() if k!="models"}|{"available_models":list(c["models"])}

    def score(self,id,model="full_tabular"):
        c=self.case(id)
        if model not in self.bundles or model not in c["models"]:raise ValueError("Model not available for this historical case")
        row=c["models"][model];booster=self.bundles[model]
        d=xgb.DMatrix(np.array([row["vector"]],dtype="float32"),feature_names=booster.feature_names)
        repeat=float(booster.predict(d)[0]);risk=1-repeat
        # XGBoost output margin and SHAP originally describe repeat ordering, hence negate for inactivity.
        contrib=-booster.predict(d,pred_contribs=True)[0].astype(float)
        base=float(contrib[-1]);raw_margin=float(-booster.predict(d,output_margin=True)[0])
        group={}
        for k,v in zip(booster.feature_names,contrib[:-1]):
            label=("TF-IDF text representation" if k.startswith("tfidf_") else "Multilingual encoder text representation" if k.startswith("e5_") else k.replace("llm_","LLM issue: ").replace("_"," ") if k.startswith("llm_") else LABELS.get(k,k))
            group[label]=group.get(label,0.)+float(v)
        effects=[{"feature":k,"contribution":v} for k,v in sorted(group.items(),key=lambda q:abs(q[1]),reverse=True)]
        result={"case_id":id,"model":model,"inactivity_probability":risk,"repeat_probability":repeat,
           "risk_percentile":row["risk_percentile"],"base_log_odds":base,"inactivity_log_odds":raw_margin,
           "shap_additivity_error":abs(base+sum(group.values())-raw_margin),"drivers":effects[:8],
           "scope":"Weighted written-review pilot" if model.startswith("pilot") else "Full chronological cohort",
           "decision_note":"Research score only. Low minority-event discrimination; do not authorize outreach from score alone."}
        self.cohort.save_score(result,self.revisions[model]);return result

    def plan(self,id,model,scored=None,use_openai=False):
        c=self.case(id);scored=scored if scored is not None else self.score(id,model)
        base=self.agent.plan(c,scored)
        self.cohort.save_plan(id,model,self.revisions[model],base)
        return self._draft(c,scored,base,model) if use_openai else base

    def openai_configured(self):
        # No persistent ledger = no paid public requests. Fail closed even if
        # an API key happens to be present in a non-persistent local demo.
        return bool(os.getenv("OPENAI_API_KEY") and self.cohort.persistent
                    and hasattr(self.cohort,"reserve_draft"))

    def _draft(self,c,scored,base,model):
        def fallback(status):
            return base|{"llm_status":status,"draft_mode":"Canonical policy template (no new OpenAI draft)"}
        # Public users cannot send arbitrary prompts or trigger calls for the
        # private full cohort. Only the fixed published featured cases qualify.
        if not self.openai_configured():return fallback("not_configured")
        if c["id"] not in self.cases:return fallback("not_featured")
        provider=os.getenv("OPENAI_MODEL","gpt-4o-mini") or "gpt-4o-mini"
        # Invalidate on input/model/policy/prompt changes. The digest, not
        # the source data, goes into the separate bounded cache ledger.
        key=hashlib.sha256(json.dumps({
            "prompt_version":"openai-internal-v1","case":c["id"],"model":model,
            "revision":self.revisions[model],"provider":provider,"policy":base,
            "low_rating":c.get("review_score") is not None and c["review_score"]<=2,
            "delay":bool(c["late_delivered"] or c["overdue_open"]),
            "drivers":[(d["feature"],d["contribution"]>0) for d in scored["drivers"][:4]]
        },sort_keys=True).encode()).hexdigest()
        try:status,value=self.cohort.reserve_draft(key)
        except Exception:return fallback("unavailable")
        if status=="cached":
            return base|value|{"llm_status":"cached","draft_mode":"Previously generated OpenAI draft — cached, human review required"}
        if status!="reserved":return fallback(status)
        try:
            result=self.agent.openai_draft(c,scored,base)
            # Only the already-validated fields are cached, never the prompt,
            # scores, credentials or authoritative decision in the cache.
            fields={k:result[k] for k in ("unverified_llm_draft","openai_explanation","openai_model")}
        except Exception:
            # No exceptions or provider credentials appear in responses/logs.
            try:self.cohort.finish_draft(value)
            except Exception:pass
            return fallback("unavailable")
        try:self.cohort.finish_draft(value,fields)
        except Exception:pass  # The reservation remains charged against the budget.
        return result

    def analyze(self,id,model,use_openai=True):
        """One API request executes scoring, SHAP, retrieval, and optional LLM."""
        score=self.score(id,model)
        return {"score":score,"plan":self.plan(id,model,score,use_openai=use_openai)}


@lru_cache(maxsize=1)
def get_service():return Engine()
