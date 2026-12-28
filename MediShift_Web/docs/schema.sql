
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
 nurse_id TEXT REFERENCES staff_profiles(id),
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

-- Schema v2 (tracked by initialize() in app/db.py)
CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS ix_user_staff_unique ON user_accounts(staff_id) WHERE staff_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_roster_staff ON final_roster(staff_id,day);
CREATE INDEX IF NOT EXISTS ix_forecast_created ON forecast_runs(created_at);
CREATE INDEX IF NOT EXISTS ix_audit_created ON audit_log(created_at);

-- Release 1.5: additional appointment indexes (final schema).
CREATE UNIQUE INDEX IF NOT EXISTS ix_appointment_nurse_slot ON appointments(nurse_id,day,time_slot) WHERE nurse_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_appointment_doctor_day ON appointments(doctor_id,day);
