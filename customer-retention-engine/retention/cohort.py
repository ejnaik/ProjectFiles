"""Read-only SQLite explorer; all filters parameterized, no raw review text."""
import gzip, hashlib, json, sqlite3, threading
import numpy as np

class Cohort:
    def __init__(self,folder):
        self.manifest=json.loads((folder/"cohort_manifest.json").read_text())
        self.lock=threading.RLock()
        self.conn=sqlite3.connect(":memory:",check_same_thread=False)
        parts=sorted(folder.glob("cohort.sqlite.gz.part*"))
        if not parts:
            # Safe public package: existing selected examples only. Full
            # row-level derived database is generated in an authorized local workspace.
            self.scope="featured_only"
            self._load_featured(folder)
            return
        self.scope="full_historical"
        compressed=b"".join(p.read_bytes() for p in parts)
        if len(parts)!=self.manifest["parts"] or hashlib.sha256(compressed).hexdigest()!=self.manifest["sha256"]:
            raise ValueError("Invalid historical cohort archive")
        self.conn.deserialize(gzip.decompress(compressed));self.conn.execute("PRAGMA query_only=ON")
        self.count=self.conn.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
        if self.count!=self.manifest["count"]:raise ValueError("Cohort count mismatch")

    def _load_featured(self,folder):
        self.conn.execute("CREATE TABLE cases (id TEXT PRIMARY KEY, risk REAL NOT NULL, issue TEXT, evidence INTEGER NOT NULL, summary TEXT NOT NULL, vector BLOB NOT NULL)")
        for c in json.loads((folder/"cases.json").read_text()):
            m=c["models"]["full_tabular"]
            info={k:v for k,v in c.items() if k!="models"}|{"available_models":list(c["models"]),"risk_percentile":m["risk_percentile"]}
            evidence=bool(c["late_delivered"] or c["overdue_open"] or (c["review_score"] is not None and c["review_score"]<=2) or c["review_issue"] in ("delivery","quality","wrong_or_missing_item","service_or_refund","other_negative"))
            self.conn.execute("INSERT INTO cases VALUES(?,?,?,?,?,?)",(c["id"],m["expected_inactivity"],c["review_issue"],int(evidence),json.dumps(info,separators=(",",":")),np.asarray(m["vector"],dtype="<f4").tobytes()))
        self.conn.commit();self.conn.execute("PRAGMA query_only=ON")
        self.count=self.conn.execute("SELECT COUNT(*) FROM cases").fetchone()[0]

    def get(self,id):
        with self.lock:
            row=self.conn.execute("SELECT summary,risk,vector FROM cases WHERE id=?",(id,)).fetchone()
        if row is None:raise KeyError(id)
        info=json.loads(row[0]);vector=np.frombuffer(row[2],dtype="<f4")
        if len(vector)!=self.manifest["feature_count"]:raise ValueError("Invalid vector")
        return {k:v for k,v in info.items() if k not in ("available_models","risk_percentile")}|{"models":{"full_tabular":{"vector":[float(v) if np.isfinite(v) else None for v in vector],"expected_inactivity":row[1],"risk_percentile":info["risk_percentile"]}}}

    def page(self,search="",offset=0,limit=20,evidence=False,sort="risk"):
        order={"risk":"risk DESC,id","id":"length(id),id","low_risk":"risk ASC,id"}[sort]
        query="WHERE id LIKE ? ESCAPE '!'"+(" AND evidence=1" if evidence else "")
        search=search.upper().replace("!","!!").replace("%","!%").replace("_","!_")
        with self.lock:
            args=("%"+search+"%",)
            n=self.conn.execute("SELECT COUNT(*) FROM cases "+query,args).fetchone()[0]
            rows=self.conn.execute("SELECT summary,risk,evidence FROM cases "+query+" ORDER BY "+order+" LIMIT ? OFFSET ?",(*args,limit,offset)).fetchall()
        return {"total":n,"offset":offset,"limit":limit,"scope":self.scope,"population":self.count,"items":[json.loads(x)|{"inactivity_probability":r,"service_evidence":bool(e)} for x,r,e in rows]}

    def evidence_cases(self):
        with self.lock:
            rows=self.conn.execute("SELECT summary,risk,vector FROM cases WHERE evidence=1 ORDER BY id").fetchall()
        # BASE[1] is days_since_last_order; available in the fitted tabular vector.
        return [json.loads(x)|{"inactivity_probability":r,"recency_days":float(np.frombuffer(v,dtype="<f4")[1])} for x,r,v in rows]
