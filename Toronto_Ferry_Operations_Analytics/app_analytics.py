"""Lightweight, deterministic analysis helpers for the public Streamlit dashboard.
The full pipeline trains offline; the app reads committed outputs and solves only
small, user-configured MILPs on demand. Nothing is uploaded or persisted.
"""
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp

ROOT = Path(__file__).resolve().parent
BI = ROOT / "outputs" / "bi"
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
SEASONS = ["Winter", "Spring", "Summer", "Autumn"]

def read_intervals():
    paths = sorted((ROOT / "data" / "raw").glob("*.csv.gz"))
    if not paths:
        raise FileNotFoundError("Bundled raw snapshot is unavailable.")
    frames = [pd.read_csv(p, usecols=["Timestamp","Sales Count","Redemption Count"],
              dtype={"Sales Count":"int32","Redemption Count":"int32"}) for p in paths]
    d = pd.concat(frames, ignore_index=True).rename(columns={"Timestamp":"timestamp","Sales Count":"sales","Redemption Count":"redemptions"})
    d["timestamp"] = pd.to_datetime(d["timestamp"], errors="raise")
    if d["timestamp"].duplicated().any() or (d[["sales","redemptions"]]<0).any().any():
        raise ValueError("Unexpected duplicate timestamp or negative ticket count in snapshot.")
    d["date"] = d["timestamp"].dt.normalize()
    d["weekday"] = d["timestamp"].dt.dayofweek.astype("int8")
    d["hour"] = d["timestamp"].dt.hour.astype("int8")
    d["quarter"] = (d["hour"]*4+d["timestamp"].dt.minute//15).astype("int8")
    return d

def read_daily():
    d = pd.read_csv(BI / "daily.csv", parse_dates=["date"])
    for c in ["observed","eligible","weekend","low_coverage"]:
        if d[c].dtype != bool:
            d[c]=d[c].astype(str).str.lower().eq("true")
    d["weekday_name"] = d["weekday"].map(dict(enumerate(WEEKDAYS)))
    d["month_name"] = d["month"].map(dict(enumerate(MONTHS,1)))
    return d

def filter_daily(d, start, end, seasons, types):
    a = d["date"].between(pd.Timestamp(start), pd.Timestamp(end))
    a &= d["season"].isin(seasons)
    if types == "Weekdays": a &= ~d["weekend"]
    elif types == "Weekends": a &= d["weekend"]
    return d.loc[a].copy()

def match_intervals(raw, days):
    return raw.loc[raw["date"].isin(days["date"])]

def compute_kpis(d):
    e = d.loc[d["eligible"]]
    return {
        "sales": d["sales"].sum(min_count=1),
        "redemptions": d["redemptions"].sum(min_count=1),
        "observed_days": int(d["observed"].sum()),
        "eligible_days": len(e),
        "mean_eligible": e["redemptions"].mean(),
        "peak": d["redemptions"].max(),
        "observed_buckets": int(d["observed_buckets"].sum()),
    }

def error_metrics(actual,pred):
    y, p = np.asarray(actual,dtype=float), np.asarray(pred,dtype=float)
    valid = np.isfinite(y)&np.isfinite(p)
    y,p = y[valid],p[valid]
    if not len(y): return dict(mae=np.nan,rmse=np.nan,wape=np.nan,bias=np.nan,days=0)
    error = p-y
    denom = y.sum()
    return dict(mae=float(np.abs(error).mean()), rmse=float(np.sqrt(np.mean(error**2))),
                wape=float(np.abs(error).sum()/denom*100) if denom else np.nan,
                bias=float(error.sum()/denom*100) if denom else np.nan, days=len(y))

def solve_scenario(profile, total, seats, max_trips, budget, trip_cost=1., shortage_cost=.02):
    """24 independent hourly windows; no waiting/backlog or actual vessel schedule."""
    profile = np.asarray(profile,dtype=float)
    if profile.shape != (24,) or not np.isfinite(profile).all() or (profile<0).any() or profile.sum()<=0:
        raise ValueError("The demand shape must contain 24 nonnegative hourly shares with a positive total.")
    if total<0 or seats<=0 or max_trips<0 or budget<0 or trip_cost<0 or shortage_cost<=0:
        raise ValueError("Invalid dispatch or cost constraints.")
    demand=profile/profile.sum()*total
    n=24
    a=np.hstack([np.eye(n)*seats,np.eye(n)])
    b=np.r_[np.ones(n),np.zeros(n)][None,:]
    opt=milp(np.r_[np.full(n,trip_cost),np.full(n,shortage_cost)], integrality=np.r_[np.ones(n),np.zeros(n)],
             bounds=Bounds(np.zeros(2*n),np.r_[np.full(n,max_trips),np.full(n,np.inf)]),
             constraints=[LinearConstraint(a,demand,np.inf),LinearConstraint(b,-np.inf,budget)],
             options={"time_limit":10.0})
    if not opt.success: raise RuntimeError(f"Solver did not reach an optimal solution: {opt.message}")
    trips=np.rint(opt.x[:n]).astype(int)
    capacity=seats*trips
    short=np.maximum(0,demand-capacity)
    served=demand-short
    plan=pd.DataFrame({"hour":np.arange(24),"demand":demand,"dispatches":trips,
                       "capacity":capacity,"uncovered_demand":short})
    return plan, dict(demand=float(demand.sum()),dispatches=int(trips.sum()),capacity=int(capacity.sum()),
        uncovered=float(short.sum()),coverage=float(served.sum()/total*100) if total else np.nan,
        loading=float(served.sum()/capacity.sum()*100) if capacity.sum() else np.nan,
        objective=float(trips.sum()*trip_cost+short.sum()*shortage_cost))
