"""Measure local machine workflow latency (NOT human handling-time reduction)."""
import argparse
import json
import time
from pathlib import Path
import numpy as np
from .service import get_service,ScoreRequest

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=Path('artifacts/local/benchmark.json'))
    p.add_argument('--repeats',type=int,default=3)
    a=p.parse_args(); s=get_service()
    total=[]; workflow=[]
    # Warm model, explainer and policy index before timing.
    for case in s.cases.values(): s.plan(ScoreRequest(case=case))
    for _ in range(a.repeats):
        for case in s.cases.values():
            start=time.perf_counter()
            result=s.plan(ScoreRequest(case=case))
            total.append((time.perf_counter()-start)*1000)
            workflow.append(result['plan']['workflow_ms'])
    def stats(x):return {'median_ms':round(float(np.median(x)),2),'p90_ms':round(float(np.quantile(x,.9)),2)}
    report={'calls':len(total),'unique_fictional_cases':len(s.cases),'mode':'local template, warm process, CPU, no network',
            'end_to_end_score_shap_plan':stats(total),'agent_only':stats(workflow),
            'manual_triage_reduction_measured':False}
    a.out.parent.mkdir(parents=True,exist_ok=True); a.out.write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))
if __name__=='__main__':main()
