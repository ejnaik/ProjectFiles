from contextlib import asynccontextmanager, contextmanager
from threading import BoundedSemaphore
from time import perf_counter
from datetime import date,timedelta,time,datetime,timezone
from typing import Literal
import os,json,hashlib,logging,sqlite3,secrets,re
from fastapi import FastAPI, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse,JSONResponse
from fastapi.exceptions import RequestValidationError
from .config import production
from .middleware import RequestBodyLimit
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,Field
from .db import ROOT, DEMO, POSTGRES, ROLES, SHIFTS, DEMO_ACCOUNTS, connect, initialize, uid, now, dump
from .security import current_user,permit,hash_password,verify_password,create_session,token_hash,profile_view
from .ml import FORECAST_VERSION, forecast
from .optimizer import benchmark_rosters,solve_roster,workforce_plan

logger=logging.getLogger("medishift")
Role=Literal["Doctor","Nurse","Pharmacist","Lab Tech"]
Shift=Literal["Morning","Evening","Night"]
Access=Literal["Admin","Operations Manager","HR","Finance","Reception","Staff"]
User=Depends(current_user)
OP=("Operations Manager",)

@asynccontextmanager
async def lifespan(app):
    initialize()
    yield

app=FastAPI(title="MediShift",version="1.7.0",lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url="/openapi.json" if DEMO else None)
app.mount("/static",StaticFiles(directory=ROOT/"static"),name="static")
app.add_middleware(RequestBodyLimit)

# One expensive computation at a time per server process. No unbounded queue.
compute_slot = BoundedSemaphore(1)

@contextmanager
def computation(name):
    if not compute_slot.acquire(blocking=False):
        raise HTTPException(503, "Another forecast or optimization is running. Try again shortly.",
                            headers={"Retry-After":"5"})
    started = perf_counter()
    try:
        yield
    finally:
        compute_slot.release()
        logger.info("Computation %s finished in %.3fs", name, perf_counter()-started)

@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # Never return Pydantic's input field or context: it can contain passwords.
    detail = [{"loc": list(error["loc"]), "msg": error["msg"], "type": error["type"]}
              for error in exc.errors()]
    return JSONResponse({"detail": detail}, status_code=422)


@app.middleware("http")
async def protect(request:Request, call_next):
    # JSON API only for mutations; production trusts only the configured origin.
    if request.method in ("POST","PUT","PATCH","DELETE"):
        origin=request.headers.get("origin")
        allowed=os.getenv("PUBLIC_ORIGIN","").rstrip("/")
        allowed_origins={allowed} if production() else {allowed,str(request.base_url).rstrip("/")}
        # Codespaces may terminate HTTPS and rewrite Origin/Host to localhost.
        # Trust that exact proxy pairing only for the private local demo, never production.
        codespace_name=os.getenv("CODESPACE_NAME", "")
        forwarding_domain=os.getenv("GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN") or "app.github.dev"
        if (not production() and DEMO and os.getenv("MEDISHIFT_DEMO")=="1"
                and os.getenv("CODESPACES")=="true" and codespace_name
                and os.getenv("COOKIE_SECURE")=="1"
                and allowed==f"https://{codespace_name}-8000.{forwarding_domain}"
                and origin=="http://localhost:8000"
                and request.headers.get("host")=="localhost:8000"
                and request.headers.get("sec-fetch-site")=="same-origin"):
            allowed_origins.add(origin)
        if ((origin and origin.rstrip("/") not in allowed_origins)
              or request.headers.get("sec-fetch-site")=="cross-site"
              or (production() and not origin)):
            return JSONResponse({"detail":"Cross-origin mutation rejected."},403,
                                headers={"Cache-Control":"no-store"})
        if request.method in ("POST","PUT","PATCH") and request.headers.get("content-type","").split(";",1)[0].strip().lower() != "application/json":
            return JSONResponse({"detail":"Expected application/json."},415,
                                headers={"Cache-Control":"no-store"})
    try:
        response=await call_next(request)
    except Exception as exc:
        if isinstance(exc,sqlite3.IntegrityError) or getattr(exc,"sqlstate","") in ("23505","23503","23514"):
            response=JSONResponse({"detail":"This record conflicts with an existing record or constraint."},409)
        else:
            logger.error("Unhandled API error: %s",type(exc).__name__)
            response=JSONResponse({"detail":"Internal service error."},500)
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["X-Frame-Options"]="DENY"
    response.headers["Referrer-Policy"]="no-referrer"
    response.headers["Content-Security-Policy"]="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    response.headers["Permissions-Policy"]="camera=(), microphone=(), geolocation=()"
    if production(): response.headers["Strict-Transport-Security"]="max-age=31536000"
    if request.url.path.startswith("/api") or request.url.path=="/": response.headers["Cache-Control"]="no-store"
    return response

@app.get("/",include_in_schema=False)
def home(): return FileResponse(ROOT/"static"/"index.html")
@app.get("/health")
def health():
    try:
        with connect() as db: db.one("SELECT 1 AS ready")
        return {"status":"ok","database":"postgresql" if POSTGRES else "sqlite"}
    except Exception: raise HTTPException(503,"Database unavailable.")
@app.get("/api/config")
def config():
    result={"demo":DEMO,"roles":ROLES,"shifts":SHIFTS,"today":date.today().isoformat()}
    if DEMO:
        with connect() as db:
            active={r["email"]:r for r in db.all("""SELECT u.email,u.role,u.staff_id,p.role AS staff_role
                         FROM user_accounts u LEFT JOIN staff_profiles p ON p.id=u.staff_id
                         WHERE u.active=1 AND (u.role!='Staff' OR p.active=1)""")}
        result["demo_accounts"]=[{"email":email,"label":label} for email,_,role,sid,label in DEMO_ACCOUNTS
            if email in active and active[email]["role"]==role and active[email]["staff_id"]==sid
            and (role!="Staff" or active[email]["staff_role"]==("Lab Tech" if label=="Lab Technician" else label))]
    return result
class Login(BaseModel):
    email:str=Field(min_length=3,max_length=254)
    password:str=Field(min_length=1,max_length=256)
@app.post("/api/login")
def login(p:Login,response:Response):
    identifier=p.email.strip()
    denied=False
    with connect(write=True) as db:
        # Employee ID and email aliases share a single account throttle.
        match=db.one("""SELECT u.email FROM user_accounts u LEFT JOIN staff_profiles p ON p.id=u.staff_id
                        WHERE u.email=?""" if "@" in identifier else
                     """SELECT u.email FROM user_accounts u JOIN staff_profiles p ON p.id=u.staff_id
                        WHERE p.employee_id=? AND u.role='Staff'""",
                     (identifier.lower() if "@" in identifier else identifier,))
        email=match["email"] if match else identifier.lower()
        bucket=hashlib.sha256(email.encode()).hexdigest()
        timestamp=now()
        db.execute("DELETE FROM login_attempts WHERE retry_at<=?",(timestamp,))
        attempt=db.one("SELECT failures,retry_at FROM login_attempts WHERE bucket=?",(bucket,))
        if attempt and attempt["failures"]>=5:raise HTTPException(429,"Too many attempts. Try again in 15 minutes.")
        u=db.one("""SELECT u.*,p.role AS staff_role FROM user_accounts u LEFT JOIN staff_profiles p ON p.id=u.staff_id
                    WHERE u.email=? AND u.active=1 AND (u.role!='Staff' OR p.active=1)""",(email,)) if match else None
        # Use a fixed dummy hash to perform the same expensive operation for unknown accounts.
        valid=verify_password(p.password,u["password_hash"] if u else "00000000000000000000000000000000:"+"0"*64)
        if not u or not valid:
            until=(datetime.now(timezone.utc)+timedelta(minutes=15)).isoformat(timespec="microseconds")
            db.execute("INSERT INTO login_attempts VALUES (?,?,?) ON CONFLICT(bucket) DO UPDATE SET failures=login_attempts.failures+1",(bucket,1,until))
            denied=True
        else:
            db.execute("DELETE FROM login_attempts WHERE bucket=?",(bucket,))
            token=create_session(db,u["email"])
            db.audit(u["email"],"login","session")
    if denied:raise HTTPException(401,"Invalid email, employee ID or password.")
    response.set_cookie("medishift_session",token,httponly=True,secure=os.getenv("COOKIE_SECURE","1" if POSTGRES else "0")=="1",samesite="strict",max_age=43200,path="/")
    return profile_view({k:u[k] for k in ("name","email","role","staff_id","staff_role")})
@app.post("/api/logout")
def logout(request:Request,response:Response):
    token=request.cookies.get("medishift_session")
    if token:
        with connect(write=True) as db: db.execute("DELETE FROM sessions WHERE token_hash=?",(token_hash(token),))
    response.delete_cookie("medishift_session",path="/",httponly=True,secure=os.getenv("COOKIE_SECURE","1" if POSTGRES else "0")=="1",samesite="strict")
    return {"ok":True}
@app.get("/api/me")
def me(user=User): return user

class Staff(BaseModel):
    name:str=Field(min_length=1,max_length=120)
    employee_id:str=Field(min_length=1,max_length=40)
    role:Role
    skill_level:Literal["Senior","Junior"]="Junior"
    day_off:Literal["None","Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]="None"
    shift_preference:Literal["None","Morning","Evening","Night"]="None"
    max_shifts:int=Field(5,ge=1,le=7)
    active:bool=True
class EmployeeOnboard(BaseModel):
    name: str = Field(min_length=1,max_length=120)
    role: Role
    employee_id: str | None = Field(None,min_length=3,max_length=40)
    password: str | None = Field(None,min_length=8,max_length=15)
    skill_level: Literal["Senior","Junior"] = "Junior"

@app.post("/api/employees")
def employee_add(p:EmployeeOnboard,user=User):
    permit(user)
    employee_id=p.employee_id.strip() if p.employee_id else "MS-"+uid()[:10].upper()
    if not re.fullmatch(r"[A-Za-z0-9_-]{3,40}",employee_id):
        raise HTTPException(422,"Employee ID must be 3–40 letters, numbers, hyphens or underscores.")
    email=employee_id.lower()+"@medishift.example"
    password=p.password if p.password is not None else secrets.token_urlsafe(9)
    sid=uid()
    with connect(write=True) as db:
        db.execute("INSERT INTO staff_profiles VALUES (?,?,?,?,?,?,?,?,?)",
                   (sid,p.name,employee_id,p.role,p.skill_level,"None","None",5,1))
        db.execute("INSERT INTO user_accounts VALUES (?,?,?,?,?,?)",
                   (email,p.name,hash_password(password),"Staff",sid,1))
        db.audit(user["email"],"create_staff",sid)
        db.audit(user["email"],"account_create",email)
    # A one-time response to the authorized administrator, never stored or audited in plaintext.
    return {"id":sid,"employee_id":employee_id,"email":email,"temporary_password":password}

class Pref(BaseModel):
    day_off:Literal["None","Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]="None"
    shift_preference:Literal["None","Morning","Evening","Night"]="None"
@app.get("/api/staff")
def staff_list(user=User):
    permit(user,*OP,"HR")
    with connect() as db: return db.all("SELECT * FROM staff_profiles ORDER BY role,name")
@app.post("/api/staff")
def staff_add(p:Staff,user=User):
    permit(user,*OP,"HR")
    sid=uid()
    with connect(write=True) as db:
        db.execute("INSERT INTO staff_profiles VALUES (?,?,?,?,?,?,?,?,?)",(sid,p.name,p.employee_id,p.role,p.skill_level,p.day_off,p.shift_preference,p.max_shifts,int(p.active)))
        db.audit(user["email"],"create_staff",sid)
    return {"id":sid}
@app.put("/api/staff/{sid}")
def staff_update(sid:str,p:Staff,user=User):
    permit(user,*OP,"HR")
    with connect(write=True) as db:
        prior=db.one("SELECT * FROM staff_profiles WHERE id=?",(sid,))
        if not prior: raise HTTPException(404,"Staff not found.")
        # Do not silently change identity or role of staff in a published roster.
        if db.one("""SELECT f.staff_id FROM final_roster f JOIN roster_runs r ON r.id=f.run_id
                     WHERE f.staff_id=? AND r.status='Published' AND f.day>=? LIMIT 1""",(sid,date.today().isoformat())) and (not p.active or p.role!=prior["role"] or p.skill_level!=prior["skill_level"] or p.max_shifts!=prior["max_shifts"]):
            raise HTTPException(409,"Archive affected future published rosters before changing eligibility.")
        db.execute("UPDATE staff_profiles SET name=?,employee_id=?,role=?,skill_level=?,day_off=?,shift_preference=?,max_shifts=?,active=? WHERE id=?",(p.name,p.employee_id,p.role,p.skill_level,p.day_off,p.shift_preference,p.max_shifts,int(p.active),sid))
        if not p.active:
            db.execute("DELETE FROM sessions WHERE email IN (SELECT email FROM user_accounts WHERE staff_id=?)",(sid,))
        db.audit(user["email"],"update_staff",sid)
    return {"ok":True}
@app.get("/api/preferences")
def pref_get(user=User):
    if user["role"]!="Staff" or not user["staff_id"]: raise HTTPException(403,"A linked clinical staff account is required.")
    with connect() as db: return db.one("SELECT day_off,shift_preference FROM staff_profiles WHERE id=?",(user["staff_id"],))
@app.put("/api/preferences")
def pref_set(p:Pref,user=User):
    if user["role"]!="Staff" or not user["staff_id"]: raise HTTPException(403,"A linked clinical staff account is required.")
    with connect(write=True) as db:
        db.execute("UPDATE staff_profiles SET day_off=?,shift_preference=? WHERE id=?",(p.day_off,p.shift_preference,user["staff_id"]))
        db.audit(user["email"],"preferences",user["staff_id"])
    return {"ok":True}

class HistoryRow(BaseModel):
    day:date
    patient_count:int=Field(ge=0,le=1000000)
class HistoryBatch(BaseModel):
    rows:list[HistoryRow]=Field(min_length=1,max_length=3650)
    replace:bool=False
@app.get("/api/history")
def historical(user=User):
    permit(user,*OP)
    with connect() as db: return db.all("SELECT * FROM historical_inflow ORDER BY day")
@app.get("/api/shift-history")
def shift_history(user=User):
    permit(user,*OP)
    with connect() as db: return db.all("SELECT * FROM shift_observations ORDER BY day,source_id")

@app.get("/api/staff-compensation")
def staff_compensation(user=User):
    permit(user,"HR","Finance")
    with connect() as db: return db.all("SELECT source_id,name,email,original_role,seniority,status,salary,allowances FROM staff_source_records ORDER BY original_role,source_id")

@app.post("/api/history")
def history_import(p:HistoryBatch,user=User):
    permit(user,*OP)
    if len(set(r.day for r in p.rows))!=len(p.rows) or any(r.day>date.today() for r in p.rows):
        raise HTTPException(422,"Dates must be unique and no later than today.")
    with connect(write=True) as db:
        if p.replace: db.execute("DELETE FROM historical_inflow")
        for r in p.rows: db.execute("INSERT INTO historical_inflow VALUES (?,?,?) ON CONFLICT(day) DO UPDATE SET patient_count=excluded.patient_count,source=excluded.source",(r.day.isoformat(),r.patient_count,"Entered/imported"))
        if db.one("SELECT COUNT(*) AS n FROM historical_inflow")["n"]>3650:
            raise HTTPException(422,"History is limited to 3650 daily observations; replace old history first.")
        db.audit(user["email"],"import_history",str(len(p.rows)))
    return {"rows":len(p.rows)}
@app.get("/api/forecasts")
def forecast_latest(user=User):
    permit(user,*OP)
    with connect() as db:
        row=db.one("SELECT * FROM forecast_runs ORDER BY created_at DESC,id DESC LIMIT 1")
        if not row:return None
        data=json.loads(row["result"]); data["id"]=row["id"];data["created_at"]=row["created_at"]
        history=db.all("SELECT * FROM historical_inflow ORDER BY day")
        data["stale"]=data.get("forecast_version")!=FORECAST_VERSION or data.get("history_hash")!=hashlib.sha256(dump(history).encode()).hexdigest()
        return data
class ForecastScenario(BaseModel):
    reason:Literal["None","Holiday","Extreme weather","Local event","Other"]="None"
    adjustment_pct:float=Field(0,ge=-80,le=200)
@app.post("/api/forecasts")
def forecast_run(p:ForecastScenario=ForecastScenario(),user=User):
    permit(user,*OP)
    with connect() as db: rows=db.all("SELECT * FROM historical_inflow ORDER BY day")
    if len(rows)>3650: raise HTTPException(422,"History exceeds the supported 3650-day limit.")
    try:
        with computation("forecast"):
            result=forecast(rows)
    except ValueError as e:raise HTTPException(422,str(e))
    if p.reason!="None":
        scenario_points=[{"day":x["day"],"prediction":max(0,round(x["prediction"]*(1+p.adjustment_pct/100)))} for x in result["points"]]
        result["scenario"]={"reason":p.reason,"adjustment_pct":p.adjustment_pct,"points":scenario_points,"weekly_total":sum(x["prediction"] for x in scenario_points),"note":"User-provided sensitivity adjustment; not learned, not part of model validation."}
    result["history_hash"]=hashlib.sha256(dump(rows).encode()).hexdigest()
    rid=uid()
    with connect(write=True) as db:
        if hashlib.sha256(dump(db.all("SELECT * FROM historical_inflow ORDER BY day")).encode()).hexdigest()!=result["history_hash"]:
            raise HTTPException(409,"History changed while training. Run again.")
        db.execute("INSERT INTO forecast_runs VALUES (?,?,?,?)",(rid,now(),result["history_end"],dump(result)))
        db.audit(user["email"],"train_forecast",rid)
    return {**result,"id":rid,"stale":False}
class Requirement(BaseModel):
    day:date
    shift:Shift
    role:Role
    needed:int=Field(ge=0,le=50)
    senior_needed:int=Field(0,ge=0,le=50)
class RequirementsBatch(BaseModel):
    rows:list[Requirement]=Field(min_length=1,max_length=84)
@app.get("/api/requirements")
def requirements(start:date,user=User):
    permit(user,*OP)
    with connect() as db: return db.all("SELECT * FROM shift_requirements WHERE day BETWEEN ? AND ? ORDER BY day,shift,role",(start.isoformat(),(start+timedelta(days=6)).isoformat()))
@app.post("/api/requirements")
def requirements_save(p:RequirementsBatch,user=User):
    permit(user,*OP)
    keys={(r.day,r.shift,r.role) for r in p.rows}
    if len(keys)!=len(p.rows) or any(r.senior_needed>r.needed for r in p.rows): raise HTTPException(422,"Duplicate slots or senior minimum higher than total.")
    with connect(write=True) as db:
        for r in p.rows:
            if db.one("SELECT id FROM roster_runs WHERE status='Published' AND ? BETWEEN start_day AND end_day",(r.day.isoformat(),)): raise HTTPException(409,"Archive affected published roster before changing demand.")
            db.execute("INSERT INTO shift_requirements VALUES (?,?,?,?,?) ON CONFLICT(day,shift,role) DO UPDATE SET needed=excluded.needed,senior_needed=excluded.senior_needed",(r.day.isoformat(),r.shift,r.role,r.needed,r.senior_needed))
        db.audit(user["email"],"save_requirements",str(len(p.rows)))
    return {"ok":True}

def roster_inputs(db,start):
    end=start+timedelta(days=6)
    staff=db.all("SELECT * FROM staff_profiles WHERE active=1 ORDER BY id")
    req=db.all("SELECT * FROM shift_requirements WHERE day BETWEEN ? AND ? ORDER BY day,shift,role",(start.isoformat(),end.isoformat()))
    boundary=db.all("""SELECT f.staff_id,f.day,f.shift FROM final_roster f JOIN roster_runs r ON r.id=f.run_id
                       WHERE r.status='Published' AND f.day IN (?,?) ORDER BY f.staff_id,f.day""",((start-timedelta(days=1)).isoformat(),(end+timedelta(days=1)).isoformat()))
    fingerprint=hashlib.sha256(dump([staff,req,boundary]).encode()).hexdigest()
    return staff,req,boundary,fingerprint
class RosterRequest(BaseModel):
    start: date
    solver: Literal["milp", "cp_sat", "compare"] = "milp"

@app.post("/api/rosters")
def roster_create(p: RosterRequest, user=User):
    permit(user, *OP)
    with connect() as db:
        staff, req, boundary, fingerprint = roster_inputs(db, p.start)
    if len(staff) > 150:
        raise HTTPException(422, "Maximum 150 active staff supported by interactive demo.")
    try:
        with computation("roster"):
            if p.solver == "compare":
                results, comparison = benchmark_rosters(staff, req, p.start, boundary)
                selected = comparison["recommended_solver"]
                if not selected:
                    raise ValueError("Neither solver produced a verified incumbent. " +
                                     "; ".join(m["solver_status"] for m in comparison["metrics"]))
            else:
                results = {p.solver: solve_roster(staff, req, p.start, boundary, solver=p.solver)}
                selected, comparison = p.solver, None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    ids = {solver: uid() for solver in results}
    if comparison:
        comparison["draft_ids"] = ids
        for result in results.values():
            result["comparison"] = comparison
    # Both benchmark drafts are committed together or not at all. Existing
    # freshness and publication overlap protections apply to either variant.
    with connect(write=True) as db:
        if roster_inputs(db, p.start)[3] != fingerprint:
            raise HTTPException(409, "Inputs changed while solving. Run again.")
        for solver, result in results.items():
            rid = ids[solver]
            db.execute("INSERT INTO roster_runs VALUES (?,?,?,?,?,?,?)",
                       (rid, p.start.isoformat(), (p.start+timedelta(days=6)).isoformat(),
                        "Draft", now(), fingerprint, dump(result)))
            for a in result["assignments"]:
                db.execute("INSERT INTO final_roster VALUES (?,?,?,?)",
                           (rid, a["staff_id"], a["day"], a["shift"]))
            db.audit(user["email"], "generate_roster", rid)
    return {"id": ids[selected], **results[selected]}

@app.get("/api/rosters")
def roster_list(user=User):
    with connect() as db:
        if user["role"] in ("Admin",*OP):
            records=db.all("SELECT id,start_day,end_day,status,created_at,result FROM roster_runs ORDER BY created_at DESC,id DESC LIMIT 50")
        else:
            if user["role"]!="Staff" or not user["staff_id"]:raise HTTPException(403,"A linked clinical staff account is required.")
            records=db.all("SELECT DISTINCT r.id,r.start_day,r.end_day,r.status,r.created_at,r.result FROM roster_runs r JOIN final_roster f ON f.run_id=r.id WHERE r.status='Published' AND f.staff_id=? ORDER BY r.created_at DESC LIMIT 50",(user["staff_id"],))
    items = []
    for r in records:
        data = json.loads(r["result"])
        record={k: v for k, v in r.items() if k != "result"}
        if user["role"] in ("Admin",*OP):
            record.update(coverage_pct=data["coverage_pct"],solver_name=data.get("solver_name","Legacy SciPy MILP"))
        items.append(record)
    return items
@app.get("/api/rosters/{rid}")
def roster_detail(rid:str,user=User):
    with connect() as db:
        r=db.one("SELECT * FROM roster_runs WHERE id=?",(rid,))
        if not r: raise HTTPException(404,"Roster not found.")
        data=json.loads(r["result"])
        if user["role"] not in ("Admin",*OP):
            if user["role"]!="Staff" or r["status"]!="Published" or not user["staff_id"]:raise HTTPException(403,"Not accessible.")
            personal=[a for a in data["assignments"] if a["staff_id"]==user["staff_id"]]
            if not personal:raise HTTPException(403,"Not accessible.")
            data={"assignments":personal}
        else:data["stale"]=r["input_hash"]!=roster_inputs(db,date.fromisoformat(r["start_day"]))[3] if r["status"]=="Draft" else False
    return {"id":rid,"start_day":r["start_day"],"end_day":r["end_day"],"status":r["status"],**data}
@app.post("/api/rosters/{rid}/publish")
def publish(rid:str,user=User):
    permit(user,*OP)
    with connect(write=True) as db:
        r=db.one("SELECT * FROM roster_runs WHERE id=?",(rid,))
        if not r:raise HTTPException(404,"Roster not found.")
        if r["status"]!="Draft" or not json.loads(r["result"])["publishable"]:raise HTTPException(409,"Only complete draft rosters may be published.")
        if roster_inputs(db,date.fromisoformat(r["start_day"]))[3]!=r["input_hash"]:raise HTTPException(409,"Planning inputs changed; regenerate the draft.")
        if db.one("SELECT id FROM roster_runs WHERE status='Published' AND start_day<=? AND end_day>=?",(r["end_day"],r["start_day"])):
            raise HTTPException(409,"Another published roster overlaps. Archive it before publishing.")
        db.execute("UPDATE roster_runs SET status='Published' WHERE id=?",(rid,))
        db.audit(user["email"],"publish_roster",rid)
    return {"ok":True}
@app.post("/api/rosters/{rid}/archive")
def archive(rid:str,user=User):
    permit(user,*OP)
    with connect(write=True) as db:
        if not db.one("SELECT id FROM roster_runs WHERE id=?",(rid,)):raise HTTPException(404,"Roster not found.")
        db.execute("UPDATE roster_runs SET status='Archived' WHERE id=?",(rid,))
        db.audit(user["email"],"archive_roster",rid)
    return {"ok":True}

class Plan(BaseModel):
    patients:int=Field(ge=0,le=10000000)
    capacities:list[float]=Field(min_length=4,max_length=4)
    hours:list[float]=Field(min_length=4,max_length=4)
    minimum:list[int]=Field(min_length=4,max_length=4)
    weights:list[float]=Field(min_length=4,max_length=4)
    budget:float=Field(ge=0,le=10000000)
@app.post("/api/workforce")
def workforce(p:Plan,user=User):
    permit(user,*OP,"Finance")
    import math
    if any(not math.isfinite(v) or v<=0 or v>1000000 for v in p.capacities+p.hours+p.weights) or any(x<0 or x>1000 for x in p.minimum):raise HTTPException(422,"Invalid planning parameters.")
    with connect(write=True) as db:
        active=db.all("SELECT role,COUNT(*) AS n FROM staff_profiles WHERE active=1 GROUP BY role")
        counts={r["role"]:r["n"] for r in active}
        result=workforce_plan(p.patients,[counts.get(r,0) for r in ROLES],p.capacities,p.hours,p.minimum,p.weights,p.budget)
        result["inputs"]=p.model_dump()
        db.execute("INSERT INTO operational_state VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",("workforce_plan",dump(result)))
        db.audit(user["email"],"workforce_plan","scenario")
    return result
@app.get("/api/workforce")
def workforce_latest(user=User):
    permit(user,*OP,"Finance")
    with connect() as db:
        r=db.one("SELECT value FROM operational_state WHERE key=?",("workforce_plan",))
        return json.loads(r["value"]) if r else None

class Appointment(BaseModel):
    patient_ref:str=Field(min_length=1,max_length=80)
    day:date
    time_slot:time
    doctor_id:str
    nurse_id:str|None=None
    type:str=Field(min_length=1,max_length=80)
class AppointmentStatus(BaseModel):
    status:Literal["Scheduled","Checked in","Completed","Cancelled"]

APPT_MANAGERS=("Admin",*OP,"Reception")
APPT_SELECT="""SELECT a.*,d.name AS doctor_name,n.name AS nurse_name FROM appointments a
               JOIN staff_profiles d ON d.id=a.doctor_id LEFT JOIN staff_profiles n ON n.id=a.nurse_id"""
def appointment_scope(user):
    if user["role"] in APPT_MANAGERS: return "",()
    if user["staff_id"] and user["role"]=="Staff" and user["staff_role"] in ("Doctor","Nurse"):
        return (" WHERE a.doctor_id=?" if user["staff_role"]=="Doctor" else " WHERE a.nurse_id=?"),(user["staff_id"],)
    raise HTTPException(403,"Appointments are available only to reception, authorized planners and assigned clinicians.")

def appointment_rows(db,user):
    where,params=appointment_scope(user)
    return db.all(APPT_SELECT+where+" ORDER BY a.day DESC,a.time_slot,a.id",params)

def validate_providers(db,p):
    if not db.one("SELECT id FROM staff_profiles WHERE id=? AND role='Doctor' AND active=1",(p.doctor_id,)):
        raise HTTPException(422,"Select an active doctor.")
    if p.nurse_id and not db.one("SELECT id FROM staff_profiles WHERE id=? AND role='Nurse' AND active=1",(p.nurse_id,)):
        raise HTTPException(422,"Select an active nurse.")

@app.get("/api/appointment-providers")
def appointment_providers(user=User):
    permit(user,*OP,"Reception")
    with connect() as db:
        return db.all("SELECT id,name,role FROM staff_profiles WHERE active=1 AND role IN ('Doctor','Nurse') ORDER BY role,name")

@app.get("/api/appointments")
def appt_list(user=User):
    with connect() as db: return appointment_rows(db,user)

@app.post("/api/appointments")
def appt_add(p:Appointment,user=User):
    permit(user,*OP,"Reception")
    aid=uid()
    with connect(write=True) as db:
        validate_providers(db,p)
        db.execute("""INSERT INTO appointments (id,patient_ref,day,time_slot,doctor_id,type,status,nurse_id)
                       VALUES (?,?,?,?,?,?,?,?)""",
                   (aid,p.patient_ref,p.day.isoformat(),p.time_slot.strftime("%H:%M"),p.doctor_id,p.type,"Scheduled",p.nurse_id or None))
        db.audit(user["email"],"appointment_create",aid)
    return {"id":aid}

@app.put("/api/appointments/{aid}")
def appt_edit(aid:str,p:Appointment,user=User):
    permit(user,*OP,"Reception")
    with connect(write=True) as db:
        old=db.one("SELECT status FROM appointments WHERE id=?",(aid,))
        if not old:raise HTTPException(404,"Appointment not found.")
        if old["status"]!="Scheduled":raise HTTPException(409,"Only scheduled visits can be rescheduled or reassigned.")
        validate_providers(db,p)
        db.execute("""UPDATE appointments SET patient_ref=?,day=?,time_slot=?,doctor_id=?,type=?,nurse_id=? WHERE id=?""",
                   (p.patient_ref,p.day.isoformat(),p.time_slot.strftime("%H:%M"),p.doctor_id,p.type,p.nurse_id or None,aid))
        db.audit(user["email"],"appointment_edit",aid)
    return {"ok":True}

@app.patch("/api/appointments/{aid}")
def appt_update(aid:str,p:AppointmentStatus,user=User):
    permit(user,*OP,"Reception")
    with connect(write=True) as db:
        old=db.one("SELECT status FROM appointments WHERE id=?",(aid,))
        if not old:raise HTTPException(404,"Appointment not found.")
        allowed={"Scheduled":{"Checked in","Completed","Cancelled"},"Checked in":{"Completed","Cancelled"}}
        if p.status!=old["status"] and p.status not in allowed.get(old["status"],set()):
            raise HTTPException(409,"Invalid visit status transition.")
        db.execute("UPDATE appointments SET status=? WHERE id=?",(p.status,aid))
        db.audit(user["email"],"appointment_status",aid)
    return {"ok":True}

def personal_shifts(db,user,start,end):
    if user["role"]!="Staff" or not user["staff_id"]:
        raise HTTPException(403,"A linked clinical staff account is required.")
    return db.all("""SELECT f.day,f.shift,r.id AS roster_id FROM final_roster f
                   JOIN roster_runs r ON r.id=f.run_id WHERE r.status='Published'
                   AND f.staff_id=? AND f.day BETWEEN ? AND ? ORDER BY f.day,f.shift""",
                  (user["staff_id"],start.isoformat(),end.isoformat()))

@app.get("/api/my-schedule")
def my_schedule(start:date|None=None,user=User):
    start=start or date.today()
    end=start+timedelta(days=6)
    with connect() as db:
        return {"start_day":start.isoformat(),"end_day":end.isoformat(),"assignments":personal_shifts(db,user,start,end)}

@app.get("/api/portal")
def portal(user=User):
    today=date.today()
    with connect() as db:
        result={"user":user,"today":today.isoformat(),"unread":db.one(
            "SELECT COUNT(*) AS n FROM emails WHERE receiver_email=? AND is_read=0",(user["email"],))["n"]}
        if user["role"]=="Staff":
            result["profile"]=db.one("""SELECT employee_id,role,skill_level,day_off,shift_preference,max_shifts
                                        FROM staff_profiles WHERE id=?""",(user["staff_id"],))
            result["shifts"]=personal_shifts(db,user,today,today+timedelta(days=13))
            if user["staff_role"] in ("Doctor","Nurse"):
                where,params=appointment_scope(user)
                result["appointments"]=db.all(APPT_SELECT+where+" AND a.day>=? AND a.day<=? ORDER BY a.day,a.time_slot LIMIT 100",
                                                (*params,today.isoformat(),(today+timedelta(days=13)).isoformat()))
        elif user["role"]=="Reception":
            result["visits"]=db.all(APPT_SELECT+" WHERE a.day=? ORDER BY a.time_slot,a.id",(today.isoformat(),))
            result["upcoming"]=db.one("SELECT COUNT(*) AS n FROM appointments WHERE day>? AND status='Scheduled'",(today.isoformat(),))["n"]
            result["providers"]=db.all("SELECT role,COUNT(*) AS count FROM staff_profiles WHERE active=1 AND role IN ('Doctor','Nurse') GROUP BY role")
        elif user["role"]=="HR":
            result["staff"]=db.all("SELECT role,COUNT(*) AS count FROM staff_profiles WHERE active=1 GROUP BY role")
            result["pipeline"]=db.all("SELECT status,COUNT(*) AS count FROM candidates GROUP BY status")
        elif user["role"]=="Finance":
            result["pipeline"]=db.all("SELECT status,COUNT(*) AS count FROM candidates WHERE status IN ('Shortlisted','Compensation approved','Hired') GROUP BY status")
            row=db.one("SELECT value FROM operational_state WHERE key='workforce_plan'")
            result["plan"]=json.loads(row["value"]) if row else None
        return result

class Candidate(BaseModel):
    email:str=Field(min_length=3,max_length=254)
    name:str=Field(min_length=1,max_length=120)
    role:Role
    seniority:Literal["Senior","Junior"]="Junior"
class CandidateStatus(BaseModel):
    status:Literal["Shortlisted","Rejected","Hired"]
class Compensation(BaseModel):
    salary:float=Field(ge=0,le=100000000)
    allowances:float=Field(ge=0,le=100000000)
@app.get("/api/candidates")
def candidates(user=User):
    permit(user,"HR","Finance")
    with connect() as db:return db.all("SELECT * FROM candidates ORDER BY name")
@app.post("/api/candidates")
def candidate_add(p:Candidate,user=User):
    permit(user,"HR")
    if "@" not in p.email:raise HTTPException(422,"Valid email required.")
    with connect(write=True) as db:
        db.execute("INSERT INTO candidates VALUES (?,?,?,?,?,?,?)",(p.email.strip().lower(),p.name,p.role,p.seniority,"Applied",0,0))
        db.audit(user["email"],"candidate_create",p.email)
    return {"ok":True}
@app.patch("/api/candidates/{email}/status")
def candidate_status(email:str,p:CandidateStatus,user=User):
    permit(user,"HR")
    with connect(write=True) as db:
        r=db.one("SELECT * FROM candidates WHERE email=?",(email,))
        if not r:raise HTTPException(404,"Candidate not found.")
        allowed={"Applied":["Shortlisted","Rejected"],"Shortlisted":["Rejected"],"Compensation approved":["Hired","Rejected"]}
        if p.status not in allowed.get(r["status"],[]):raise HTTPException(409,"Invalid hiring transition. Finance must approve compensation before hire.")
        if p.status=="Hired":
            sid=uid()
            db.execute("INSERT INTO staff_profiles VALUES (?,?,?,?,?,?,?,?,?)",(sid,r["name"],"HR-"+sid[:10],r["role"],r["seniority"],"None","None",5,1))
        db.execute("UPDATE candidates SET status=? WHERE email=?",(p.status,email))
        db.audit(user["email"],"candidate_status",email)
    return {"ok":True}
@app.patch("/api/candidates/{email}/compensation")
def candidate_pay(email:str,p:Compensation,user=User):
    permit(user,"Finance")
    with connect(write=True) as db:
        r=db.one("SELECT status FROM candidates WHERE email=?",(email,))
        if not r:raise HTTPException(404,"Candidate not found.")
        if r["status"] not in ("Shortlisted","Compensation approved") or p.salary<=0:raise HTTPException(409,"Shortlist candidate and specify positive salary first.")
        db.execute("UPDATE candidates SET salary=?,allowances=?,status='Compensation approved' WHERE email=?",(p.salary,p.allowances,email))
        db.audit(user["email"],"compensation_approve",email)
    return {"ok":True}
class Account(BaseModel):
    email:str=Field(min_length=3,max_length=254)
    name:str=Field(min_length=1,max_length=120)
    password:str=Field(min_length=8,max_length=15)
    role:Access
    staff_id:str|None=None
@app.get("/api/users")
def users(user=User):
    with connect() as db:
        if user["role"]=="Admin":return db.all("SELECT email,name,role,staff_id,active FROM user_accounts ORDER BY name")
        return db.all("SELECT email,name,role FROM user_accounts WHERE active=1 ORDER BY name")
@app.post("/api/users")
def users_add(p:Account,user=User):
    permit(user)
    if "@" not in p.email or (p.role=="Staff") != bool(p.staff_id):raise HTTPException(422,"A valid email is required; only Staff accounts must link to an active staff profile.")
    with connect(write=True) as db:
        if p.staff_id and (not db.one("SELECT id FROM staff_profiles WHERE id=? AND active=1",(p.staff_id,)) or db.one("SELECT email FROM user_accounts WHERE staff_id=?",(p.staff_id,))):raise HTTPException(422,"Select an active, unlinked staff member.")
        db.execute("INSERT INTO user_accounts VALUES (?,?,?,?,?,?)",(p.email.strip().lower(),p.name,hash_password(p.password),p.role,p.staff_id,1))
        db.audit(user["email"],"account_create",p.email)
    return {"ok":True}
class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1,max_length=256)
    new_password: str = Field(min_length=8,max_length=15)

@app.post("/api/account/password")
def change_password(p:PasswordChange,response:Response,user=User):
    if p.current_password==p.new_password:
        raise HTTPException(422,"Choose a different password.")
    with connect(write=True) as db:
        record=db.one("SELECT password_hash FROM user_accounts WHERE email=? AND active=1",(user["email"],))
        if not record or not verify_password(p.current_password,record["password_hash"]):
            raise HTTPException(403,"Current password is incorrect.")
        db.execute("UPDATE user_accounts SET password_hash=? WHERE email=?",(hash_password(p.new_password),user["email"]))
        db.execute("DELETE FROM sessions WHERE email=?",(user["email"],))
        db.audit(user["email"],"password_change","account")
    response.delete_cookie("medishift_session",path="/",httponly=True,secure=os.getenv("COOKIE_SECURE","1" if POSTGRES else "0")=="1",samesite="strict")
    return {"ok":True}

class AccountStatus(BaseModel):
    active: bool

@app.patch("/api/users/{email}/status")
def account_status(email:str,p:AccountStatus,user=User):
    permit(user)
    email=email.strip().lower()
    if email==user["email"]:
        raise HTTPException(409,"You cannot deactivate or change your own account status.")
    with connect(write=True) as db:
        record=db.one("SELECT email FROM user_accounts WHERE email=?",(email,))
        if not record: raise HTTPException(404,"Account not found.")
        db.execute("UPDATE user_accounts SET active=? WHERE email=?",(int(p.active),email))
        if not p.active: db.execute("DELETE FROM sessions WHERE email=?",(email,))
        db.audit(user["email"],"account_status",email)
    return {"ok":True}

class Message(BaseModel):
    receiver_email:str=Field(min_length=3,max_length=254)
    subject:str=Field(min_length=1,max_length=160)
    body:str=Field(min_length=1,max_length=4000)
@app.get("/api/messages")
def messages(user=User):
    with connect() as db:
        return db.all("SELECT * FROM emails WHERE receiver_email=? OR sender_email=? ORDER BY created_at DESC,id DESC",(user["email"],user["email"]))
@app.post("/api/messages")
def message_send(p:Message,user=User):
    with connect(write=True) as db:
        if not db.one("SELECT email FROM user_accounts WHERE email=? AND active=1",(p.receiver_email,)):raise HTTPException(422,"Recipient not found.")
        mid=uid()
        db.execute("INSERT INTO emails VALUES (?,?,?,?,?,?,?)",(mid,user["email"],p.receiver_email,p.subject,p.body,now(),0))
        db.audit(user["email"],"message_send",mid)
    return {"id":mid}
@app.post("/api/messages/{mid}/read")
def message_read(mid:str,user=User):
    with connect(write=True) as db:
        if not db.one("SELECT id FROM emails WHERE id=? AND receiver_email=?",(mid,user["email"])):raise HTTPException(404,"Message not found.")
        db.execute("UPDATE emails SET is_read=1 WHERE id=?",(mid,))
    return {"ok":True}
@app.get("/api/audit")
def audit(user=User):
    permit(user)
    with connect() as db:return db.all("SELECT * FROM audit_log ORDER BY created_at DESC,id DESC LIMIT 100")
@app.get("/api/dashboard")
def dashboard(user=User):
    permit(user,*OP)
    with connect() as db:
        staff=db.all("SELECT role,COUNT(*) AS count FROM staff_profiles WHERE active=1 GROUP BY role")
        hist=db.all("SELECT * FROM historical_inflow ORDER BY day DESC LIMIT 35")
        r=db.one("SELECT * FROM roster_runs WHERE status!='Archived' ORDER BY created_at DESC,id DESC LIMIT 1")
        f=db.one("SELECT * FROM forecast_runs ORDER BY created_at DESC,id DESC LIMIT 1")
        n=db.one("SELECT COUNT(*) AS n FROM appointments WHERE status='Scheduled'")["n"]
        fc=json.loads(f["result"]) if f else None
        if fc:
            history=db.all("SELECT * FROM historical_inflow ORDER BY day")
            fc["stale"]=fc.get("forecast_version")!=FORECAST_VERSION or fc.get("history_hash")!=hashlib.sha256(dump(history).encode()).hexdigest()
        rd=json.loads(r["result"]) if r else None
        return {"staff":staff,"history":list(reversed(hist)),"appointments":n,
                "forecast":fc,"roster":({"id":r["id"],"status":r["status"],"start_day":r["start_day"],"end_day":r["end_day"],"coverage_pct":rd["coverage_pct"],"filled":rd["filled"],"total_required":rd["total_required"],"gaps":rd["gaps"]} if r else None)}
