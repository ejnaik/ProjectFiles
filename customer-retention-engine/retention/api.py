"""Public FastAPI. No original customer IDs, raw customer text or unrestricted calls."""
from contextlib import asynccontextmanager
from fastapi import FastAPI,HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel,Field
from .service import ROOT,get_service

@asynccontextmanager
async def lifespan(app):
    get_service();yield

app=FastAPI(title="Olist Retention Intelligence",version="2.0.0",lifespan=lifespan,
    description="Historical order-inactivity modeling, measured text ablations, native TreeSHAP and policy-grounded advisory plans.")
class ScoreRequest(BaseModel):
    customer_id:str=Field(pattern=r"^OL-[0-9]{3}$")
    model:str="full_tabular"

@app.get("/",include_in_schema=False)
def root():return FileResponse(ROOT/"web"/"index.html",media_type="text/html")
@app.get("/health")
def health():
    s=get_service();return {"status":"ok","dataset":"Olist","version":"2.0.0","models":list(s.bundles),"cases":len(s.cases)}
@app.get("/metrics")
def metrics():return get_service().metrics
@app.get("/customers")
def customers():
    s=get_service();return [s.summary(c) for c in s.cases.values()]
@app.get("/customers/{customer_id}")
def customer(customer_id:str):
    try:return get_service().summary(get_service().case(customer_id))
    except KeyError:raise HTTPException(404,"Unknown demo case")
@app.post("/score")
def score(req:ScoreRequest):
    try:return get_service().score(req.customer_id,req.model)
    except KeyError:raise HTTPException(404,"Unknown demo case")
    except ValueError as e:raise HTTPException(400,str(e))
@app.post("/retention-plan")
def plan(req:ScoreRequest):
    try:return get_service().plan(req.customer_id,req.model)
    except KeyError:raise HTTPException(404,"Unknown demo case")
    except ValueError as e:raise HTTPException(400,str(e))
