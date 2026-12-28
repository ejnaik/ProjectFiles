"""Reproducible synthetic scale benchmark; run from the project root.

python -m scripts.benchmark_rosters --output docs/solver_scale_benchmark.json
No application database or sensitive data is accessed.
"""
import argparse
from datetime import date, timedelta
import json
from pathlib import Path
from statistics import median

import ortools
import scipy

from app.db import ROLES, SHIFTS
from app.optimizer import benchmark_rosters

START = date(2026, 12, 28)


def synthetic_instance(multiplier):
    staff = []
    for role, n in zip(ROLES, (6, 8, 3, 3)):
        for k in range(multiplier):
            for i in range(n):
                sid = f"{role}-{k}-{i}"
                staff.append({"id": sid, "name": sid, "role": role, "active": 1,
                              "skill_level": "Senior" if i % 2 == 0 else "Junior",
                              "day_off": ["Sunday", "Tuesday", "Friday", "None"][i % 4],
                              "shift_preference": SHIFTS[i % 3], "max_shifts": 5})
    req = []
    for i in range(7):
        day = (START + timedelta(days=i)).isoformat()
        for shift in SHIFTS:
            for role in ROLES:
                required = multiplier if role in ("Doctor", "Nurse") or shift == "Morning" else 0
                senior = multiplier if shift == "Morning" and role in ("Doctor", "Nurse") else 0
                req.append({"day": day, "shift": shift, "role": role, "needed": required,
                            "senior_needed": senior})
    return staff, req


def run(multipliers, repeats, limit):
    records, summary = [], []
    for multiplier in multipliers:
        staff, req = synthetic_instance(multiplier)
        per_size = []
        for i in range(repeats):
            order = ("milp", "cp_sat") if i % 2 == 0 else ("cp_sat", "milp")
            _, report = benchmark_rosters(staff, req, START, time_limit=limit, solver_order=order)
            report["trial"] = i + 1
            report["order"] = order
            per_size.append(report)
            print(f"{len(staff)} staff trial {i+1}: " +
                  ", ".join(f"{m['solver']} {m['runtime_seconds']:.3f}s / {m.get('coverage_pct','N/A')}%"
                            for m in report["metrics"]), flush=True)
        records.extend(per_size)
        for solver in ("milp", "cp_sat"):
            rows = [m for r in per_size for m in r["metrics"] if m["solver"] == solver]
            available = [m for m in rows if m["available"]]
            def med(field):
                v = [m[field] for m in available if m.get(field) is not None]
                return round(median(v), 6) if v else None
            summary.append({"staff_count": len(staff), "required": sum(r["needed"] for r in req),
                            "solver": solver, "trials": repeats, "incumbents": len(available),
                            "complete": sum(m["publishable"] for m in available),
                            "median_wall_seconds": round(median(m["runtime_seconds"] for m in rows), 6),
                            "median_coverage_pct": med("coverage_pct"),
                            "median_objective": med("objective_value"),
                            "median_gap": med("optimality_gap"),
                            "median_fairness_mad": med("fairness_mean_absolute_deviation"),
                            "median_preference_conflicts": med("shift_preference_violations"),
                            "median_senior_shortfall": med("senior_shortfall")})
    return {"fixture": "Synthetic replicated role-balanced demand; morning Doctor/Nurse senior minimums; 7 days.",
            "start": START.isoformat(), "time_limit_per_solver_seconds": limit, "repeats": repeats,
            "scipy_version": scipy.__version__, "ortools_version": ortools.__version__,
            "worker_count": 1, "summary": summary, "trials": records,
            "note": "Medians of three trials by default; failed trials included in wall-time median, excluded from solution metrics. Same host and alternating order; not a real hospital or statistical guarantee."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--multipliers", type=int, nargs="+", default=[1,2,4,6])
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--limit", type=float, default=3.0)
    parser.add_argument("--output", type=Path, default=Path("docs/solver_scale_benchmark.json"))
    args = parser.parse_args()
    if any(not 1 <= x <= 7 for x in args.multipliers) or not 1 <= args.repeats <= 10 or not 0.1 <= args.limit <= 60:
        parser.error("Multipliers 1..7, repeats 1..10 and time limit 0.1..60 required.")
    result = run(args.multipliers, args.repeats, args.limit)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")
    print("Saved", args.output)


if __name__ == "__main__":
    main()
