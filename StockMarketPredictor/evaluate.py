"""Generate reproducible metrics and per-session predictions, excluding private keys."""
import json,pandas as pd
from data_store import ROOT
from pipeline import analyze,compute,resolve
def run():
    for t in ("AAPL","DEMO"):
        s,cut=resolve(t,None,None);d=analyze(t); b,bt,f,r,img=compute(t,s["dataset"],cut)
        d.pop("chart_image");(ROOT/"artifacts"/f"{t}_snapshot.json").write_text(json.dumps(d,indent=2))
        (ROOT/"artifacts"/f"{t}_metrics.json").write_text(json.dumps({k:v for k,v in bt.items() if k!="predictions"},indent=2))
        pd.DataFrame(bt["predictions"]).to_csv(ROOT/"artifacts"/f"{t}_backtest.csv",index=False)
        print(t,"selected",bt["selected_model"],"held-out MAE",{k:round(v["mae_bps"],2) for k,v in bt["final_fold_metrics"].items()})
if __name__=="__main__":run()
