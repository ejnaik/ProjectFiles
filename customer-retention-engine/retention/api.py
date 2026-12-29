"""Public FastAPI. No original customer IDs, raw customer text or unrestricted calls."""
from contextlib import asynccontextmanager
import json,os,secrets,time,threading
from collections import deque
from fastapi import FastAPI,HTTPException,Query,Header
from typing import Literal
from fastapi.responses import FileResponse,JSONResponse
from pydantic import BaseModel,Field
from .service import ROOT,get_service
from .campaign import optimize

@asynccontextmanager
async def lifespan(app):
    s=get_service()
    try:yield
    finally:
        s.cohort.close();get_service.cache_clear()

app=FastAPI(title="Olist Retention Intelligence",version="4.1.0",lifespan=lifespan,
    description="Historical order-inactivity modeling, measured text ablations, native TreeSHAP and policy-grounded advisory plans.")
class ScoreRequest(BaseModel):
    customer_id:str=Field(pattern=r"^OL-[0-9]{3,4}$")
    model:str="full_tabular"

class PlanRequest(ScoreRequest):
    use_openai:bool=False

@app.get("/dashboard",include_in_schema=False)
@app.get("/",include_in_schema=False)
def root():
    # The single bundled HTML contains the entire dashboard UI. Revalidate
    # every visit instead of letting a previous layout survive a redeploy.
    # /dashboard also provides an independent entry URL for old cached tabs.
    return FileResponse(ROOT/"web"/"index.html",media_type="text/html",headers={
        "Cache-Control":"no-store, no-cache, must-revalidate, max-age=0",
        "Pragma":"no-cache","Expires":"0","X-Olist-UI-Revision":"retention-v7"})
@app.get("/health")
def health():
    s=get_service()
    try:
        if not s.cohort.health():raise RuntimeError("Database health check failed")
    except Exception:raise HTTPException(503,"Retention storage unavailable")
    return {"status":"ok","dataset":"Olist","version":"4.1.0","models":list(s.bundles),"cases":s.cohort.count,
            "featured_cases":len(s.cases),"cohort_scope":s.cohort.scope,"database_backend":s.cohort.backend,
            "persistent":s.cohort.persistent,"openai_configured":openai_configured()}
@app.get("/metrics")
def metrics():return get_service().metrics
@app.get("/customers")
def customers():
    s=get_service();return [s.summary(c) for c in s.cases.values()]
@app.get("/customers/{customer_id}")
def customer(customer_id:str):
    try:return get_service().summary(get_service().case(customer_id))
    except KeyError:raise HTTPException(404,"Unknown historical case")
@app.post("/score")
def score(req:ScoreRequest):
    try:return get_service().score(req.customer_id,req.model)
    except KeyError:raise HTTPException(404,"Unknown historical case")
    except ValueError as e:raise HTTPException(400,str(e))
# One live provider call per authorized request; hourly limit protects the
# free web instance and the operator's API budget. No key/token in logs.
_calls=deque();_call_lock=threading.Lock()
def openai_configured():
    return bool(os.getenv("OPENAI_API_KEY") and len(os.getenv("RETENTION_OPERATOR_TOKEN",""))>=32)

def verify_operator(token):
    """Check the separate high-entropy operator credential without invoking the LLM.

    Compare encoded bytes so non-ASCII input is safely rejected rather than raising
    a TypeError. The token is never returned, logged, or saved in the database.
    """
    if not openai_configured():raise HTTPException(503,"Live OpenAI draft is not configured; use the free policy plan")
    expected=os.environ["RETENTION_OPERATOR_TOKEN"]
    if not token or len(token)>256 or not secrets.compare_digest(token.encode("utf-8"),expected.encode("utf-8")):
        raise HTTPException(401,"Invalid or missing operator token. Copy RETENTION_OPERATOR_TOKEN from Render; do not enter the OpenAI API key.")

@app.post("/operator/verify",summary="Validate operator access without a paid API call")
def validate_operator(x_operator_token:str|None=Header(default=None)):
    verify_operator(x_operator_token)
    return JSONResponse({"authorized":True},headers={"Cache-Control":"no-store"})


def authorize_openai(token):
    verify_operator(token)
    now=time.monotonic()
    with _call_lock:
        while _calls and _calls[0]<=now-3600:_calls.popleft()
        if len(_calls)>=8:raise HTTPException(429,"Live draft hourly limit reached")
        _calls.append(now)

@app.post("/retention-plan")
def plan(req:PlanRequest,x_operator_token:str|None=Header(default=None)):
    if req.use_openai:authorize_openai(x_operator_token)
    try:
        service=get_service()
        return service.plan_openai(req.customer_id,req.model) if req.use_openai else service.plan(req.customer_id,req.model)
    except KeyError:raise HTTPException(404,"Unknown historical case")
    except ValueError as e:raise HTTPException(400,str(e))

class CampaignRequest(BaseModel):
    budget_brl:float=Field(default=500,ge=0,le=50000,allow_inf_nan=False)
    specialist_limit:int=Field(default=40,ge=0,le=6756)
    scenario:Literal["pessimistic","base","optimistic"]="base"
    margin_rate:float=Field(default=.3,ge=.05,le=.8,allow_inf_nan=False)
    min_roi:float=Field(default=.2,ge=0,le=5,allow_inf_nan=False)
    focus:Literal["all","active_or_frequent","active_and_frequent"]="all"

@app.get("/cohort")
def cohort(search:str=Query("",max_length=12),offset:int=Query(0,ge=0,le=6756),
           limit:int=Query(20,ge=1,le=100),evidence:bool=False,
           sort:Literal["risk","id","low_risk"]="risk"):
    return get_service().cohort.page(search,offset,limit,evidence,sort)

@app.get("/research/horizon-benchmark")
def horizon_benchmark():
    return get_service().horizon_benchmark

@app.post("/campaign/optimize")
def campaign(req:CampaignRequest):
    s=get_service()
    base_rate=1-s.metrics["full"]["metrics"]["tabular"]["prevalence"]
    result=optimize(s.cohort,s.agent,req.budget_brl,req.specialist_limit,req.scenario,req.margin_rate,base_rate,req.min_roi,req.focus)
    run_id=s.cohort.save_campaign(result,req.model_dump())
    return result|{"persisted":bool(run_id),"run_id":run_id}

@app.get("/history")
def history(limit:int=Query(10,ge=1,le=50)):
    # Aggregate records only; no customer IDs, drafts, credentials or other schemas.
    return get_service().cohort.history(limit)

@app.get("/research/campaign-benchmark")
def campaign_benchmark():
    return json.loads((ROOT/"artifacts"/"demo"/"campaign_benchmark.json").read_text())

@app.get("/research/rfm-portfolio")
def rfm_portfolio():
    return json.loads((ROOT/"artifacts"/"demo"/"rfm_portfolio.json").read_text())
