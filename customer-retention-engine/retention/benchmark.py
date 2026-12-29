"""Measure actual local CPU inference latency; not a manual triage time study."""
import json,time,statistics
from pathlib import Path
from .service import get_service
import numpy as np
def run():
    e=get_service();ids=list(e.cases);times=[];agent=[]
    for _ in range(3):
        for i in ids:
            t=time.perf_counter();r=e.score(i,"full_tabular");s=time.perf_counter();e.agent.plan(e.case(i),r);z=time.perf_counter()
            times.append((z-t)*1000);agent.append((z-s)*1000)
    return {"calls":len(times),"median_ms":statistics.median(times),"p90_ms":float(np.quantile(times,.9)),
      "agent_median_ms":statistics.median(agent),"boundary":"Local warm CPU score + native TreeSHAP + deterministic LangChain/FAISS plan; no live LLM generation or analyst time savings."}
if __name__=="__main__":
    print(json.dumps(run(),indent=2))
