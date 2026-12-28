# Database model

The original Room DAO/schema was mapped to portable, normalized SQL. All SQL values are bound using parameterized statements. Primary keys, foreign keys, check constraints, uniqueness and indexes enforce core integrity. SQLite is used for local development; PostgreSQL uses the same schema via psycopg. Date/time are stored as ISO strings for portability; timestamps in UTC, staff shifts in the hospital's intended local time. A production implementation should make hospital timezone explicit.

| SQL table | Purpose |
|---|---|
| staff_profiles | Employee identity, role, seniority, preferences, active status, max shifts |
| user_accounts | Workspace access, salted password hash, role, optional linked profile |
| sessions | Hash of random session token, user FK and expiry |
| login_attempts | Throttle repeated login failures |
| historical_inflow | One daily aggregate count per date, source provenance |
| shift_requirements | Composite date/shift/role key; total and senior minimum |
| forecast_runs | Created time, history cutoff, stored JSON results and source fingerprint |
| roster_runs | Seven-day run lifecycle, saved solver metrics, input hash |
| final_roster | Assignment rows per run, staff and day (one shift/day) |
| appointments | Non-identifying visit reference; doctor, optional assigned nurse, date/time, type and status |
| candidates | HR status and compensation plan |
| emails | Internal messaging with sender/recipient FK, timestamp and read status |
| operational_state | Persisted scenario results and demo initialization |
| audit_log | Actor, action, entity identifier, UTC timestamp |

Key relationships:
- staff_profiles 1 → many final_roster; roster_runs 1 → many final_roster.
- staff_profiles 1 → many appointments via doctor_id and optional nurse_id; user_accounts has a unique optional staff link.
- user_accounts 1 → many sessions; email sender/recipient references user_accounts.
- Forecast and roster JSON hold versioned results alongside normalized inputs and assignments.

## Example analytics SQL

These queries use only aggregate or operational data.

```sql
SELECT role, COUNT(*) AS active_staff
FROM staff_profiles WHERE active = 1
GROUP BY role ORDER BY active_staff DESC;

SELECT day, patient_count,
       AVG(patient_count) OVER (ORDER BY day ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) AS rolling_7d_mean
FROM historical_inflow ORDER BY day;

SELECT r.start_day, r.end_day, f.day, f.shift, s.role, COUNT(*) AS assigned
FROM final_roster f
JOIN roster_runs r ON r.id = f.run_id
JOIN staff_profiles s ON s.id = f.staff_id
WHERE r.status = 'Published'
GROUP BY r.start_day,r.end_day,f.day,f.shift,s.role ORDER BY f.day,f.shift,s.role;

SELECT status, role, COUNT(*) AS candidates
FROM candidates GROUP BY status,role;
```

Startup CREATE TABLE IF NOT EXISTS is suitable for this prototype, not a replacement for versioned schema migrations. Use a migration tool, restricted DB roles, database encryption, row/tenant scoping if needed and tested backups for production.

## Schema migrations

`schema_migrations` records versions 1, 2 and 3. Initialization is transactional and rejects unknown future versions. Version 3 adds a nullable nurse foreign key, an index for doctor/date lookup, and a unique non-null nurse/date/start-time index without replacing existing appointments. Version 2 adds a unique non-null staff account link and indexes for staff roster, audit and forecast queries. Back up existing databases before upgrading; duplicate linked profiles must be resolved before migration. PostgreSQL read transactions use repeatable-read read-only snapshots; write operations keep the existing advisory transaction lock.
