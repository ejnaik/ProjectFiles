"""Start the synthetic demo in a browser; no cloud account needed."""
import os
os.environ.setdefault("MEDISHIFT_DEMO","1")
for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(key, "1")
import uvicorn
if __name__=="__main__":
    uvicorn.run("app.main:app",host="127.0.0.1",port=8000)
