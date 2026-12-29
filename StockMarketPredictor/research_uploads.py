"""Private, session-scoped upload collection and bounded document/table analytics."""
from __future__ import annotations
import csv, io, json, math, os, re, secrets, sqlite3, time, zipfile
from contextlib import contextmanager
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.feature_extraction.text import TfidfVectorizer

ROOT = Path(__file__).resolve().parent
MAX_BYTES = 15 * 1024 * 1024
MAX_ROWS, MAX_COLS, MAX_SHEETS, MAX_FILES = 20000, 80, 12, 12
MAX_CELLS, MAX_TEXT = 400000, 1_000_000
TOKEN = re.compile(r"^[0-9a-f]{48}$")
IDENT = re.compile(r"^[0-9a-f]{24}$")
DATA_ROOT = Path(os.getenv("FININTEL_RESEARCH_DIR", str(ROOT / "data" / "research_private")))

def new_workspace():
    token = secrets.token_hex(24)
    with workspace(token,create=True): pass
    return token

@contextmanager
def workspace(token,create=False):
    if not isinstance(token,str) or not TOKEN.fullmatch(token):
        raise ValueError("Invalid research workspace.")
    DATA_ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = DATA_ROOT / (token + ".sqlite")
    if not create and not path.is_file():raise ValueError("Research workspace expired or does not exist. Create a new workspace.")
    c = sqlite3.connect(path, timeout=10)
    try:
        c.row_factory = sqlite3.Row
        c.executescript("""
        CREATE TABLE IF NOT EXISTS files(id TEXT PRIMARY KEY,name TEXT,kind TEXT,uploaded_at TEXT,details TEXT);
        CREATE TABLE IF NOT EXISTS chunks(file_id TEXT,position TEXT,body TEXT);
        CREATE TABLE IF NOT EXISTS tables(id TEXT PRIMARY KEY,file_id TEXT,sheet TEXT,rows INTEGER,columns_json TEXT);
        """)
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()
        os.chmod(path,0o600)

def cell(value):
    if value is None or (not isinstance(value,str) and pd.isna(value)): return None
    if isinstance(value,(np.integer,int)): return int(value)
    if isinstance(value,(np.floating,float)): return float(value) if math.isfinite(float(value)) else None
    if hasattr(value,"isoformat"): return value.isoformat()
    return str(value)[:4000]

def _normalise(frame):
    if frame.empty or len(frame.columns)==0: raise ValueError("No data rows in the table.")
    if len(frame)>MAX_ROWS or len(frame.columns)>MAX_COLS or frame.size>MAX_CELLS:
        raise ValueError("Table exceeds the 20,000 row, 80 column or 400,000 cell limit.")
    seen=set(); names=[]
    for i,col in enumerate(frame.columns):
        name=str(col).strip()[:100] or f"column_{i+1}"
        base=name; suffix=2
        while name.lower() in seen: name=f"{base}_{suffix}"; suffix+=1
        seen.add(name.lower()); names.append(name)
    frame=frame.copy();frame.columns=names
    return frame

def _csv(raw):
    try: text=raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        try: text=raw.decode("cp1252")
        except UnicodeDecodeError: raise ValueError("CSV must use UTF-8 or Windows-1252 encoding.")
    if "\x00" in text: raise ValueError("Invalid CSV text.")
    try: sep=csv.Sniffer().sniff(text[:16000],delimiters=",;\t|").delimiter
    except csv.Error: sep=","
    try: frame=pd.read_csv(io.StringIO(text),sep=sep,nrows=MAX_ROWS+1)
    except (ValueError,pd.errors.ParserError) as e: raise ValueError("CSV cannot be parsed as a rectangular table.") from e
    return [("CSV",_normalise(frame))]

def _excel(raw,suffix):
    if suffix==".xlsx":
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                sizes=[x.file_size for x in z.infolist()]
                if len(sizes)>3000 or sum(sizes)>80*1024*1024: raise ValueError("Excel archive exceeds decompression limits.")
        except zipfile.BadZipFile as e: raise ValueError("Invalid XLSX file.") from e
        from openpyxl import load_workbook
        book=load_workbook(io.BytesIO(raw),read_only=True,data_only=True,keep_links=False)
        try:
            if len(book.sheetnames)>MAX_SHEETS: raise ValueError("At most 12 worksheets per file.")
            frames=[]
            for sheet in book:
                if (sheet.max_row or 0)>MAX_ROWS+1 or (sheet.max_column or 0)>MAX_COLS: raise ValueError("Worksheet exceeds row/column limits.")
                values=[]
                for i,row in enumerate(sheet.iter_rows(values_only=True)):
                    if i>MAX_ROWS or len(row)>MAX_COLS or (i+1)*len(row)>MAX_CELLS: raise ValueError("Worksheet exceeds row/cell limits.")
                    values.append(row)
                if len(values)>1:
                    frames.append((sheet.title,_normalise(pd.DataFrame(values[1:],columns=values[0]))))
        finally: book.close()
    else:
        import xlrd
        book=xlrd.open_workbook(file_contents=raw,on_demand=True)
        try:
            if book.nsheets>MAX_SHEETS: raise ValueError("At most 12 worksheets per file.")
            frames=[]
            for sheet in book.sheets():
                if sheet.nrows>MAX_ROWS+1 or sheet.ncols>MAX_COLS or sheet.nrows*sheet.ncols>MAX_CELLS: raise ValueError("Worksheet exceeds row/cell limits.")
                if sheet.nrows>1:
                    frames.append((sheet.name,_normalise(pd.DataFrame([sheet.row_values(i) for i in range(1,sheet.nrows)],columns=sheet.row_values(0)))))
        finally: book.release_resources()
    if not frames: raise ValueError("No non-empty worksheets with a header and data rows.")
    return frames

def _pdf(raw):
    from pypdf import PdfReader
    if not raw.startswith(b"%PDF"): raise ValueError("Invalid PDF signature.")
    reader=PdfReader(io.BytesIO(raw),strict=False)
    if reader.is_encrypted: raise ValueError("Password-protected PDFs are not supported.")
    if len(reader.pages)>250: raise ValueError("PDF exceeds 250 pages.")
    chunks=[]; total=0
    for page_no,page in enumerate(reader.pages,1):
        content=page.get_contents()
        if content is not None and len(content.get_data())>12*1024*1024: raise ValueError("PDF page exceeds content limits.")
        text=(page.extract_text() or "").strip()
        total+=len(text)
        if total>MAX_TEXT: raise ValueError("PDF exceeds extracted-text limit.")
        for index in range(0,len(text),1400):
            chunks.append((f"page {page_no}, excerpt {index//1400+1}",text[max(0,index-150):index+1400]))
    if not chunks: raise ValueError("No extractable text. Scanned documents require OCR before upload.")
    return chunks,len(reader.pages)

def _numeric(series):
    # Avoid coercing mixed labels to numbers silently; preserve missing values.
    converted=pd.to_numeric(series,errors="coerce").replace([np.inf,-np.inf],np.nan)
    nonnull=series.notna().sum()
    return converted if nonnull and converted.notna().sum()/nonnull>=.95 else None

def _profile(frame):
    out=[]
    for col in frame:
        s=frame[col]; n=_numeric(s)
        d={"column":str(col),"non_null":int(s.notna().sum()),"missing":int(s.isna().sum()),"distinct":int(s.nunique(dropna=True)),"type":"numeric" if n is not None else "text/date"}
        if n is not None:
            d.update({k:cell(v) for k,v in {"mean":n.mean(),"median":n.median(),"min":n.min(),"max":n.max(),"std":n.std()}.items()})
        out.append(d)
    return out

def add_file(token,filename,raw):
    name=Path(filename.replace("\\","/")).name[:180]; suffix=Path(name).suffix.lower()
    if not raw or len(raw)>MAX_BYTES: raise ValueError("Files must be between 1 byte and 15 MB.")
    if suffix not in {".pdf",".csv",".xlsx",".xls"}: raise ValueError("Supported formats: PDF, CSV, XLSX and XLS.")
    if suffix==".pdf": chunks,pages=_pdf(raw); frames=[]; details={"pages":pages,"chunks":len(chunks)}
    else:
        frames=_csv(raw) if suffix==".csv" else _excel(raw,suffix);chunks=[];details={"sheets":len(frames),"rows":sum(len(f) for _,f in frames)}
        if sum(f.size for _,f in frames)>MAX_CELLS: raise ValueError("Workbook exceeds total cell limit.")
    fid=secrets.token_hex(12)
    with workspace(token) as c:
        if c.execute("SELECT count(*) FROM files").fetchone()[0]>=MAX_FILES: raise ValueError("Workspace supports at most 12 files; remove older files.")
        c.execute("INSERT INTO files VALUES(?,?,?,?,?)",(fid,name,suffix[1:],pd.Timestamp.now(tz="UTC").isoformat(),json.dumps(details)))
        c.executemany("INSERT INTO chunks VALUES(?,?,?)",[(fid,pos,body) for pos,body in chunks])
        for sheet,frame in frames:
            tid=secrets.token_hex(12); cols=list(frame.columns)
            c.execute("INSERT INTO tables VALUES(?,?,?,?,?)",(tid,fid,sheet,len(frame),json.dumps(cols)))
            # Columns get deterministic internal names; never interpolate user-provided identifiers.
            cols_sql=",".join(f"c{i}" for i in range(len(cols)))
            c.execute(f"CREATE TABLE t_{tid} ({cols_sql})")
            c.executemany(f"INSERT INTO t_{tid} VALUES ({','.join('?' for _ in cols)})",
                          (tuple(cell(v) for v in row) for row in frame.itertuples(index=False,name=None)))
    return next(x for x in list_files(token) if x["id"]==fid)

def list_files(token):
    with workspace(token) as c:
        out=[]
        for row in c.execute("SELECT * FROM files ORDER BY uploaded_at"):
            d=dict(row);d.update(json.loads(d.pop("details")));d["tables"]=[]
            for t in c.execute("SELECT * FROM tables WHERE file_id=?",(d["id"],)):
                v=dict(t);v["columns"]=json.loads(v.pop("columns_json"));d["tables"].append(v)
            out.append(d)
    return out

def remove_file(token,fid):
    if not IDENT.fullmatch(fid): raise ValueError("Invalid file identifier.")
    with workspace(token) as c:
        if not c.execute("SELECT 1 FROM files WHERE id=?",(fid,)).fetchone(): raise ValueError("File not found.")
        for t in c.execute("SELECT id FROM tables WHERE file_id=?",(fid,)).fetchall():
            if IDENT.fullmatch(t["id"]): c.execute(f"DROP TABLE t_{t['id']}")
        for table,col in [("tables","file_id"),("chunks","file_id"),("files","id")]:
            c.execute(f"DELETE FROM {table} WHERE {col}=?",(fid,))

def selected_files(token,ids):
    if len(ids)>MAX_FILES or any(not IDENT.fullmatch(x) for x in ids): raise ValueError("Invalid upload selection.")
    files=[f for f in list_files(token) if f["id"] in set(ids)]
    if set(ids)!={f["id"] for f in files}: raise ValueError("Selected upload is unavailable in this workspace.")
    return files

def get_table(token,allowed,tid):
    if not IDENT.fullmatch(tid): raise ValueError("Invalid table identifier.")
    with workspace(token) as c:
        row=c.execute("SELECT t.*,f.name FROM tables t JOIN files f ON t.file_id=f.id WHERE t.id=?",(tid,)).fetchone()
        if not row or row["file_id"] not in allowed: raise ValueError("Table is not in the selected uploads.")
        meta=dict(row);frame=pd.read_sql_query(f"SELECT * FROM t_{tid}",c);frame.columns=json.loads(meta.pop("columns_json"))
    return meta,frame

def table_profile(token,allowed,tid):
    meta,frame=get_table(token,allowed,tid)
    return {"file":meta["name"],"sheet":meta["sheet"],"table_id":tid,"rows":len(frame),"columns":_profile(frame),"preview":[{k:cell(v) for k,v in row.items()} for row in frame.head(5).to_dict("records")]}

def table_query(token,allowed,tid,operation,column="",group_by="",other="",limit=12):
    meta,f=get_table(token,allowed,tid)
    if operation not in {"sum","mean","median","min","max","count","correlation","regression","preview"}: raise ValueError("Unsupported operation.")
    limit=max(1,min(int(limit),30)); result={"file":meta["name"],"sheet":meta["sheet"],"table_id":tid,"operation":operation,"rows":len(f)}
    if operation=="preview":
        result["data"]=[{k:cell(v) for k,v in r.items()} for r in f.head(limit).to_dict("records")];return result
    if operation=="count" and not column: s=pd.Series(1,index=f.index)
    else:
        if column not in f: raise ValueError("Unknown column.")
        s=f[column] if operation=="count" else _numeric(f[column])
        if s is None: raise ValueError("Requested column is not consistently numeric.")
    if operation in {"correlation","regression"}:
        if other not in f: raise ValueError("Unknown second column.")
        t=_numeric(f[other])
        if t is None: raise ValueError("Second column is not consistently numeric.")
        pair=pd.concat([s,t],axis=1).dropna()
        if operation=="regression":
            from research_sources import regression
            result["model"]=regression(pair.iloc[:,0],np.column_stack([np.ones(len(pair)),pair.iloc[:,1]]),["intercept",other])
            result["dependent_variable"]=column;return result
        result.update(n=len(pair),pearson_r=None)
        if len(pair)>2 and pair.iloc[:,0].nunique()>1 and pair.iloc[:,1].nunique()>1:
            v=stats.pearsonr(pair.iloc[:,0],pair.iloc[:,1]);result.update(pearson_r=cell(v.statistic),p_value=cell(v.pvalue))
        return result
    if group_by:
        if group_by not in f: raise ValueError("Unknown grouping column.")
        values=s.groupby(f[group_by].astype("string").fillna("(missing)")).agg(operation).sort_values(ascending=False)
        result.update(groups=int(len(values)),data=[{"group":str(k),"value":cell(v)} for k,v in values.head(limit).items()],truncated=len(values)>limit)
    else:
        result["value"]=cell(s.sum(min_count=1) if operation=="sum" else getattr(s,operation)())
    result["column"]=column or "all rows";return result

def search_documents(token,allowed,query,k=5):
    if not allowed:return []
    slots=",".join("?" for _ in allowed)
    with workspace(token) as c:
        rows=[dict(x) for x in c.execute(f"SELECT f.name,c.file_id,c.position,c.body FROM chunks c JOIN files f ON c.file_id=f.id WHERE c.file_id IN ({slots})",tuple(allowed))]
    if not rows:return []
    try:
        vec=TfidfVectorizer(stop_words="english",ngram_range=(1,2),max_features=30000,sublinear_tf=True)
        mat=vec.fit_transform([r["body"] for r in rows]);score=(mat@vec.transform([query]).T).toarray().ravel()
    except ValueError:return []
    return [dict(rows[i],score=float(score[i])) for i in np.argsort(score)[::-1][:k] if score[i]>.015]

def table_regime_regression(token,allowed,tid,outcome,leverage,rate,threshold=3.0,firm=""):
    """Explicit column mapping; no inference from header names or arbitrary executable code."""
    from research_sources import regression
    meta,f=get_table(token,allowed,tid)
    if not all(c in f for c in [outcome,leverage,rate]) or len({outcome,leverage,rate})!=3:raise ValueError("Map three different existing numeric columns.")
    if not np.isfinite(threshold):raise ValueError("Threshold must be finite.")
    cols=[_numeric(f[c]) for c in [outcome,leverage,rate]]
    if any(c is None for c in cols):raise ValueError("Regressors and outcome must be consistently numeric.")
    p=pd.concat(cols,axis=1);p.columns=["outcome","leverage","rate"]
    if firm:
        if firm not in f:raise ValueError("Unknown issuer column.")
        p["issuer"]=f[firm].astype("string")
    p=p.dropna();high=(p.rate>=threshold).astype(float)
    if high.nunique()!=2 or min(high.sum(),len(high)-high.sum())<4:raise ValueError("Both regimes need at least four complete observations.")
    labels=["intercept",leverage,"high rate",leverage+" × high rate"]
    X=np.column_stack([np.ones(len(p)),p.leverage,high,p.leverage*high])
    if firm:
        if p.issuer.nunique()>30 or p.issuer.nunique()<2:raise ValueError("Issuer fixed effects support 2–30 issuers.")
        dummies=pd.get_dummies(p.issuer,drop_first=True,dtype=float)
        X=np.column_stack([X,dummies]);labels+=["issuer "+str(v)[:100] for v in dummies.columns]
    fit=regression(p.outcome,X,labels)
    fit.update(file=meta["name"],sheet=meta["sheet"],outcome=outcome,leverage=leverage,rate=rate,threshold=threshold,issuer_fixed_effects=firm or None,excluded_rows=len(f)-len(p),
               low_rate_slope=fit["coefficients"][1]["coefficient"],high_rate_slope=fit["coefficients"][1]["coefficient"]+fit["coefficients"][3]["coefficient"])
    return fit
