"""Create reproducible synthetic extensions of the provided shift series.

Original observations are never changed. Generate only complete missing days after
the end of the input. Weather/holiday/event indicators are simulated, not actual
historical weather or holiday observations.
"""
import argparse, csv, json, math
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
import numpy as np
from sklearn.linear_model import Ridge

SHIFTS=("Morning","Evening","Night")
WEATHER=("Normal","Rain","Extreme Heat")
FIELDS=("id","date","year","month","day_of_week","shift_type","patient_inflow",
        "weather","is_holiday","is_local_event","source")

def seasonal_day(d):
    return (d-date(d.year,1,1)).days * 365.25 / (366 if (date(d.year+1,1,1)-date(d.year,1,1)).days==366 else 365)

def features(d,w,h,e):
    phase=2*math.pi*seasonal_day(d)/365.25
    return [math.sin(k*phase) for k in (1,2,3)]+[math.cos(k*phase) for k in (1,2,3)]+[int(d.weekday()==i) for i in range(1,7)]+[int(w==v) for v in WEATHER[1:]]+[int(h),int(e)]

def extend(rows, cutoff, seed=20261229):
    groups=defaultdict(dict)
    for r in rows:
        d=date.fromisoformat(r["date"])
        if r["shift_type"] in groups[d]: raise ValueError("Duplicate shift")
        groups[d][r["shift_type"]]=r
    days=sorted(groups)
    if not days or any((b-a).days!=1 for a,b in zip(days,days[1:])) or any(set(groups[d])!=set(SHIFTS) for d in days):
        raise ValueError("Expected uninterrupted daily three-shift history")
    if cutoff < days[-1]: raise ValueError("Cutoff precedes latest observation")
    Y=np.array([[groups[d][k]["patient_inflow"] for k in SHIFTS] for d in days], dtype=float)
    meta=[groups[d]["Morning"] for d in days]
    X=np.array([features(d,r["weather"],r["is_holiday"],r["is_local_event"]) for d,r in zip(days,meta)])
    model=Ridge(alpha=2.0).fit(X,np.log1p(Y))
    residuals=np.log1p(Y)-model.predict(X)
    rng=np.random.default_rng(seed)
    season=np.array([seasonal_day(d) for d in days])
    dayoff=np.array([d.weekday() for d in days])
    records=[{**r,"source":"Uploaded synthetic original"} for r in rows]
    next_id=max(r["id"] for r in rows)+1
    lo=np.floor(Y.min(axis=0)*.9).astype(int)
    hi=np.ceil(Y.max(axis=0)*1.1).astype(int)
    for i in range(1,(cutoff-days[-1]).days+1):
        d=days[-1]+timedelta(days=i)
        delta=np.abs(season-seasonal_day(d)); delta=np.minimum(delta,365.25-delta)
        # Bootstrap joint daily conditions from nearby calendar days and matching weekday.
        pool=np.flatnonzero((delta<=28)&(dayoff==d.weekday()))
        donor=int(rng.choice(pool))
        m=meta[donor]
        w,h,e=m["weather"],bool(m["is_holiday"]),bool(m["is_local_event"])
        # Reuse a correlated residual vector from a comparable historical season.
        # A small independent jitter avoids merely copying historic daily vectors.
        candidates=np.flatnonzero(delta<=35)
        residual=residuals[int(rng.choice(candidates))]
        jitter=rng.normal(0,.018,3)
        pred=np.clip(np.rint(np.expm1(model.predict([features(d,w,h,e)])[0]+residual+jitter)),lo,hi).astype(int)
        for shift,count in zip(SHIFTS,pred):
            records.append({"id":next_id,"date":d.isoformat(),"year":d.year,"month":d.month,
                "day_of_week":d.strftime("%A"),"shift_type":shift,"patient_inflow":int(count),
                "weather":w,"is_holiday":h,"is_local_event":e,"source":"Synthetic imputed"})
            next_id+=1
    return records

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--shifts",type=Path,required=True)
    parser.add_argument("--staff",type=Path,required=True)
    parser.add_argument("--through",type=date.fromisoformat,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    rows=extend(json.loads(args.shifts.read_text()),args.through)
    staff=json.loads(args.staff.read_text())
    args.out.mkdir(parents=True,exist_ok=True)
    for y in sorted({r["year"] for r in rows}):
        with (args.out/f"shift_{y}.csv").open("w",newline="",encoding="utf-8") as f:
            writer=csv.DictWriter(f,fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(r for r in rows if r["year"]==y)
    with (args.out/"staff_portfolio.csv").open("w",newline="",encoding="utf-8") as f:
        writer=csv.DictWriter(f,fieldnames=("id","name","email","role","seniority","status","salary","allowances"))
        writer.writeheader();writer.writerows(staff)
    print(f"{len(rows)} shift records, {len(staff)} staff records.")
if __name__=="__main__":main()
