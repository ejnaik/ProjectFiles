"""Portable SQL persistence; SQLite locally, PostgreSQL on cloud."""
import os, sqlite3, uuid, json, logging
from contextlib import contextmanager
from datetime import date, timedelta, datetime, timezone
from pathlib import Path
from .config import validate_settings, production

ROOT = Path(__file__).resolve().parents[1]
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{ROOT / 'data' / 'medishift.db'}")
POSTGRES = DATABASE_URL.startswith(("postgresql://", "postgres://"))
DEMO = os.getenv("MEDISHIFT_DEMO", "0" if POSTGRES else "1") == "1"
ROLES = ("Doctor", "Nurse", "Pharmacist", "Lab Tech")
SHIFTS = ("Morning", "Evening", "Night")
DEMO_PASSWORD = "DemoShift!2026"
# Representative synthetic accounts; the access role and linked staff profile
# together determine the portal. Never seeded in non-demo deployments.
DEMO_ACCOUNTS = (
    ("admin@medishift.demo", "Demo Administrator", "Admin", None, "Administrator"),
    ("operations@medishift.demo", "Demo Operations Manager", "Operations Manager", None, "Operations Manager"),
    ("reception@medishift.demo", "Demo Receptionist", "Reception", None, "Receptionist"),
    ("hr@medishift.demo", "Demo HR Manager", "HR", None, "HR Manager"),
    ("finance@medishift.demo", "Demo Finance Manager", "Finance", None, "Finance Manager"),
    ("doctor@medishift.demo", "Nisha Rao", "Staff", "s02", "Doctor"),
    ("nurse@medishift.demo", "Kabir Singh", "Staff", "s08", "Nurse"),
    ("pharmacist@medishift.demo", "Riya Bose", "Staff", "s15", "Pharmacist"),
    ("lab@medishift.demo", "Aman Jain", "Staff", "s18", "Lab Technician"),
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS staff_profiles (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, employee_id TEXT NOT NULL UNIQUE,
 role TEXT NOT NULL CHECK(role IN ('Doctor','Nurse','Pharmacist','Lab Tech')),
 skill_level TEXT NOT NULL CHECK(skill_level IN ('Senior','Junior')),
 day_off TEXT NOT NULL, shift_preference TEXT NOT NULL,
 max_shifts INTEGER NOT NULL CHECK(max_shifts BETWEEN 1 AND 7), active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS user_accounts (
 email TEXT PRIMARY KEY, name TEXT NOT NULL, password_hash TEXT NOT NULL,
 role TEXT NOT NULL, staff_id TEXT REFERENCES staff_profiles(id), active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS sessions (
 token_hash TEXT PRIMARY KEY, email TEXT NOT NULL REFERENCES user_accounts(email) ON DELETE CASCADE,
 expires_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS login_attempts (
 bucket TEXT PRIMARY KEY, failures INTEGER NOT NULL, retry_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS historical_inflow (
 day TEXT PRIMARY KEY, patient_count INTEGER NOT NULL CHECK(patient_count >= 0), source TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS shift_observations (
 source_id INTEGER NOT NULL, day TEXT NOT NULL, shift TEXT NOT NULL,
 patient_count INTEGER NOT NULL CHECK(patient_count>=0), weather TEXT NOT NULL,
 is_holiday INTEGER NOT NULL CHECK(is_holiday IN (0,1)), is_local_event INTEGER NOT NULL CHECK(is_local_event IN (0,1)),
 source TEXT NOT NULL, PRIMARY KEY(day,shift));
CREATE TABLE IF NOT EXISTS staff_source_records (
 source_id TEXT PRIMARY KEY, staff_id TEXT NOT NULL UNIQUE REFERENCES staff_profiles(id),
 name TEXT NOT NULL, email TEXT NOT NULL, original_role TEXT NOT NULL,
 seniority TEXT NOT NULL, status TEXT NOT NULL, salary REAL NOT NULL, allowances REAL NOT NULL);
CREATE TABLE IF NOT EXISTS shift_requirements (
 day TEXT NOT NULL, shift TEXT NOT NULL, role TEXT NOT NULL, needed INTEGER NOT NULL CHECK(needed >= 0),
 senior_needed INTEGER NOT NULL CHECK(senior_needed >= 0 AND senior_needed <= needed),
 PRIMARY KEY(day,shift,role));
CREATE TABLE IF NOT EXISTS forecast_runs (
 id TEXT PRIMARY KEY, created_at TEXT NOT NULL, history_end TEXT NOT NULL, result TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS roster_runs (
 id TEXT PRIMARY KEY, start_day TEXT NOT NULL, end_day TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('Draft','Published','Archived')), created_at TEXT NOT NULL,
 input_hash TEXT NOT NULL, result TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS final_roster (
 run_id TEXT NOT NULL REFERENCES roster_runs(id) ON DELETE CASCADE,
 staff_id TEXT NOT NULL REFERENCES staff_profiles(id), day TEXT NOT NULL, shift TEXT NOT NULL,
 PRIMARY KEY(run_id,staff_id,day));
CREATE TABLE IF NOT EXISTS appointments (
 id TEXT PRIMARY KEY, patient_ref TEXT NOT NULL, day TEXT NOT NULL, time_slot TEXT NOT NULL,
 doctor_id TEXT NOT NULL REFERENCES staff_profiles(id), type TEXT NOT NULL, status TEXT NOT NULL,
 UNIQUE(doctor_id,day,time_slot));
CREATE TABLE IF NOT EXISTS candidates (
 email TEXT PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL, seniority TEXT NOT NULL,
 status TEXT NOT NULL, salary REAL NOT NULL DEFAULT 0, allowances REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS emails (
 id TEXT PRIMARY KEY, sender_email TEXT NOT NULL REFERENCES user_accounts(email),
 receiver_email TEXT NOT NULL REFERENCES user_accounts(email), subject TEXT NOT NULL, body TEXT NOT NULL,
 created_at TEXT NOT NULL, is_read INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS operational_state (
 key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit_log (
 id TEXT PRIMARY KEY, actor TEXT NOT NULL, action TEXT NOT NULL, entity TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_roster_day ON final_roster(day);
CREATE INDEX IF NOT EXISTS ix_roster_status ON roster_runs(status,start_day,end_day);
CREATE INDEX IF NOT EXISTS ix_email_receiver ON emails(receiver_email,created_at);
CREATE INDEX IF NOT EXISTS ix_email_sender ON emails(sender_email,created_at);
CREATE INDEX IF NOT EXISTS ix_appointment_day ON appointments(day);
CREATE INDEX IF NOT EXISTS ix_session_expiry ON sessions(expires_at);
"""

def uid(): return uuid.uuid4().hex
def now(): return datetime.now(timezone.utc).isoformat(timespec="microseconds")
def dump(obj): return json.dumps(obj, separators=(",", ":"), sort_keys=True, allow_nan=False)

class DB:
    def __init__(self, conn): self.conn = conn
    def execute(self, sql, params=()):
        return self.conn.execute(sql.replace("?", "%s") if POSTGRES else sql, params)
    def all(self, sql, params=()): return [dict(x) for x in self.execute(sql, params).fetchall()]
    def one(self, sql, params=()):
        x = self.execute(sql, params).fetchone()
        return dict(x) if x is not None else None
    def audit(self, actor, action, entity):
        self.execute("INSERT INTO audit_log VALUES (?,?,?,?,?)", (uid(),actor,action,entity,now()))

@contextmanager
def connect(write=False):
    if POSTGRES:
        import psycopg
        from psycopg.rows import dict_row
        conn = psycopg.connect(DATABASE_URL.replace("postgres://","postgresql://",1), row_factory=dict_row,
                               connect_timeout=5, options="-c statement_timeout=30000 -c lock_timeout=10000")
    else:
        path=DATABASE_URL.removeprefix("sqlite:///")
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        conn=sqlite3.connect(path, timeout=20)
        conn.row_factory=sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=20000")
    try:
        if write:
            # A common transaction lock serializes mutations incl. roster publication.
            if POSTGRES: conn.execute("SELECT pg_advisory_xact_lock(619704)")
            else: conn.execute("BEGIN IMMEDIATE")
        else:
            if POSTGRES: conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            else: conn.execute("BEGIN")
        yield DB(conn)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally: conn.close()

def initialize():
    from .security import hash_password
    validate_settings(DATABASE_URL, DEMO)
    with connect(write=True) as db:
        for statement in SCHEMA.split(";"):
            if statement.strip(): db.execute(statement)
        db.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)")
        versions = {row["version"] for row in db.all("SELECT version FROM schema_migrations")}
        if versions - {1, 2, 3, 4}:
            raise RuntimeError("Database schema is newer than this application.")
        if 1 not in versions:
            db.execute("INSERT INTO schema_migrations VALUES (?,?)", (1, now()))
        if 2 not in versions:
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS ix_user_staff_unique ON user_accounts(staff_id) WHERE staff_id IS NOT NULL")
            db.execute("CREATE INDEX IF NOT EXISTS ix_roster_staff ON final_roster(staff_id,day)")
            db.execute("CREATE INDEX IF NOT EXISTS ix_forecast_created ON forecast_runs(created_at)")
            db.execute("CREATE INDEX IF NOT EXISTS ix_audit_created ON audit_log(created_at)")
            db.execute("INSERT INTO schema_migrations VALUES (?,?)", (2, now()))
        if 3 not in versions:
            db.execute("ALTER TABLE appointments ADD COLUMN nurse_id TEXT REFERENCES staff_profiles(id)")
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS ix_appointment_nurse_slot ON appointments(nurse_id,day,time_slot) WHERE nurse_id IS NOT NULL")
            db.execute("CREATE INDEX IF NOT EXISTS ix_appointment_doctor_day ON appointments(doctor_id,day)")
            db.execute("INSERT INTO schema_migrations VALUES (?,?)", (3, now()))
        if 4 not in versions:
            db.execute("INSERT INTO schema_migrations VALUES (?,?)", (4, now()))
        if production() and (db.one("SELECT key FROM operational_state WHERE key=?", ("demo_seeded",))
                or db.one("SELECT email FROM user_accounts WHERE email=?", ("admin@medishift.demo",))):
            raise RuntimeError("A demo database cannot be opened in production.")
        if not db.one("SELECT email FROM user_accounts LIMIT 1"):
            if DEMO:
                db.execute("INSERT INTO user_accounts VALUES (?,?,?,?,?,?)",
                           ("admin@medishift.demo","Demo Administrator",hash_password(DEMO_PASSWORD),"Admin",None,1))
            else:
                email=os.getenv("ADMIN_EMAIL","").strip().lower()
                password=os.getenv("ADMIN_PASSWORD","")
                if "@" not in email or len(password)<12 or (production() and (email.endswith(".test") or email.endswith(".demo") or password in {"replace_with_long_random_password","DemoShift!2026"})):
                    raise RuntimeError("First boot requires ADMIN_EMAIL and ADMIN_PASSWORD (12+ characters).")
                db.execute("INSERT INTO user_accounts VALUES (?,?,?,?,?,?)",
                           (email,"Administrator",hash_password(password),"Admin",None,1))
        # Explicit, one-time portfolio provisioning; no password is stored in source.
        portfolio_password = os.getenv("PORTFOLIO_ACCOUNTS_PASSWORD", "")
        if portfolio_password and not DEMO:
            provision_portfolio_accounts(db, hash_password, portfolio_password)
        if db.one("SELECT key FROM operational_state WHERE key=?", ("portfolio_accounts_seeded_v1",)):
            emails = [prefix+"@medishift.example" for prefix in
                      ("operations","reception","hr","finance","doctor","nurse","pharmacy","lab")]
            count = db.one("SELECT count(*) AS n FROM user_accounts WHERE active=1 AND email IN (?,?,?,?,?,?,?,?)", emails)["n"]
            logging.getLogger("uvicorn.error").info("Portfolio accounts ready: %d/8 active.", count)
        if not DEMO and os.getenv("PORTFOLIO_DATA_IMPORT")=="1":
            from .portfolio_data import import_portfolio
            import_portfolio(db)
        if DEMO and not db.one("SELECT key FROM operational_state WHERE key=?",("demo_seeded",)):
            seed(db)
            db.execute("INSERT INTO operational_state VALUES (?,?)",("demo_seeded","true"))
        if DEMO and not db.one("SELECT key FROM operational_state WHERE key=?",("demo_portals_seeded",)):
            seed_portals(db, hash_password)
            db.execute("INSERT INTO operational_state VALUES (?,?)",("demo_portals_seeded","true"))

def provision_portfolio_accounts(db, hash_password, password):
    """Provision eight demo identities once, only in an unused non-demo workspace."""
    logger = logging.getLogger("uvicorn.error")
    key = "portfolio_accounts_seeded_v1"
    if db.one("SELECT key FROM operational_state WHERE key=?", (key,)):
        return
    if not 8 <= len(password) <= 15:
        logger.warning("Portfolio provisioning skipped: password must be 8–15 characters.")
        return
    accounts = db.all("SELECT email, role, active FROM user_accounts")
    # Shared demonstration credentials must never open an existing operational database.
    if (len(accounts) != 1 or accounts[0]["role"] != "Admin" or not accounts[0]["active"]
        or any(db.one(f"SELECT 1 FROM {table} LIMIT 1") for table in
               ("staff_profiles", "appointments", "candidates", "historical_inflow",
                "shift_requirements", "forecast_runs", "roster_runs", "final_roster", "emails"))):
        logger.warning("Portfolio provisioning skipped: workspace is not empty. Admin must create accounts manually.")
        return
    identities = (
        ("operations", "Demo Operations Manager", "Operations Manager", None),
        ("reception", "Demo Receptionist", "Reception", None),
        ("hr", "Demo HR Manager", "HR", None),
        ("finance", "Demo Finance Manager", "Finance", None),
        ("doctor", "Demo Doctor", "Staff", "Doctor"),
        ("nurse", "Demo Nurse", "Staff", "Nurse"),
        ("pharmacy", "Demo Pharmacist", "Staff", "Pharmacist"),
        ("lab", "Demo Lab Technician", "Staff", "Lab Tech"),
    )
    for local, name, access, clinical_role in identities:
        staff_id = None
        if clinical_role:
            staff_id = uid()
            db.execute("INSERT INTO staff_profiles VALUES (?,?,?,?,?,?,?,?,?)",
                       (staff_id, name, "PORTFOLIO-"+local.upper(), clinical_role,
                        "Senior", "None", "None", 5, 1))
        email = local + "@medishift.example"
        db.execute("INSERT INTO user_accounts VALUES (?,?,?,?,?,?)",
                   (email, name, hash_password(password), access, staff_id, 1))
        db.audit(accounts[0]["email"], "portfolio_account_create", email)
    db.execute("INSERT INTO operational_state VALUES (?,?)", (key, now()))
    logger.info("Portfolio provisioning completed: eight demonstration accounts created.")

def seed(db):
    import random, math
    rng=random.Random(2026)
    today=date.today()
    start=today-timedelta(days=140)
    for i in range(140):
        d=start+timedelta(days=i)
        n=round(110+0.18*i+[16,10,5,8,14,-19,-28][d.weekday()]+6*math.sin(i/12)+rng.gauss(0,6))
        db.execute("INSERT INTO historical_inflow VALUES (?,?,?) ON CONFLICT(day) DO NOTHING",(d.isoformat(),max(0,n),"Synthetic demo"))
    names=[
      ("Doctor",["Aarav Mehta","Nisha Rao","Vikram Shah","Isha Sen","Rohan Bhat","Maya Das"]),
      ("Nurse",["Ananya Roy","Kabir Singh","Neha Gupta","Priya Nair","Tara Joshi","Dev Patel","Mira Paul","Sara Khan"]),
      ("Pharmacist",["Riya Bose","Adil Khan","Kavya Rao"]),
      ("Lab Tech",["Aman Jain","Leena Das","Arjun Sen"])]
    k=0
    for role,people in names:
        for i,name in enumerate(people):
            k+=1
            db.execute("INSERT INTO staff_profiles VALUES (?,?,?,?,?,?,?,?,?)",
                       (f"s{k:02}",name,f"MS-{k:03}",role,"Senior" if i%2==0 else "Junior",
                        ["Sunday","Tuesday","Friday","None"][i%4],SHIFTS[i%3],5,1))
    for i in range(7):
        d=(today+timedelta(days=i)).isoformat()
        for shift in SHIFTS:
            for role in ROLES:
                needed=int(role in ("Doctor","Nurse") or shift=="Morning")
                db.execute("INSERT INTO shift_requirements VALUES (?,?,?,?,?)",(d,shift,role,needed,0))
    db.execute("INSERT INTO candidates VALUES (?,?,?,?,?,?,?)",
               ("candidate@example.test","Demo Candidate","Nurse","Junior","Applied",0,0))
    db.execute("INSERT INTO appointments (id,patient_ref,day,time_slot,doctor_id,type,status) VALUES (?,?,?,?,?,?,?)",
               ("demo-visit","VISIT-001",today.isoformat(),"09:00","s01","Consultation","Scheduled"))

def seed_portals(db, hash_password):
    # Respect pre-existing accounts and staff links when upgrading a live demo.
    for email,name,access,staff_id,label in DEMO_ACCOUNTS[1:]:
        if db.one("SELECT email FROM user_accounts WHERE email=?", (email,)):
            continue
        if staff_id:
            profile=db.one("SELECT name,role FROM staff_profiles WHERE id=? AND active=1", (staff_id,))
            expected_role="Lab Tech" if label=="Lab Technician" else label
            if not profile or profile["role"]!=expected_role or db.one("SELECT email FROM user_accounts WHERE staff_id=?",(staff_id,)):
                continue
            name=profile["name"]
        db.execute("INSERT INTO user_accounts VALUES (?,?,?,?,?,?) ON CONFLICT DO NOTHING",
                   (email,name,hash_password(DEMO_PASSWORD),access,staff_id,1))
    # A separate shared visit demonstrates both clinical portals, preserving older bookings.
    if (db.one("SELECT id FROM staff_profiles WHERE id='s02' AND role='Doctor' AND active=1")
            and db.one("SELECT id FROM staff_profiles WHERE id='s08' AND role='Nurse' AND active=1")):
        db.execute("""INSERT INTO appointments (id,patient_ref,day,time_slot,doctor_id,type,status,nurse_id)
                    VALUES (?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING""",
                   ("demo-team-visit","VISIT-002",date.today().isoformat(),"10:30","s02","Consultation","Scheduled","s08"))
