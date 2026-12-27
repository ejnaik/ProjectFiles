"""One-command local launcher: initialize DB and load the application."""
import os
from pathlib import Path
from dotenv import load_dotenv
ROOT=Path(__file__).resolve().parent
load_dotenv(ROOT/".env",override=False)
from build_demo import seed
from data_store import symbols
if __name__=="__main__":
    if not {"AAPL","DEMO"} <= {s["ticker"] for s in symbols()}:seed()
    import uvicorn
    uvicorn.run("main:app",host=os.getenv("FININTEL_HOST","127.0.0.1"),port=int(os.getenv("FININTEL_PORT","8000")))
