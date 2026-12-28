# Source migration and audit

## Archive scope

The uploaded Android Studio archive was opened, enumerated and CRC-checked for all 1,604 non-directory files without executing bundled binaries. The original downloadable v1.3.0 archive includes `original_archive_inventory.csv` (path, size, CRC and classification); the generated inventory is omitted from this source repository. The authored Kotlin files under app/src, Android manifest, Gradle dependency config, resource/theme files, tests, application metadata, and example environment configuration were examined. Packaged dependencies, generated build artifacts, IDE files and caches were inventoried and integrity-checked, not treated as application source or line-by-line code-reviewed. Machine-specific paths, bundled Windows venv, Gradle caches, generated app files and binaries were intentionally excluded from the web rewrite. No actual Room database export, measured inflow dataset, trained model or usable cloud credentials were included.

## Findings and feature map

| Original file / behavior | Finding | Web implementation |
|---|---|---|
| MainActivity.kt | Compose authentication; two tabs, dashboard and roster | Responsive HTML login and role-aware navigation, complete management pages |
| MediShiftViewModel.kt prepopulate | One test staff and plaintext test password | Labeled synthetic fixture, hashed demo credentials, production bootstrap secrets |
| Login in ViewModel + UserAccount.passwordPlain | Plaintext comparisons, local process state | PBKDF2, hashed server-side SQL sessions, 12h expiry, login throttling, role checks |
| runEnsembleForecasting() | Random number from 100–200 | Model fit on observed aggregate SQL data; chronological validation |
| runLocalORToolsSolver() | First staff assigned three fixed days | Shared integer roster formulation, SciPy MILP and OR-Tools CP-SAT, role eligibility, hours/rest, preferences, coverage deficits |
| OptimizationModels.kt ensemble | Handwritten recency/momentum/seasonal/anomaly formulas, not trained XGBoost or SARIMA | Actual Ridge, gradient boosting, XGBoost, LightGBM, SARIMA and seasonal naive; editable event sensitivity as a separate scenario |
| OptimizationModels.kt knapsack | Greedy weight/hour ratios; not guaranteed integer optimum | Bounded integer MILP, explicit infeasible result |
| OptimizationModels.kt staffing LP | Role arithmetic; may report unavailable staff as scheduled due to coerceAtLeast | Exact separable minimum-hours staffing counts if feasible; selected capped at available; shortages |
| Entities.kt and Room DAO | StaffProfile, ShiftRequirement, HistoricalInflow, FinalRosterItem, UserAccount, Appointment, Candidate, EmailMessage, OperationalState | SQL mapping with foreign keys and transactions; role-specific requirements/seniority; forecast versions, roster lifecycle, login throttling and audit records added |
| Repository.kt | Android Flow/DAO wrapper | REST endpoints and SQL adapter |
| AppDatabase.kt | Destructive migration fallback | Durable relational store; create-if-missing schema only, future versioned migrations recommended |
| UserAccount education/address fields | Defined but unused in app flow | Not collected in web prototype to reduce unnecessary sensitive data |
| Appointments | DAO defined, not surfaced in Android two-tab UI | Book visit reference and doctor, status management |
| Candidates | DAO for HR and compensation | Shortlist → finance approval → hire or reject; staff created transactionally |
| Emails | Inbox/sent/read DAO | Internal workspace inbox/sent/read |
| OperationalState | Forecast/roster/knapsack fields | Persisted forecast/roster versions and workforce scenario |
| Deep link medishift.ac.in/portal/register | Manifest only | Admin-based account provisioning; no external domain required |
| .env.example and metadata.json | Placeholder Gemini key / capability declaration | No Gemini dependency; ML/OR computed in Python. Secrets managed by deployment environment |
| Gradle libraries | Lists Firebase and other dependencies but no source integration found | Managed PostgreSQL option and container deployment example |
| Tests | Template/instrumented/screenshot checks, arithmetic sample | Automated API/algorithm integration suite |

## Changes requiring user review

- Daily patient-count series and all built-in staff/visits are synthetic, not extracted actual patients.
- Changed original mislabeled heuristics to actual trained models; v1.2 introduced XGBoost, LightGBM and SARIMA. v1.3 introduces an actual CP-SAT solver and dual-solver comparison.
- Chose 8-hour shifts, 11-hour modeled rest, role-specific configured coverage, five shifts/week default and draft/publication lifecycle. These are demonstration planning rules, not validated clinical or legal standards.
- Day-off/shift preferences are soft, as opposed to true unavailable days. No actual hospital unavailability feed exists in source.
- Replaced unused registration deep link with admin-created accounts; internal messaging stays internal. Staff names and appointments need approval before actual use.
- No real cloud account was accessed or external ML/LLM service used. A managed PostgreSQL/container design was chosen to keep SQL and backend functionality transferable.

See README and CLOUD_DEPLOYMENT for validation and limitations.
