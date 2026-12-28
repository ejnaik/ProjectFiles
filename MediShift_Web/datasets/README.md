# Synthetic portfolio data

The project owner confirmed that the supplied staff and shift datasets are synthetic.
The source files are represented as CSV with original values preserved. The missing
period 2026-08-06 through 2026-12-28 (145 complete days / 435 shifts) is explicitly
labeled `Synthetic imputed`; it is not historical fact. Weather and holiday/event
flags for that period are simulated from seasonal historical analogues.

- `shift_2023.csv`–`shift_2026.csv`: 3,723 three-shift records, 1,241 complete days.
- `staff_portfolio.csv`: all 325 synthetic staff records, including original IDs, roles,
  seniorities, registration status, salary and allowances.
- `scripts/prepare_portfolio_data.py`: deterministic conditional Ridge + joint
  residual bootstrap imputation (seed 20261229).

The Docker build fits the application's forecasting candidates on these daily totals.
Model selection and holdout evaluation use only uninterrupted non-imputed observations.
The final future forecast is fitted to the full scenario series. It is a portfolio
simulation, not clinical evidence. On opted-in non-demo deployment with
`PORTFOLIO_DATA_IMPORT=1`, startup loads source records, aggregate history, and the
pretrained forecast if the existing SQL history matches the forecast's digest.
Existing operational data and accounts are not overwritten. The four original
demonstration clinical profiles are retained. For the optimizer, HOD/Senior are mapped
to Senior and Mid/Junior to Junior; original seniority remains in the source register.
