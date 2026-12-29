"""Portable, private model-feature source and no-database demo fallback.

Only the 12 already-published examples are eligible for remote deployment.
The former SQLite archive is supported solely as a local import format.
"""
import gzip,hashlib,json,sqlite3
import os
from pathlib import Path
import numpy as np

def featured_records(folder):
    for c in json.loads((folder/"cases.json").read_text()):
        yield c

def has_evidence(c):
    return bool(c["late_delivered"] or c["overdue_open"] or
        (c["review_score"] is not None and c["review_score"]<=2) or
        c["review_issue"] in ("delivery","quality","wrong_or_missing_item","service_or_refund","other_negative"))

def record_summary(c):
    m=c["models"]["full_tabular"]
    return {k:v for k,v in c.items() if k!="models"}|{"available_models":list(c["models"]),"risk_percentile":m["risk_percentile"]}

def load_records(folder,allow_full=True):
    """Verify local feature archive integrity and preserve original 12 feature sets."""
    folder=Path(folder);featured={c["id"]:c for c in featured_records(folder)}
    if not allow_full:return "featured_only",list(featured.values())
    archive=folder/"cohort.local.json.gz.private"
    if archive.exists():
        compressed=archive.read_bytes()
        manifest=json.loads((folder/"cohort.local.manifest.json").read_text())
        if hashlib.sha256(compressed).hexdigest()!=manifest["sha256"]:raise ValueError("Local feature archive checksum mismatch")
        rows=json.loads(gzip.decompress(compressed))
        if len(rows)!=manifest["count"]:raise ValueError("Local feature archive count mismatch")
        return "full_historical",[featured.get(x["id"],x) for x in rows]
    # Transitional import: older workspaces have the private compressed SQLite
    # export. The deploy never loads SQLite data or uses SQLite as a database.
    parts=sorted(folder.glob("cohort.sqlite.gz.part*"))
    if not parts:return "featured_only",list(featured.values())
    manifest=json.loads((folder/"cohort_manifest.json").read_text())
    compressed=b"".join(p.read_bytes() for p in parts)
    if len(parts)!=manifest["parts"] or hashlib.sha256(compressed).hexdigest()!=manifest["sha256"]:raise ValueError("Invalid legacy cohort archive")
    with sqlite3.connect(":memory:") as conn:
        conn.deserialize(gzip.decompress(compressed))
        raw=conn.execute("SELECT summary,risk,vector FROM cases ORDER BY length(id),id").fetchall()
    rows=[]
    for summary,risk,vector in raw:
        c=json.loads(summary);v=np.frombuffer(vector,dtype="<f4")
        if len(v)!=manifest["feature_count"]:raise ValueError("Invalid legacy feature vector")
        pct=c.pop("risk_percentile");c.pop("available_models",None)
        c["models"]={"full_tabular":{"vector":[float(x) if np.isfinite(x) else None for x in v],"expected_inactivity":risk,"risk_percentile":pct}}
        rows.append(featured.get(c["id"],c))
    if len(rows)!=manifest["count"]:raise ValueError("Legacy archive count mismatch")
    return "full_historical",rows

class Cohort:
    backend="memory"
    persistent=False
    def __init__(self,folder,allow_full=True):
        self.scope,rows=load_records(folder,allow_full)
        self.rows={c["id"]:c for c in rows};self.count=len(self.rows)

    def get(self,id):return self.rows[id]

    def page(self,search="",offset=0,limit=20,evidence=False,sort="risk"):
        keys={"risk":lambda c:(-c["models"]["full_tabular"]["expected_inactivity"],c["id"]),
              "low_risk":lambda c:(c["models"]["full_tabular"]["expected_inactivity"],c["id"]),
              "id":lambda c:(len(c["id"]),c["id"])}
        rows=sorted((c for c in self.rows.values() if search.upper() in c["id"] and (not evidence or has_evidence(c))),key=keys[sort])
        return {"total":len(rows),"offset":offset,"limit":limit,"scope":self.scope,"population":self.count,
            "items":[record_summary(c)|{"inactivity_probability":c["models"]["full_tabular"]["expected_inactivity"],"service_evidence":has_evidence(c)} for c in rows[offset:offset+limit]]}

    def evidence_cases(self):
        return [record_summary(c)|{"inactivity_probability":c["models"]["full_tabular"]["expected_inactivity"],"recency_days":float(c["models"]["full_tabular"]["vector"][1])} for c in self.rows.values() if has_evidence(c)]

    def health(self):return True
    def save_score(self,*args):return None
    def save_plan(self,*args):return None
    def save_campaign(self,*args):return None
    def history(self,limit=10):return {"backend":self.backend,"persistent":False,"prediction_records":0,"plan_records":0,"campaign_records":0,"campaigns":[]}
    def close(self):pass
