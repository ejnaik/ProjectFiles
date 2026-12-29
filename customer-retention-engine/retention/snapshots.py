"""Construct causal customer snapshots from the official Olist CSV files.

Order-specific customer_id is NOT a person identifier. We link through
customer_unique_id, use the first purchase + 30 days as prediction cutoff,
and never use review answers or delivery events occurring after it.
"""
from pathlib import Path
import argparse, json, hashlib
import numpy as np
import pandas as pd

SPLITS = {"train": ("2016-10-01", "2017-10-01"),
          "validation": ("2018-01-01", "2018-02-01"),
          "test": ("2018-05-02", "2018-06-01")}
OBS_END = pd.Timestamp("2018-08-31 23:59:59")
HORIZON = 90
BASE = [
 "orders_30d","days_since_last_order","total_payment","mean_payment","max_payment",
 "items","distinct_products","distinct_sellers","distinct_categories","total_price",
 "total_freight","freight_share","max_installments","delivered_orders","pending_orders",
 "mean_delivery_days","late_delivered_orders","overdue_open_orders","mean_delay_days",
 "review_count","mean_review_score","min_review_score","low_review_count","has_review_text",
 "days_since_review","payment_count","first_purchase_weekday","first_purchase_hour"
]

def load(raw, name, **kwargs):
    return pd.read_csv(Path(raw)/f"olist_{name}_dataset.csv", **kwargs)

def build(raw, out, splits=None):
    # Optional research splits keep the production 90-day snapshot pipeline unchanged.
    splits = SPLITS if splits is None else splits
    raw, out = Path(raw), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    customers=load(raw,"customers",usecols=["customer_id","customer_unique_id"])
    orders=load(raw,"orders")
    dt=["order_purchase_timestamp","order_delivered_customer_date","order_estimated_delivery_date"]
    for col in dt: orders[col]=pd.to_datetime(orders[col],errors="coerce")
    orders=orders.merge(customers,on="customer_id",validate="many_to_one")
    orders=orders.dropna(subset=["order_purchase_timestamp","customer_unique_id"])
    first=orders.groupby("customer_unique_id").order_purchase_timestamp.min().rename("first_purchase")
    cohort=first.to_frame()
    cohort["cutoff"]=cohort.first_purchase+pd.Timedelta(days=30)
    cohort["label_end"]=cohort.cutoff+pd.Timedelta(days=HORIZON)
    cohort["split"]=""
    for k,(lo,hi) in splits.items(): cohort.loc[cohort.cutoff.between(lo,hi,inclusive="left"),"split"]=k
    cohort=cohort[(cohort.split!="") & (cohort.label_end<=OBS_END)].copy()
    # Keep all placed orders as purchase events, regardless of final status.
    # An eventual cancellation is not an observable pre-cutoff feature.
    joined=orders.merge(cohort[["cutoff","label_end"]],left_on="customer_unique_id",right_index=True)
    future=joined[(joined.order_purchase_timestamp>joined.cutoff)&(joined.order_purchase_timestamp<=joined.label_end)]
    cohort["repeat_order_90d"]=cohort.index.isin(future.customer_unique_id).astype("int8")
    cohort["inactive_90d"]=1-cohort.repeat_order_90d
    hist=joined[joined.order_purchase_timestamp<=joined.cutoff].copy()
    # All delivery fields are gated on when delivery actually occurred.
    known=hist.order_delivered_customer_date.notna() & (hist.order_delivered_customer_date<=hist.cutoff)
    hist["delivered"]=known.astype(int)
    hist["pending"]=(~known).astype(int)
    hist["delivery_days"]=(hist.order_delivered_customer_date-hist.order_purchase_timestamp).dt.total_seconds().div(86400).where(known)
    delay=(hist.order_delivered_customer_date-hist.order_estimated_delivery_date).dt.total_seconds().div(86400)
    hist["delay_days"]=delay.where(known)
    hist["late_delivered"]=(known & (delay>0)).astype(int)
    hist["overdue_open"]=(~known & (hist.order_estimated_delivery_date<hist.cutoff)).astype(int)
    hist["recency_days"]=(hist.cutoff-hist.order_purchase_timestamp).dt.total_seconds()/86400
    h=hist.groupby("customer_unique_id").agg(orders_30d=("order_id","nunique"),
        days_since_last_order=("recency_days","min"),delivered_orders=("delivered","sum"),
        pending_orders=("pending","sum"),mean_delivery_days=("delivery_days","mean"),
        late_delivered_orders=("late_delivered","sum"),overdue_open_orders=("overdue_open","sum"),
        mean_delay_days=("delay_days","mean"))
    pay=load(raw,"order_payments")
    pay_order=pay.groupby("order_id").agg(payment=("payment_value","sum"),
        max_installments=("payment_installments","max"),payment_count=("payment_sequential","count"))
    hp=hist[["order_id","customer_unique_id"]].merge(pay_order,left_on="order_id",right_index=True,how="left")
    p=hp.groupby("customer_unique_id").agg(total_payment=("payment","sum"),
        mean_payment=("payment","mean"),max_payment=("payment","max"),
        max_installments=("max_installments","max"),payment_count=("payment_count","sum"))
    items=load(raw,"order_items")
    prod=load(raw,"products",usecols=["product_id","product_category_name"])
    hi=hist[["order_id","customer_unique_id"]].merge(items,on="order_id",how="left").merge(prod,on="product_id",how="left")
    i=hi.groupby("customer_unique_id").agg(items=("order_item_id","count"),
        distinct_products=("product_id","nunique"),distinct_sellers=("seller_id","nunique"),
        distinct_categories=("product_category_name","nunique"),total_price=("price","sum"),total_freight=("freight_value","sum"))
    i["freight_share"]=i.total_freight/(i.total_freight+i.total_price).replace(0,np.nan)
    reviews=load(raw,"order_reviews")
    reviews["answer_time"]=pd.to_datetime(reviews.review_answer_timestamp,errors="coerce")
    reviews["review_text"]=(reviews.review_comment_title.fillna("")+" "+reviews.review_comment_message.fillna("")).str.strip()
    reviews["has_text"]=reviews.review_text.str.len().gt(0)
    hr=hist[["order_id","customer_unique_id","cutoff","order_purchase_timestamp"]].merge(reviews,on="order_id")
    hr=hr[(hr.answer_time>=hr.order_purchase_timestamp)&(hr.answer_time<=hr.cutoff)].copy()
    hr["low"]=(hr.review_score<=2).astype(int)
    hr["days_since_review"]=(hr.cutoff-hr.answer_time).dt.total_seconds()/86400
    r=hr.groupby("customer_unique_id").agg(review_count=("review_id","count"),mean_review_score=("review_score","mean"),
        min_review_score=("review_score","min"),low_review_count=("low","sum"),
        has_review_text=("has_text","max"),days_since_review=("days_since_review","min"))
    latest=hr[hr.has_text].sort_values(["answer_time","review_id"]).drop_duplicates("customer_unique_id",keep="last").set_index("customer_unique_id")
    result=cohort.join(h).join(p).join(i).join(r).join(latest[["review_text"]])
    for c in ["review_count","has_review_text","low_review_count"]: result[c]=result[c].fillna(0).astype(int)
    result["review_text"]=result.review_text.fillna("")
    result["first_purchase_weekday"]=result.first_purchase.dt.weekday
    result["first_purchase_hour"]=result.first_purchase.dt.hour
    result.reset_index().to_parquet(out/"snapshots.parquet",index=False)
    metrics={"source":"Olist Brazilian E-Commerce / Kaggle v2","observation_end":str(OBS_END),
      "source_counts":{"orders":len(orders),"unique_customers":int(first.size),"reviews":len(reviews),
        "written_reviews":int(reviews.has_text.sum()),"review_messages":int(reviews.review_comment_message.notna().sum())},
      "splits":{},"features":BASE,
      "raw_sha256":{f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(raw.glob("*.csv")) if "geolocation" not in f.name}}
    for k,(lo,hi) in splits.items():
        g=result[result.split==k]
        metrics["splits"][k]={"start":lo,"end_exclusive":hi,"n":len(g),"inactive":int(g.inactive_90d.sum()),
           "repeat":int(g.repeat_order_90d.sum()),"written":int(g.has_review_text.sum()),
           "repeat_rate":float(g.repeat_order_90d.mean()),"last_label_end":str(g.label_end.max())}
    assert result.index.is_unique and len(result)==sum(s["n"] for s in metrics["splits"].values())
    for left,right in zip(list(splits),list(splits)[1:]):
        assert result.loc[result.split==left,"label_end"].max() < result.loc[result.split==right,"cutoff"].min()
    (out/"cohort.json").write_text(json.dumps(metrics,indent=2))
    print(json.dumps(metrics["splits"],indent=2));return result

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--raw",required=True);p.add_argument("--out",default="artifacts/local")
    a=p.parse_args();build(a.raw,a.out)
