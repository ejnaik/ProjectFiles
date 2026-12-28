"""Canonical point-in-time data store. SQLite is the source of truth."""
import os, sqlite3, hashlib
from pathlib import Path
import pandas as pd
ROOT=Path(__file__).resolve().parent
DB=Path(os.getenv("FININTEL_DB",str(ROOT/"data"/"finintel.sqlite")))
def utc(value):
    t=pd.Timestamp(value)
    if t.tzinfo is None: raise ValueError("Timestamp requires explicit timezone")
    return t.tz_convert("UTC").isoformat()
def connect():
    DB.parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(DB); c.row_factory=sqlite3.Row
    c.executescript("""
    CREATE TABLE IF NOT EXISTS bars(ticker TEXT, dataset TEXT, date TEXT, available_at TEXT,
        open REAL, high REAL, low REAL, close REAL, volume REAL, source TEXT,
        PRIMARY KEY(ticker,dataset,date));
    CREATE TABLE IF NOT EXISTS documents(id TEXT PRIMARY KEY,ticker TEXT,dataset TEXT,
        published_at TEXT, available_at TEXT,title TEXT,text TEXT,source TEXT,url TEXT);
    CREATE INDEX IF NOT EXISTS bars_cutoff ON bars(ticker,dataset,available_at);
    CREATE INDEX IF NOT EXISTS docs_cutoff ON documents(ticker,dataset,available_at);
    """); return c
def put_bars(rows):
    clean=[]
    for r in rows:
        o,h,l,p,v=[float(r[k]) for k in ("open","high","low","close","volume")]
        if not (0<l<=min(o,p)<=max(o,p)<=h and v>=0 and all(pd.notna(x) and abs(x)<float("inf") for x in [o,h,l,p,v])):
            raise ValueError("Invalid OHLCV")
        date=pd.Timestamp(r["date"]).date().isoformat(); ts=utc(r["available_at"])
        if pd.Timestamp(ts).date().isoformat()<date: raise ValueError("Bar available before date")
        clean.append((r["ticker"].upper(),r["dataset"],date,ts,o,h,l,p,v,r["source"]))
    with connect() as c:
        c.executemany("INSERT INTO bars VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT(ticker,dataset,date) DO NOTHING",clean)
def put_documents(rows):
    clean=[]
    for r in rows:
        pub,avail=utc(r["published_at"]),utc(r["available_at"])
        if avail<pub: raise ValueError("Document available before publication")
        if not str(r["text"]).strip() or not str(r["source"]).strip(): raise ValueError("Missing evidence text/source")
        ticker=r["ticker"].upper(); ds=r["dataset"]
        ident=hashlib.sha256("|".join([ticker,ds,pub,r["title"],r["text"],r["source"]]).encode()).hexdigest()[:24]
        clean.append((ident,ticker,ds,pub,avail,r["title"],r["text"],r["source"],r.get("url","")))
    with connect() as c:
        c.executemany("INSERT OR IGNORE INTO documents VALUES (?,?,?,?,?,?,?,?,?)",clean)
def bars(ticker,dataset,as_of):
    with connect() as c:
        return pd.read_sql_query("SELECT * FROM bars WHERE ticker=? AND dataset=? AND available_at<=? ORDER BY date",c,params=(ticker.upper(),dataset,utc(as_of)))
def documents(ticker,dataset,as_of):
    with connect() as c:
        return [dict(x) for x in c.execute("SELECT * FROM documents WHERE ticker=? AND dataset=? AND available_at<=? ORDER BY available_at DESC",(ticker.upper(),dataset,utc(as_of)))]
def symbols():
    with connect() as c:
        return [dict(x) for x in c.execute("SELECT ticker,dataset,count(*) AS sessions,min(date) AS first_date,max(date) AS last_date,max(available_at) AS latest FROM bars GROUP BY ticker,dataset ORDER BY dataset,ticker")]
def import_csv(path,kind,ticker,dataset="user"):
    if dataset!="user": raise ValueError("External import must use the user namespace")
    rows=pd.read_csv(path,keep_default_na=False).to_dict("records")
    for r in rows:
        r.update(ticker=ticker.upper(),dataset=dataset)
    (put_bars if kind=="bars" else put_documents)(rows)
