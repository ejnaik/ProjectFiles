"""PostgreSQL persistence with SQLAlchemy Core, isolated retention schema.

A shared instance never means a shared application schema. All DDL and queries
are qualified by the dedicated schema. Only published featured data is seeded
to non-local databases. There are no raw Olist identifiers or review messages.
"""
import hashlib,json
from datetime import date,datetime,timedelta,timezone
from pathlib import Path
from sqlalchemy import (MetaData,Table,Column,String,Integer,Float,Boolean,DateTime,Date,
    Text,ForeignKeyConstraint,Index,select,func,create_engine,text,delete)
from sqlalchemy.dialects.postgresql import JSONB,insert
from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema
from .cohort import load_records,record_summary,has_evidence

SCHEMA="retention"
metadata=MetaData(schema=SCHEMA)
customers=Table("customers",metadata,Column("scope",String(24),primary_key=True),Column("customer_id",String(16),primary_key=True),
    Column("contact_consent",String(16),nullable=False),Column("feature_cutoff",Date,nullable=False))
def fk(table="customers"):
    return ForeignKeyConstraint(["scope","customer_id"],[f"{SCHEMA}.{table}.scope",f"{SCHEMA}.{table}.customer_id"],ondelete="CASCADE")
features=Table("customer_features",metadata,Column("scope",String(24),primary_key=True),Column("customer_id",String(16),primary_key=True),
    Column("orders",Integer,nullable=False),Column("total_payment",Float),Column("recency_days",Float),Column("review_score",Float),
    Column("late_delivered",Integer,nullable=False),Column("overdue_open",Integer,nullable=False),Column("service_evidence",Boolean,nullable=False),
    Column("risk",Float,nullable=False),Column("summary",JSONB,nullable=False),fk())
Index("ix_customer_features_risk",features.c.scope,features.c.risk)
vectors=Table("model_features",metadata,Column("scope",String(24),primary_key=True),Column("customer_id",String(16),primary_key=True),
    Column("model",String(32),primary_key=True),Column("vector",JSONB,nullable=False),
    Column("expected_inactivity",Float,nullable=False),Column("risk_percentile",Float,nullable=False),fk())
predictions=Table("churn_predictions",metadata,Column("scope",String(24),primary_key=True),Column("customer_id",String(16),primary_key=True),
    Column("model",String(32),primary_key=True),Column("model_revision",String(64),primary_key=True),
    Column("inactivity_probability",Float,nullable=False),Column("result",JSONB,nullable=False),
    Column("evaluations",Integer,nullable=False,server_default="1"),
    Column("first_scored_at",DateTime(timezone=True),server_default=func.now(),nullable=False),
    Column("last_scored_at",DateTime(timezone=True),server_default=func.now(),nullable=False),fk())
shap=Table("shap_explanations",metadata,Column("scope",String(24),primary_key=True),Column("customer_id",String(16),primary_key=True),
    Column("model",String(32),primary_key=True),Column("model_revision",String(64),primary_key=True),Column("rank",Integer,primary_key=True),
    Column("feature",Text,nullable=False),Column("contribution",Float,nullable=False),
    ForeignKeyConstraint(["scope","customer_id","model","model_revision"],
        [f"{SCHEMA}.churn_predictions.{x}" for x in ("scope","customer_id","model","model_revision")],ondelete="CASCADE"))
plans=Table("retention_plans",metadata,Column("scope",String(24),primary_key=True),Column("customer_id",String(16),primary_key=True),
    Column("model",String(32),primary_key=True),Column("model_revision",String(64),primary_key=True),
    Column("policy_version",String(64),primary_key=True),Column("policy_id",String(16),nullable=False),
    Column("result",JSONB,nullable=False),Column("generated_at",DateTime(timezone=True),server_default=func.now(),nullable=False),fk())
campaigns=Table("retention_campaigns",metadata,Column("scope",String(24),primary_key=True),Column("run_id",String(64),primary_key=True),
    Column("scenario",String(24),nullable=False),Column("focus",String(32),nullable=False),
    Column("budget_brl",Float,nullable=False),Column("min_roi",Float,nullable=False),
    Column("net_brl",Float,nullable=False),Column("simulated_roi",Float),
    Column("result",JSONB,nullable=False),Column("experiment_design",JSONB,nullable=False),
    Column("runs",Integer,nullable=False,server_default="1"),Column("created_at",DateTime(timezone=True),server_default=func.now(),nullable=False),
    Column("last_run_at",DateTime(timezone=True),server_default=func.now(),nullable=False))
actions=Table("optimized_actions",metadata,Column("scope",String(24),primary_key=True),Column("run_id",String(64),primary_key=True),
    Column("customer_id",String(16),primary_key=True),Column("action",String(32),nullable=False),
    Column("policy",String(16),nullable=False),Column("cost_brl",Float,nullable=False),
    Column("simulated_roi",Float,nullable=False),Column("value_segment",String(16)),
    ForeignKeyConstraint(["scope","run_id"],[f"{SCHEMA}.retention_campaigns.scope",f"{SCHEMA}.retention_campaigns.run_id"],ondelete="CASCADE"),fk())
seed_versions=Table("seed_versions",metadata,Column("scope",String(24),primary_key=True),Column("revision",String(64),nullable=False))
# A bounded, separate ledger/cache for public OpenAI calls. Every attempt is
# reserved before invoking the provider, even if the request later times out.
# Only validated internal notes (no credentials, raw reviews, or IDs) are cached.
draft_attempts=Table("openai_draft_attempts",metadata,
    Column("id",Integer,primary_key=True,autoincrement=True),
    Column("cache_key",String(64),nullable=False),
    Column("attempted_at",DateTime(timezone=True),server_default=func.now(),nullable=False),
    Column("finished_at",DateTime(timezone=True)),
    Column("result",JSONB(none_as_null=True)))
Index("ix_openai_draft_cache",draft_attempts.c.cache_key,draft_attempts.c.id)
DRAFT_TOTAL_LIMIT=100
DRAFT_DAILY_LIMIT=24
DRAFT_KEY_LIMIT=6  # per UTC day, not a permanent per-customer cap
DRAFT_CONCURRENT_LIMIT=2


def make_engine(url):
    parsed=make_url(url)
    if parsed.drivername in ("postgres","postgresql"):parsed=parsed.set(drivername="postgresql+psycopg")
    if parsed.drivername!="postgresql+psycopg":raise ValueError("RETENTION_DATABASE_URL must use PostgreSQL")
    return create_engine(parsed,pool_size=2,max_overflow=2,pool_pre_ping=True,pool_timeout=5,
                         connect_args={"connect_timeout":5},hide_parameters=True)

def upsert(conn,table,rows,keys,values=None):
    if not rows:return
    stmt=insert(table)
    updates={k:stmt.excluded[k] for k in (values or [c.name for c in table.columns if c.name not in keys])}
    conn.execute(stmt.on_conflict_do_update(index_elements=keys,set_=updates),rows)

def local_database(url):
    return make_url(url).host in ("localhost","127.0.0.1","::1")

class PostgresCohort:
    backend="postgresql"
    persistent=True
    def __init__(self,folder,url,allow_full=True):
        self.engine=make_engine(url)
        self.scope,rows=load_records(Path(folder),allow_full=allow_full and local_database(url))
        self.count=len(rows)
        # Serialize startup seed/migration for concurrent new workers. No schema
        # search_path changes or SQL against existing MediShift objects.
        revision=hashlib.sha256(json.dumps(rows,sort_keys=True,separators=(",",":")).encode()).hexdigest()
        with self.engine.begin() as conn:
            conn.execute(text("SELECT pg_advisory_xact_lock(84309521)"))
            conn.execute(CreateSchema(SCHEMA,if_not_exists=True));metadata.create_all(conn)
            existing=conn.execute(select(seed_versions.c.revision).where(seed_versions.c.scope==self.scope)).scalar_one_or_none()
            if existing!=revision:
                crows=[];frows=[];vrows=[]
                for c in rows:
                    key={"scope":self.scope,"customer_id":c["id"]};m=c["models"]["full_tabular"]
                    crows.append(key|{"contact_consent":c["contact_consent"],"feature_cutoff":date.fromisoformat(c["cutoff"])})
                    frows.append(key|{"orders":c["orders"],"total_payment":c["total_payment"],"recency_days":m["vector"][1],
                       "review_score":c["review_score"],"late_delivered":c["late_delivered"],"overdue_open":c["overdue_open"],
                       "service_evidence":has_evidence(c),"risk":m["expected_inactivity"],"summary":record_summary(c)})
                    for name,d in c["models"].items():vrows.append(key|{"model":name,"vector":d["vector"],"expected_inactivity":d["expected_inactivity"],"risk_percentile":d["risk_percentile"]})
                upsert(conn,customers,crows,["scope","customer_id"])
                upsert(conn,features,frows,["scope","customer_id"])
                upsert(conn,vectors,vrows,["scope","customer_id","model"])
                upsert(conn,seed_versions,[{"scope":self.scope,"revision":revision}],["scope"])
            persisted=conn.execute(select(func.count()).select_from(customers).where(customers.c.scope==self.scope)).scalar_one()
            if persisted!=self.count:raise RuntimeError("Feature seed count changed; use a fresh retention schema for a different cohort revision")

    def get(self,id):
        with self.engine.connect() as conn:
            summary=conn.execute(select(features.c.summary).where(features.c.scope==self.scope,features.c.customer_id==id)).scalar_one_or_none()
            if summary is None:raise KeyError(id)
            rows=conn.execute(select(vectors).where(vectors.c.scope==self.scope,vectors.c.customer_id==id)).mappings().all()
        return {k:v for k,v in summary.items() if k not in ("available_models","risk_percentile")}|{"models":{
            r["model"]:{k:r[k] for k in ("vector","expected_inactivity","risk_percentile")} for r in rows}}

    def page(self,search="",offset=0,limit=20,evidence=False,sort="risk"):
        escaped=search.upper().replace("!","!!").replace("%","!%").replace("_","!_")
        filt=[features.c.scope==self.scope,features.c.customer_id.like("%"+escaped+"%",escape="!")]
        if evidence:filt.append(features.c.service_evidence.is_(True))
        order={"risk":[features.c.risk.desc(),features.c.customer_id],"low_risk":[features.c.risk,features.c.customer_id],
            "id":[func.length(features.c.customer_id),features.c.customer_id]}[sort]
        with self.engine.connect() as conn:
            n=conn.execute(select(func.count()).select_from(features).where(*filt)).scalar_one()
            rows=conn.execute(select(features.c.summary,features.c.risk,features.c.service_evidence).where(*filt).order_by(*order).offset(offset).limit(limit)).mappings().all()
        return {"total":n,"offset":offset,"limit":limit,"scope":self.scope,"population":self.count,
            "items":[r["summary"]|{"inactivity_probability":r["risk"],"service_evidence":r["service_evidence"]} for r in rows]}

    def evidence_cases(self):
        with self.engine.connect() as conn:
            rows=conn.execute(select(features.c.summary,features.c.risk,features.c.recency_days)
                 .where(features.c.scope==self.scope,features.c.service_evidence.is_(True)).order_by(features.c.customer_id)).mappings().all()
        return [r["summary"]|{"inactivity_probability":r["risk"],"recency_days":r["recency_days"]} for r in rows]

    def health(self):
        with self.engine.connect() as conn:return conn.execute(text("SELECT 1")).scalar_one()==1

    def save_score(self,result,revision):
        key={"scope":self.scope,"customer_id":result["case_id"],"model":result["model"],"model_revision":revision}
        row=key|{"inactivity_probability":result["inactivity_probability"],"result":result}
        with self.engine.begin() as conn:
            stmt=insert(predictions).values(**row)
            conn.execute(stmt.on_conflict_do_update(index_elements=list(key),set_={"result":stmt.excluded.result,
                "inactivity_probability":stmt.excluded.inactivity_probability,"evaluations":predictions.c.evaluations+1,"last_scored_at":func.now()}))
            upsert(conn,shap,[key|{"rank":i,"feature":d["feature"],"contribution":d["contribution"]} for i,d in enumerate(result["drivers"],1)],list(key)+["rank"])

    def save_plan(self,id,model,revision,result):
        # Never persist an unverified LLM draft in the public canonical-plan table.
        canonical={k:v for k,v in result.items() if k not in ("unverified_llm_draft","openai_explanation","openai_model","llm_status")}
        row={"scope":self.scope,"customer_id":id,"model":model,"model_revision":revision,
             "policy_version":result["policy_version"],"policy_id":result["policy_id"],"result":canonical}
        with self.engine.begin() as conn:
            stmt=insert(plans).values(**row)
            conn.execute(stmt.on_conflict_do_update(index_elements=["scope","customer_id","model","model_revision","policy_version"],
                set_={"result":stmt.excluded.result,"policy_id":stmt.excluded.policy_id,"generated_at":func.now()}))

    def reserve_draft(self,key,force_refresh=False):
        """Atomically reuse a validated draft or reserve one bounded API call.

        The transaction lock spans workers and deployments, but is released
        before network I/O. Normal analysis reuses a matching draft, whereas
        an explicit regenerate request bypasses that cache. Failed attempts
        count; a short failure cooldown and in-flight guard prevent duplicates.
        """
        t=draft_attempts
        with self.engine.begin() as conn:
            conn.execute(text("SELECT pg_advisory_xact_lock(84309523)"))
            now=conn.execute(select(func.now())).scalar_one()
            midnight=now.astimezone(timezone.utc).replace(hour=0,minute=0,second=0,microsecond=0)
            cached=conn.execute(select(t.c.result).where(t.c.cache_key==key,t.c.result.is_not(None))
                .order_by(t.c.id.desc()).limit(1)).scalar_one_or_none()
            if cached is not None and not force_refresh:return "cached",cached
            rows=conn.execute(select(t.c.attempted_at,t.c.finished_at,t.c.result).where(t.c.cache_key==key)
                .order_by(t.c.id.desc())).mappings().all()
            if sum(r["attempted_at"]>=midnight for r in rows)>=DRAFT_KEY_LIMIT:return "limit",None
            # Successful drafts can be regenerated immediately. Pending calls
            # for this exact input cannot overlap; crashed calls age out.
            if rows:
                last=rows[0]
                if last["finished_at"] is None and last["attempted_at"]>now-timedelta(minutes=2):
                    return "busy",None
                if last["finished_at"] is not None and last["result"] is None and last["finished_at"]>now-timedelta(seconds=30):
                    return "cooldown",None
            def count(*where):
                return conn.execute(select(func.count()).select_from(t).where(*where)).scalar_one()
            if count()>=DRAFT_TOTAL_LIMIT or count(t.c.attempted_at>=midnight)>=DRAFT_DAILY_LIMIT:
                return "limit",None
            if count(t.c.finished_at.is_(None),t.c.attempted_at>now-timedelta(minutes=2))>=DRAFT_CONCURRENT_LIMIT:
                return "busy",None
            rid=conn.execute(insert(t).values(cache_key=key).returning(t.c.id)).scalar_one()
            return "reserved",rid

    def finish_draft(self,reservation,result=None):
        with self.engine.begin() as conn:
            conn.execute(draft_attempts.update().where(draft_attempts.c.id==reservation)
                .values(result=result,finished_at=func.now()))

    def save_campaign(self,result,request):
        # Deduplicate parameter-identical scenarios and bound public demo storage
        # at 200 distinct scenarios. Selected actions are a sample, never executed.
        aggregate={k:v for k,v in result.items() if k!="selected"}
        rid=hashlib.sha256(json.dumps(request,sort_keys=True).encode()).hexdigest()
        row={"scope":self.scope,"run_id":rid,"scenario":result["scenario"],"focus":result["focus"],
             "budget_brl":result["budget_brl"],"min_roi":result["min_roi"],
             "net_brl":result["optimized"]["simulated_net_brl"],"simulated_roi":result["optimized"]["simulated_roi"],
             "result":aggregate,"experiment_design":result["experiment_design"]}
        with self.engine.begin() as conn:
            conn.execute(text("SELECT pg_advisory_xact_lock(84309522)"))
            stmt=insert(campaigns).values(**row)
            conn.execute(stmt.on_conflict_do_update(index_elements=["scope","run_id"],set_={
                "result":stmt.excluded.result,"net_brl":stmt.excluded.net_brl,"simulated_roi":stmt.excluded.simulated_roi,
                "runs":campaigns.c.runs+1,"last_run_at":func.now()}))
            conn.execute(delete(actions).where(actions.c.scope==self.scope,actions.c.run_id==rid))
            items=[{"scope":self.scope,"run_id":rid,"customer_id":x["customer_id"],"action":x["action"],"policy":x["policy"],
                    "cost_brl":x["cost_brl"],"simulated_roi":x["simulated_roi"],"value_segment":x["value_segment"]} for x in result["selected"]]
            if items:conn.execute(insert(actions),items)
            old=select(campaigns.c.run_id).where(campaigns.c.scope==self.scope).order_by(campaigns.c.last_run_at.desc(),campaigns.c.run_id).offset(200)
            conn.execute(delete(campaigns).where(campaigns.c.scope==self.scope,campaigns.c.run_id.in_(old)))
        return rid

    def history(self,limit=10):
        with self.engine.connect() as conn:
            def count(t):return conn.execute(select(func.count()).select_from(t).where(t.c.scope==self.scope)).scalar_one()
            rows=conn.execute(select(campaigns.c.scenario,campaigns.c.focus,campaigns.c.budget_brl,campaigns.c.min_roi,
                campaigns.c.net_brl,campaigns.c.simulated_roi,campaigns.c.runs,campaigns.c.last_run_at)
                .where(campaigns.c.scope==self.scope).order_by(campaigns.c.last_run_at.desc()).limit(limit)).mappings().all()
            return {"backend":self.backend,"persistent":True,"prediction_records":count(predictions),"plan_records":count(plans),
                    "campaign_records":count(campaigns),"campaigns":[dict(x)|{"last_run_at":x["last_run_at"].isoformat()} for x in rows]}

    def close(self):self.engine.dispose()
