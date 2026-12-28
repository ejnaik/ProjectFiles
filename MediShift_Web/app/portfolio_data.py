"""Explicit synthetic portfolio import and preforecast; never runs on ordinary startup."""
import csv
import hashlib
import json
import logging
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path
from .db import ROOT, POSTGRES, dump, now, uid

DATASETS=ROOT/"datasets"
ARTIFACT=ROOT/"data"/"portfolio_forecast.json"
SHIFTS=("Morning","Evening","Night")
IMPUTED="Synthetic imputed"
ORIGINAL="Uploaded synthetic original"
ROLE_MAP={"Doctor":"Doctor","Nurse":"Nurse","Pharmacist":"Pharmacist","Lab Technician":"Lab Tech"}

def read_portfolio():
    shifts=[]
    for path in sorted(DATASETS.glob("shift_*.csv")):
        with path.open(encoding="utf-8",newline="") as f:
            for r in csv.DictReader(f):
                d=date.fromisoformat(r["date"])
                if (r["shift_type"] not in SHIFTS or r["source"] not in (ORIGINAL,IMPUTED)
                    or int(r["patient_inflow"])<0 or int(r["year"])!=d.year or int(r["month"])!=d.month
                    or r["day_of_week"]!=d.strftime("%A")
                    or r["is_holiday"] not in ("True","False") or r["is_local_event"] not in ("True","False")):
                    raise ValueError("Invalid portfolio shift record")
                shifts.append((int(r["id"]),r["date"],r["shift_type"],int(r["patient_inflow"]),
                               r["weather"],int(r["is_holiday"]=="True"),int(r["is_local_event"]=="True"),r["source"]))
    grouped=defaultdict(list)
    for r in shifts: grouped[r[1]].append(r)
    days=sorted(grouped)
    if not days or len({r[0] for r in shifts})!=len(shifts):
        raise ValueError("Missing or duplicate shift IDs")
    if any((date.fromisoformat(b)-date.fromisoformat(a)).days!=1 for a,b in zip(days,days[1:])):
        raise ValueError("Discontinuous portfolio dates")
    history=[]
    for d in days:
        rows=grouped[d]
        if len(rows)!=3 or {r[2] for r in rows}!=set(SHIFTS) or len({r[4:] for r in rows})!=1:
            raise ValueError("Inconsistent daily shifts")
        history.append({"day":d,"patient_count":sum(r[3] for r in rows),"source":rows[0][-1]})
    with (DATASETS/"staff_portfolio.csv").open(encoding="utf-8",newline="") as f:
        staff=list(csv.DictReader(f))
    if len({r["id"] for r in staff})!=len(staff) or len({r["email"] for r in staff})!=len(staff):
        raise ValueError("Duplicate portfolio staff ID/email")
    return shifts,history,staff

def history_digest(rows):
    return hashlib.sha256(dump(rows).encode()).hexdigest()

def pretrain():
    from .ml import forecast
    _,rows,_=read_portfolio()
    result=forecast(rows)
    result["history_hash"]=history_digest(rows)
    ARTIFACT.parent.mkdir(parents=True,exist_ok=True)
    ARTIFACT.write_text(dump(result),encoding="utf-8")
    selected=next(x for x in result["metrics"] if x["selected"])
    print(f"Pretrained {result['selected_model']} on {len(rows)} daily records; "
          f"selection MAE={selected['mae']}, holdout MAE={result['holdout']['mae']}, "
          f"imputed={result['imputed_days']}, cutoff={result['history_end']}.",flush=True)

def batch(db,query,rows):
    if rows:
        with db.conn.cursor() as cur:
            cur.executemany(query.replace("?","%s"), rows)

def import_portfolio(db):
    logger=logging.getLogger("uvicorn.error")
    shifts,history,staff=read_portfolio()
    marker="portfolio_dataset_20261228_v1"
    if db.one("SELECT key FROM operational_state WHERE key=?",(marker,)):
        return
    # Import only missing observations; do not replace user-entered records.
    # Existing demo user accounts, profiles, rosters and appointments are preserved.
    # Validate a precomputed forecast against the exact history before storing it.
    shift_sql="INSERT INTO shift_observations VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(day,shift) DO NOTHING"
    history_sql="INSERT INTO historical_inflow VALUES (?,?,?) ON CONFLICT(day) DO NOTHING"
    if POSTGRES:
        batch(db,shift_sql,shifts)
        batch(db,history_sql,[(r["day"],r["patient_count"],r["source"]) for r in history])
    else:
        db.conn.executemany(shift_sql,shifts)
        db.conn.executemany(history_sql,[(r["day"],r["patient_count"],r["source"]) for r in history])
    staff_count=0
    for s in staff:
        role=ROLE_MAP[s["role"]]
        # CP-SAT's binary seniority constraint conservatively treats Mid as non-senior.
        level="Senior" if s["seniority"] in ("Senior","HOD") else "Junior"
        active=int(s["status"]=="Registered")
        old=db.one("SELECT id,name,role FROM staff_profiles WHERE employee_id=?",(s["id"],))
        if old:
            if old["name"]!=s["name"] or old["role"]!=role:
                logger.warning("Synthetic staff import skipped an existing employee ID conflict.")
                continue
            sid=old["id"]
        else:
            sid=uid()
            db.execute("INSERT INTO staff_profiles VALUES (?,?,?,?,?,?,?,?,?)",
                       (sid,s["name"],s["id"],role,level,"None","None",5,active))
        db.execute("INSERT INTO staff_source_records VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(source_id) DO NOTHING",
                   (s["id"],sid,s["name"],s["email"],s["role"],s["seniority"],s["status"],float(s["salary"]),float(s["allowances"])))
        staff_count+=1
    db.execute("INSERT INTO operational_state VALUES (?,?)",(marker,now()))
    actor=db.one("SELECT email FROM user_accounts WHERE role='Admin' AND active=1 ORDER BY email LIMIT 1")
    if actor: db.audit(actor["email"],"import_portfolio_dataset",marker)
    actual=db.all("SELECT * FROM historical_inflow ORDER BY day")
    if ARTIFACT.exists():
        from .ml import FORECAST_VERSION
        result=json.loads(ARTIFACT.read_text(encoding="utf-8"))
        if result.get("history_hash")==history_digest(actual) and result.get("forecast_version")==FORECAST_VERSION:
            rid=uid()
            db.execute("INSERT INTO forecast_runs VALUES (?,?,?,?)",(rid,now(),result["history_end"],dump(result)))
            if actor: db.audit(actor["email"],"pretrain_forecast",rid)
            logger.info("Pretrained portfolio forecast stored: %s, %d days, cutoff %s.",result["selected_model"],len(actual),result["history_end"])
        else:
            logger.warning("Pretrained forecast not imported because existing user-entered history differs; retrain from the portal.")
    logger.info("Portfolio dataset imported: %d supplied staff profiles; %d shift records, %d daily rows.",staff_count,len(shifts),len(history))

if __name__=="__main__":
    if len(sys.argv)!=2 or sys.argv[1]!="pretrain": raise SystemExit("Usage: python -m app.portfolio_data pretrain")
    pretrain()
