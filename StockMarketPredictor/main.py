"""FinIntel AI: maintained-compatible FastAPI interface and browser dashboard."""
from pathlib import Path
from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parent/".env",override=False)
import os,json
from typing import Literal
from fastapi import FastAPI,HTTPException,UploadFile,File,Header
from fastapi.responses import FileResponse,StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,Field
import io,base64
from data_store import ROOT,symbols
from pipeline import analyze,compute,resolve
from chat_agent import chat_events,llm_configured,topic_metrics
from nlp_router import classify
from research_agent import research_events
import research_uploads as uploads
from research_sources import provider_status
from market_forecast import market_analysis
app=FastAPI(title="FinIntel AI",version="4.1.0",description="Multi-source financial intelligence, private document research and quantitative analytics.")
app.mount("/static",StaticFiles(directory=ROOT/"web"),name="static")
class Request(BaseModel):
    ticker:str=Field(min_length=1,max_length=20)
    dataset:str|None=None
    as_of:str|None=None
    query:str=Field(default="earnings growth risk outlook",min_length=1,max_length=500)
@app.get("/forecasts")
def index(): return FileResponse(ROOT/"web"/"index.html")
@app.get("/health")
def health(): return {"status":"ok","project":"FinIntel AI","version":"4.1.0","datasets":len(symbols()),"llm_configured":llm_configured(),"topic_model_trained":(ROOT/"artifacts"/"topic_model.joblib").exists()}
@app.get("/symbols")
def available(): return symbols()
@app.post("/predict")
def predict(req:Request):
    try: return analyze(req.ticker,req.dataset,req.as_of,req.query)
    except ValueError as e: raise HTTPException(400,str(e))
class MarketForecastRequest(BaseModel):
    ticker:str=Field(min_length=1,max_length=18)
    years:Literal[1,3,5]=3
    as_of:str|None=Field(default=None,max_length=40)

@app.post("/market/forecast")
def predict_market(req:MarketForecastRequest):
    try: return market_analysis(req.ticker,req.years,req.as_of)
    except ValueError as e: raise HTTPException(400,str(e))

@app.get("/chart/{ticker}")
def get_chart(ticker:str,dataset:str|None=None,as_of:str|None=None):
    try:
        s,cutoff=resolve(ticker,dataset,as_of); result=compute(s["ticker"],s["dataset"],cutoff)
        return StreamingResponse(io.BytesIO(base64.b64decode(result[4])),media_type="image/png")
    except ValueError as e: raise HTTPException(400,str(e))
@app.get("/backtest/{ticker}")
def get_backtest(ticker:str,dataset:str|None=None,as_of:str|None=None):
    try:
        s,cutoff=resolve(ticker,dataset,as_of); return compute(s["ticker"],s["dataset"],cutoff)[1]
    except ValueError as e: raise HTTPException(400,str(e))

class ChatMessage(BaseModel):
    role:Literal["user","assistant"]
    content:str=Field(min_length=1,max_length=3000)
class ChatRequest(BaseModel):
    ticker:str=Field(min_length=1,max_length=20)
    dataset:str|None=None
    as_of:str|None=None
    message:str=Field(min_length=1,max_length=3000)
    history:list[ChatMessage]=Field(default_factory=list,max_length=8)
    headline:str|None=Field(default=None,max_length=3000)
    research_mode:Literal["dataset","multi"]="dataset"
    workspace_token:str|None=Field(default=None,max_length=48)
    upload_ids:list[str]=Field(default_factory=list,max_length=12)
    allow_upload_llm:bool=False
    external_enabled:bool=True
class TextRequest(BaseModel):
    text:str=Field(min_length=1,max_length=3000)
@app.get("/")
@app.get("/chat")
def chat_page():
    return FileResponse(ROOT/"web"/"chat.html")
@app.get("/nlp/metrics")
def metrics():
    return topic_metrics()
@app.post("/nlp/classify")
def text_classification(req:TextRequest):
    return classify(req.text)
@app.post("/chat/stream")
def stream_chat(req:ChatRequest):
    def events():
        history=[x.model_dump() for x in req.history]
        if req.research_mode=="multi" or req.upload_ids:
            stream=research_events(req.ticker,req.dataset,req.as_of,req.message,history,req.headline,
                                   req.workspace_token,req.upload_ids,req.allow_upload_llm,req.external_enabled)
        else:
            stream=chat_events(req.ticker,req.dataset,req.as_of,req.message,history,req.headline)
        for event in stream:
            yield json.dumps(event,ensure_ascii=False)+"\n"
    return StreamingResponse(events(),media_type="application/x-ndjson",headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})

@app.get("/research/providers")
def providers(): return provider_status()

@app.post("/research/workspaces")
def create_research_workspace(): return {"token":uploads.new_workspace()}

@app.get("/research/files")
def research_files(x_research_workspace:str=Header()):
    try: return uploads.list_files(x_research_workspace)
    except ValueError as e: raise HTTPException(400,str(e))

@app.post("/research/files",status_code=201)
def upload_file(file:UploadFile=File(...),x_research_workspace:str=Header()):
    try:
        raw=file.file.read(uploads.MAX_BYTES+1)
        if len(raw)>uploads.MAX_BYTES: raise ValueError("File exceeds 15 MB.")
        return uploads.add_file(x_research_workspace,file.filename or "upload",raw)
    except ValueError as e: raise HTTPException(400,str(e))
    except Exception: raise HTTPException(400,"Unable to parse the file. Check format, encryption and size limits.")
    finally: file.file.close()

@app.delete("/research/files/{file_id}")
def delete_research_file(file_id:str,x_research_workspace:str=Header()):
    try: uploads.remove_file(x_research_workspace,file_id);return {"deleted":True}
    except ValueError as e: raise HTTPException(400,str(e))

class UploadAnalysis(BaseModel):
    upload_ids:list[str]=Field(max_length=12)
    table_id:str=Field(max_length=24)
    operation:Literal["profile","count","sum","mean","median","min","max","correlation","regression","preview"]="profile"
    column:str=Field(default="",max_length=100)
    group_by:str=Field(default="",max_length=100)
    other:str=Field(default="",max_length=100)
    limit:int=Field(default=12,ge=1,le=30)
@app.post("/research/table")
def analyze_research_table(req:UploadAnalysis,x_research_workspace:str=Header()):
    try:
        allowed={f["id"] for f in uploads.selected_files(x_research_workspace,req.upload_ids)}
        if req.operation=="profile": return uploads.table_profile(x_research_workspace,allowed,req.table_id)
        return uploads.table_query(x_research_workspace,allowed,req.table_id,req.operation,req.column,req.group_by,req.other,req.limit)
    except ValueError as e: raise HTTPException(400,str(e))
