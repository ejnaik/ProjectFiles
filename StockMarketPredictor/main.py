"""FinIntel AI: maintained-compatible FastAPI interface and browser dashboard."""
from pathlib import Path
from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parent/".env",override=False)
import os,json
from typing import Literal
from fastapi import FastAPI,HTTPException
from fastapi.responses import FileResponse,StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,Field
import io,base64
from data_store import ROOT,symbols
from pipeline import analyze,compute,resolve
from chat_agent import chat_events,llm_configured,topic_metrics
from nlp_router import classify
app=FastAPI(title="FinIntel AI",version="3.0.0",description="Point-in-time financial intelligence and risk monitoring research workbench.")
app.mount("/static",StaticFiles(directory=ROOT/"web"),name="static")
class Request(BaseModel):
    ticker:str=Field(min_length=1,max_length=20)
    dataset:str|None=None
    as_of:str|None=None
    query:str=Field(default="earnings growth risk outlook",min_length=1,max_length=500)
@app.get("/")
def index(): return FileResponse(ROOT/"web"/"index.html")
@app.get("/health")
def health(): return {"status":"ok","project":"FinIntel AI","version":"3.0.0","datasets":len(symbols()),"llm_configured":llm_configured(),"topic_model_trained":(ROOT/"artifacts"/"topic_model.joblib").exists()}
@app.get("/symbols")
def available(): return symbols()
@app.post("/predict")
def predict(req:Request):
    try: return analyze(req.ticker,req.dataset,req.as_of,req.query)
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
class TextRequest(BaseModel):
    text:str=Field(min_length=1,max_length=3000)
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
        for event in chat_events(req.ticker,req.dataset,req.as_of,req.message,history,req.headline):
            yield json.dumps(event,ensure_ascii=False)+"\n"
    return StreamingResponse(events(),media_type="application/x-ndjson",headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})
