"""Aggregate full-test cohort scenario sensitivity; no individual allocations exported."""
import argparse, json
from pathlib import Path
from .service import Engine
from .campaign import optimize, SCENARIOS

def run(output):
    s=Engine()
    if s.cohort.scope!="full_historical":
        raise ValueError("Build full historical cohort locally first")
    base=1-s.metrics["full"]["metrics"]["tabular"]["prevalence"]
    results=[]
    for scenario in SCENARIOS:
        for budget in (250,500,1000):
            r=optimize(s.cohort,s.agent,budget,40,scenario,.3,base)
            # Only publish population-level decision statistics, never customer IDs.
            del r["selected"]
            results.append(r)
    Path(output).write_text(json.dumps({"scope":"6,756 historical customers; aggregate simulation, no individual allocations","results":results},indent=2)+"\n")

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--output",required=True);a=p.parse_args();run(a.output)
