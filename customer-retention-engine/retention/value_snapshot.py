"""Independent 180-day RFM portfolio snapshot; exports aggregate simulation only.
No scoring with the first-purchase 30-day model on this different population.
No use of orders, deliveries, reviews or purchases after the fixed cutoff.
"""
import argparse,json
from collections import Counter
from pathlib import Path
import numpy as np
import pandas as pd
from .snapshots import load
from .campaign import optimize,candidates,SCENARIOS
from .agent import RetentionAgent

CUTOFF=pd.Timestamp("2018-05-01")
LOOKBACK=180

class Portfolio:
    scope="rfm_180day"
    def __init__(self,rows):self.rows=rows;self.count=len(rows)
    def evidence_cases(self):
        return [c for c in self.rows if c["late_delivered"] or c["overdue_open"] or (c["review_score"] is not None and c["review_score"]<=2)]

def build(raw):
    orders=load(raw,"orders")
    ids=load(raw,"customers",usecols=["customer_id","customer_unique_id"])
    orders=orders.merge(ids,on="customer_id",validate="many_to_one")
    for col in ["order_purchase_timestamp","order_delivered_customer_date","order_estimated_delivery_date"]:
        orders[col]=pd.to_datetime(orders[col],errors="coerce")
    h=orders[orders.order_purchase_timestamp.between(CUTOFF-pd.Timedelta(days=LOOKBACK),CUTOFF,inclusive="left")].copy()
    known=h.order_delivered_customer_date.notna()&(h.order_delivered_customer_date<CUTOFF)
    h["late"]=(known&(h.order_delivered_customer_date>h.order_estimated_delivery_date)).astype(int)
    h["overdue"]=(~known&(h.order_estimated_delivery_date<CUTOFF)).astype(int)
    h["recency"]=(CUTOFF-h.order_purchase_timestamp).dt.total_seconds()/86400
    p=load(raw,"order_payments").groupby("order_id").payment_value.sum()
    h["payment"]=h.order_id.map(p).fillna(0)
    customer=h.groupby("customer_unique_id").agg(orders=("order_id","nunique"),total_payment=("payment","sum"),
            recency_days=("recency","min"),late_delivered=("late","sum"),overdue_open=("overdue","sum"))
    rev=load(raw,"order_reviews")
    rev["answer"]=pd.to_datetime(rev.review_answer_timestamp,errors="coerce")
    rv=h[["order_id","customer_unique_id","order_purchase_timestamp"]].merge(rev,on="order_id")
    rv=rv[(rv.answer<CUTOFF)&(rv.answer>=rv.order_purchase_timestamp)]
    scores=rv.groupby("customer_unique_id").review_score.min()
    customer["review_score"]=scores
    rows=[]
    for n,(_,c) in enumerate(customer.iterrows(),1):
        rows.append({"id":f"RFM-{n:05d}","orders":int(c.orders),"total_payment":float(c.total_payment),
                     "recency_days":float(c.recency_days),"lookback_days":LOOKBACK,"recent_threshold_days":30,
                     "review_score":float(c.review_score) if pd.notna(c.review_score) else None,
                     "review_issue":None,"late_delivered":int(c.late_delivered),"overdue_open":int(c.overdue_open),
                     "contact_consent":"unknown"})
    return Portfolio(rows)

def run(raw,out):
    portfolio=build(raw);agent=RetentionAgent(Path(__file__).resolve().parents[1]/"policies"/"playbook.json")
    # This population is not a matched 30-day holdout; no first-purchase risk score applied.
    options=candidates(portfolio,agent,"base",.3)
    eligible=[x for x in options if x["action"]=="standard_review"]
    profile={"population":portfolio.count,"frequent_customers":sum(c["orders"]>=2 for c in portfolio.rows),
             "recent_customers":sum(c["recency_days"]<=30 for c in portfolio.rows),"policy_eligible":len(eligible),
             "eligible_frequent":sum(x["frequency"]>=2 for x in eligible),"eligible_recent":sum(x["recent"] for x in eligible)}
    # Budget illustration for a different, substantially larger portfolio. No trial sizing
    # is inferred from this snapshot; remove the first-purchase cohort experiment design.
    results=[]
    for scenario in SCENARIOS:
        for budget in (250,500,1000):
            for focus in ("all","active_or_frequent","active_and_frequent"):
                r=optimize(portfolio,agent,budget,40,scenario,.3,.009029011249259922,.2,focus)
                del r["selected"];del r["experiment_design"];results.append(r)
    payload={"scope":"Fixed 180-day pre-cutoff portfolio; aggregate RFM, no individual allocations or 30-day model scores",
             "cutoff":str(CUTOFF.date()),"lookback_days":LOOKBACK,"profile":profile,"results":results,
             "note":"Recency-only standard-review baseline uses most recent customers first without ROI screening. Value-aware MILP maximizes simulated net margin and enforces 20% per-action ROI. No future data or causal treatment estimates."}
    Path(out).write_text(json.dumps(payload,indent=2)+"\n")
    print(profile);print(json.dumps({k:next(r for r in results if r["scenario"]=="base" and r["budget_brl"]==500 and r["focus"]=="active_or_frequent")[k] for k in ["eligible_customers","roi_eligible_customers","below_roi_floor_customers","risk_only","greedy","optimized"]},indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--raw",required=True);p.add_argument("--output",required=True);a=p.parse_args();run(a.raw,a.output)
