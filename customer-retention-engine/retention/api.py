"""FastAPI serving endpoints. The hosted demo restricts requests to fictional cases."""
from typing import Literal
import os
from contextlib import asynccontextmanager
from fastapi.responses import FileResponse
from .config import ROOT
from fastapi import FastAPI,HTTPException
from .service import get_service,ScoreRequest
@asynccontextmanager
async def lifespan(app):
    # Load models once before marking the hosted service ready.
    if os.getenv('RETENTION_PUBLIC_DEMO') == '1':
        get_service()
    yield

app=FastAPI(lifespan=lifespan,title='Customer Retention Intelligence',version='1.0.0',
    description='Risk scoring, TreeSHAP explanations and human-reviewed policy-grounded plans. No offer execution.')

def service():
    try: return get_service()
    except FileNotFoundError as e: raise HTTPException(503,'Model artifacts missing; run retention.train') from e

@app.get('/',include_in_schema=False)
def root():
    return FileResponse(ROOT/'web'/'index.html',media_type='text/html')

@app.get('/api')
def api_index(): return {'service':'retention-engine','docs':'/docs','health':'/health','demo_queue':'/customers'}

@app.get('/health')
def health():
    s=service()
    return {'status':'ok','models':list(s.bundles),'policy_version':s.agent.playbook.version}

@app.get('/metrics')
def metrics(): return service().metrics

@app.get('/customers')
def queue(model:Literal['tabular','augmented']='tabular'):
    try: return service().queue(model)
    except ValueError as e: raise HTTPException(400,str(e)) from e

@app.get('/customers/{customer_id}')
def customer(customer_id:int):
    case=service().cases.get(customer_id)
    if case is None: raise HTTPException(404,'Unknown demo customer')
    return case

def guard_public_demo(req):
    # The free public website never processes private records or uses paid LLMs.
    # Local/private usage keeps the full API and optional remote model.
    if os.getenv('RETENTION_PUBLIC_DEMO') == '1':
        known = service().cases.get(req.case.customer.id)
        if known is None or req.case != known or req.use_llm or req.allow_remote_extraction:
            raise HTTPException(403,'Public demo accepts only the supplied fictional customer cases without remote LLM calls.')

@app.post('/score')
def score(req:ScoreRequest):
    guard_public_demo(req)
    try: return service().score(req)[0]
    except ValueError as e: raise HTTPException(400,str(e)) from e
    except Exception as e: raise HTTPException(502,'Scoring or authorized extraction failed') from e

@app.post('/retention-plan')
def plan(req:ScoreRequest):
    guard_public_demo(req)
    try:return service().plan(req)
    except ValueError as e:raise HTTPException(400,str(e)) from e
    except Exception as e:raise HTTPException(502,'Plan workflow failed') from e
