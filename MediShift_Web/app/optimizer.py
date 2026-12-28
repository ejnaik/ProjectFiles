"""Comparable integer roster solvers plus independent SciPy workforce planning."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
import math
from time import perf_counter
import warnings

import numpy as np
from ortools.sat.python import cp_model
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

from .db import ROLES, SHIFTS

ROSTER_SOLVERS = {"milp": "SciPy MILP (HiGHS)", "cp_sat": "OR-Tools CP-SAT"}
TIME_LIMIT = 8.0
RELATIVE_GAP = 0.01
REST_PAIRS = (("Evening", "Morning"), ("Night", "Morning"), ("Night", "Evening"))
ROSTER_MODEL_VERSION = "2"


class SolverUnavailable(ValueError):
    """Solver produced no suitable incumbent; never a fabricated schedule."""


@dataclass
class RosterModel:
    people: dict
    requirements: dict
    days: list
    assignment_index: dict
    gap_index: dict
    senior_index: dict
    deviations: dict
    scale: int
    costs: list
    upper: list
    constraints: list


def build_roster_model(staff, requirements, start, boundary=()):
    """One integer formulation, translated unchanged to both solver backends.

    Multiply target deviations by their role population, then scale all objective
    terms by the LCM of role populations. This preserves the original rational
    fairness objective exactly and makes CP-SAT's coefficients integral.
    """
    days = [(start + timedelta(days=i)).isoformat() for i in range(7)]
    req = {(r["day"], r["shift"], r["role"]): r for r in requirements if r["day"] in days}
    people = {s["id"]: s for s in staff if s.get("active", 1)}
    if not people or not req or not sum(r["needed"] for r in req.values()):
        raise ValueError("Add active staff and nonzero shift requirements for this seven-day window first.")
    if len(people) > 150:
        raise ValueError("Maximum 150 active staff supported by interactive demo.")
    group_size = Counter(s["role"] for s in people.values())
    role_demand = Counter()
    for key, r in req.items():
        role_demand[key[2]] += r["needed"]
    scale = math.lcm(*group_size.values())
    costs, upper, constraints = [], [], []
    idx, by_staff, by_day, by_slot = {}, defaultdict(list), defaultdict(list), defaultdict(list)

    def variable(cost, hi):
        j = len(costs)
        costs.append(int(cost))
        upper.append(int(hi))
        return j

    def constraint(values, lo=None, hi=None):
        constraints.append(({j: int(v) for j, v in values.items() if v}, lo, hi))

    for sid, s in people.items():
        for d in days:
            for h in SHIFTS:
                key = (d, h, s["role"])
                if req.get(key, {}).get("needed", 0) <= 0:
                    continue
                off = date.fromisoformat(d).strftime("%A") == s["day_off"]
                pref = s["shift_preference"] not in ("None", h)
                j = variable(scale * (4 * off + 2 * pref), 1)
                idx[(sid, d, h)] = j
                by_staff[sid].append(j)
                by_day[(sid, d)].append(j)
                by_slot[key].append((sid, j))

    gap_index, senior_index = {}, {}
    for key, r in req.items():
        if not r["needed"]:
            continue
        g = variable(100000 * scale, r["needed"])
        gap_index[key] = g
        constraint({**{j: 1 for _, j in by_slot[key]}, g: 1}, r["needed"], r["needed"])
        if r["senior_needed"]:
            g2 = variable(10000 * scale, r["senior_needed"])
            senior_index[key] = g2
            constraint({**{j: 1 for sid, j in by_slot[key]
                           if people[sid]["skill_level"] == "Senior"}, g2: 1},
                       lo=r["senior_needed"])

    previous_day = (start - timedelta(days=1)).isoformat()
    following_day = (start + timedelta(days=7)).isoformat()
    deviations = {}
    for sid, s in people.items():
        constraint({j: 1 for j in by_staff[sid]}, hi=s["max_shifts"])
        for d in days:
            constraint({j: 1 for j in by_day[(sid, d)]}, hi=1)
        for d1, d2 in zip(days, days[1:]):
            for h1, h2 in REST_PAIRS:
                a, b = idx.get((sid, d1, h1)), idx.get((sid, d2, h2))
                if a is not None and b is not None:
                    constraint({a: 1, b: 1}, hi=1)
        for prev in boundary:
            if prev["staff_id"] != sid:
                continue
            for a, b in REST_PAIRS:
                if prev["day"] == previous_day and prev["shift"] == a:
                    j = idx.get((sid, days[0], b))
                    if j is not None:
                        upper[j] = 0
                if prev["day"] == following_day and prev["shift"] == b:
                    j = idx.get((sid, days[-1], a))
                    if j is not None:
                        upper[j] = 0

        n = group_size[s["role"]]
        target_numerator = min(s["max_shifts"] * n, role_demand[s["role"]])
        dev = variable(scale // n, 7 * n)
        deviations[sid] = (dev, n, target_numerator)
        work = {j: n for j in by_staff[sid]}
        constraint({**work, dev: -1}, hi=target_numerator)
        constraint({**work, dev: 1}, lo=target_numerator)

    return RosterModel(people, req, days, idx, gap_index, senior_index, deviations,
                       scale, costs, upper, constraints)


def scipy_milp(c, *, integrality, bounds, constraints, time_limit=TIME_LIMIT, rel_gap=RELATIVE_GAP):
    # SciPy forwards this native HiGHS option; explicitly use one solver thread
    # in both adapters (also for workforce knapsack). Only suppress its known warning.
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message=r"Unrecognized options detected:.*threads", category=RuntimeWarning)
        return milp(c, integrality=integrality, bounds=bounds, constraints=constraints,
                    options={"time_limit": time_limit, "mip_rel_gap": rel_gap, "threads": 1})


def _solve_milp(model, time_limit):
    entries, lbs, ubs = [], [], []
    for i, (coeffs, lo, hi) in enumerate(model.constraints):
        entries.extend((i, j, v) for j, v in coeffs.items())
        lbs.append(-np.inf if lo is None else lo)
        ubs.append(np.inf if hi is None else hi)
    rr, cc, values = zip(*entries)
    matrix = coo_matrix((values, (rr, cc)), shape=(len(lbs), len(model.costs))).tocsc()
    # Use original objective units for numerical conditioning; equivalent to
    # the exact scaled objective used by CP-SAT.
    result = scipy_milp(np.asarray(model.costs, dtype=float) / model.scale,
                       integrality=np.ones(len(model.costs)),
                       bounds=Bounds(np.zeros(len(model.costs)), model.upper),
                       constraints=LinearConstraint(matrix, lbs, ubs),
                       time_limit=time_limit)
    if result.status not in (0, 1) or result.x is None:
        raise SolverUnavailable(f"MILP returned no feasible incumbent (status {result.status}).")
    x = np.asarray(result.x)
    rounded = np.rint(x)
    if not np.isfinite(x).all() or np.max(np.abs(x - rounded), initial=0) > 1e-4:
        raise SolverUnavailable("MILP returned nonintegral or non-finite values.")
    bound = getattr(result, "mip_dual_bound", None)
    return list(map(int, rounded)), bound, str(result.status)


def _solve_cp_sat(model, time_limit):
    cp = cp_model.CpModel()
    x = [cp.new_int_var(0, hi, f"x{j}") for j, hi in enumerate(model.upper)]
    for coeffs, lo, hi in model.constraints:
        expr = sum(v * x[j] for j, v in coeffs.items())
        if lo is not None and hi is not None and lo == hi:
            cp.add(expr == lo)
        else:
            if lo is not None:
                cp.add(expr >= lo)
            if hi is not None:
                cp.add(expr <= hi)
    cp.minimize(sum(c * v for c, v in zip(model.costs, x) if c))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit
    solver.parameters.relative_gap_limit = RELATIVE_GAP
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 42
    status = solver.solve(cp)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise SolverUnavailable(f"CP-SAT returned no feasible incumbent ({solver.status_name(status)}).")
    return [solver.value(v) for v in x], solver.best_objective_bound / model.scale, solver.status_name(status)


def _verify(model, values):
    """Independent exact integer verification shared by both solver adapters."""
    if len(values) != len(model.costs) or any(
        not isinstance(v, (int, np.integer)) or not 0 <= v <= hi
        for v, hi in zip(values, model.upper)
    ):
        raise SolverUnavailable("Solver incumbent failed integer bound verification.")
    for coeffs, lo, hi in model.constraints:
        value = sum(v * values[j] for j, v in coeffs.items())
        if (lo is not None and value < lo) or (hi is not None and value > hi):
            raise SolverUnavailable("Solver incumbent failed exact constraint verification.")


def solve_model(model, solver, time_limit=TIME_LIMIT):
    if solver not in ROSTER_SOLVERS:
        raise ValueError("Unsupported roster solver.")
    started = perf_counter()
    values, bound, raw_status = (_solve_milp if solver == "milp" else _solve_cp_sat)(model, time_limit)
    _verify(model, values)

    # Recompute all soft slacks from assignments (not arbitrary solver slack).
    scheduled, scheduled_by_slot, shifts_per_staff = [], defaultdict(list), Counter()
    for (sid, day, shift), j in model.assignment_index.items():
        if values[j]:
            s = model.people[sid]
            scheduled.append({"staff_id": sid, "name": s["name"], "role": s["role"],
                              "day": day, "shift": shift})
            scheduled_by_slot[(day, shift, s["role"])].append(sid)
            shifts_per_staff[sid] += 1
    gaps = []
    for key, j in model.gap_index.items():
        staff_ids = scheduled_by_slot[key]
        r = model.requirements[key]
        unfilled = r["needed"] - len(staff_ids)
        seniors = sum(model.people[sid]["skill_level"] == "Senior" for sid in staff_ids)
        senior_gap = max(0, r["senior_needed"] - seniors)
        values[j] = unfilled
        if key in model.senior_index:
            values[model.senior_index[key]] = senior_gap
        if unfilled or senior_gap:
            gaps.append({"day": key[0], "shift": key[1], "role": key[2],
                         "unfilled": unfilled, "senior_shortfall": senior_gap})
    fairness_sum = 0.0
    for sid, (j, n, target) in model.deviations.items():
        values[j] = abs(n * shifts_per_staff[sid] - target)
        fairness_sum += values[j] / n
    _verify(model, values)

    objective_units = sum(c * v for c, v in zip(model.costs, values))
    objective = objective_units / model.scale
    bound = min(objective, float(bound)) if bound is not None and math.isfinite(bound) else None
    relative_gap = max(0.0, (objective - bound) / max(1.0, abs(objective))) if bound is not None else None
    if relative_gap is not None and relative_gap <= 1e-9:
        status = "Proven optimum (within numerical precision)"
    elif relative_gap is not None and relative_gap <= RELATIVE_GAP + 1e-9:
        status = "Within configured optimality tolerance"
    else:
        status = "Verified feasible incumbent; optimality not established"
    total = sum(r["needed"] for r in model.requirements.values())
    off_count = sum(date.fromisoformat(a["day"]).strftime("%A") == model.people[a["staff_id"]]["day_off"]
                    for a in scheduled)
    pref_count = sum(model.people[a["staff_id"]]["shift_preference"] not in ("None", a["shift"])
                     for a in scheduled)
    workload = {}
    for role in ROLES:
        work = [shifts_per_staff[sid] for sid, s in model.people.items() if s["role"] == role]
        if work:
            workload[role] = {"staff": len(work), "min": min(work), "max": max(work),
                              "mean": round(sum(work) / len(work), 3)}
    return {
        "assignments": sorted(scheduled, key=lambda a: (a["day"], SHIFTS.index(a["shift"]), a["role"], a["name"])),
        "gaps": gaps, "total_required": total, "filled": len(scheduled),
        "coverage_pct": round(100 * len(scheduled) / total, 1), "publishable": not gaps,
        "unfilled": sum(g["unfilled"] for g in gaps),
        "senior_shortfall": sum(g["senior_shortfall"] for g in gaps),
        "day_off_violations": off_count, "shift_preference_violations": pref_count,
        "fairness_mean_absolute_deviation": round(fairness_sum / len(model.people), 5),
        "workload_by_role": workload, "staff_count": len(model.people),
        "solver": solver, "solver_name": ROSTER_SOLVERS[solver], "solver_status": status,
        "raw_solver_status": raw_status, "model_version": ROSTER_MODEL_VERSION,
        "objective_value": round(objective, 6), "objective_units": objective_units,
        "objective_scale": model.scale, "best_bound": round(bound, 6) if bound is not None else None,
        "optimality_gap": round(relative_gap, 6) if relative_gap is not None else None,
        "mip_gap": round(relative_gap, 6) if relative_gap is not None else None,  # legacy API alias
        "runtime_seconds": round(perf_counter() - started, 6),
        "time_limit_seconds": time_limit, "worker_count": 1,
        "hard_constraints": "Eligible role and active staff; coverage/senior shortfalls explicitly recorded; one shift/day; weekly shift cap; 11-hour rest including adjacent published shifts.",
    }


def solve_roster(staff, requirements, start, boundary=(), solver="milp", time_limit=TIME_LIMIT):
    return solve_model(build_roster_model(staff, requirements, start, boundary), solver, time_limit)


def benchmark_rosters(staff, requirements, start, boundary=(), time_limit=TIME_LIMIT, solver_order=("milp", "cp_sat")):
    """Run both engines sequentially on the same immutable shared formulation."""
    started = perf_counter()
    model = build_roster_model(staff, requirements, start, boundary)
    build_seconds = round(perf_counter() - started, 6)
    results, metrics = {}, []
    fields = ("solver", "solver_name", "solver_status", "raw_solver_status", "runtime_seconds",
              "staff_count", "total_required", "filled", "coverage_pct", "publishable", "unfilled",
              "senior_shortfall", "day_off_violations", "shift_preference_violations",
              "fairness_mean_absolute_deviation", "objective_value", "best_bound", "optimality_gap")
    if tuple(sorted(solver_order)) != tuple(sorted(ROSTER_SOLVERS)):
        raise ValueError("Benchmark must run each solver exactly once.")
    for solver in solver_order:
        name = ROSTER_SOLVERS[solver]
        started = perf_counter()
        try:
            result = solve_model(model, solver, time_limit)
            results[solver] = result
            metrics.append({**{k: result[k] for k in fields}, "available": True})
        except SolverUnavailable as exc:
            metrics.append({"solver": solver, "solver_name": name, "available": False,
                            "solver_status": str(exc), "runtime_seconds": round(perf_counter() - started, 6)})
    # Review the complete solution first; then minimize the same exact weighted
    # objective. Exact ties use runtime and a stable key. Never auto-publish.
    recommended = min(results, key=lambda s: (not results[s]["publishable"],
                    results[s]["objective_units"], results[s]["runtime_seconds"], s)) if results else None
    comparison = {"model_version": ROSTER_MODEL_VERSION, "time_limit_seconds": time_limit,
                  "relative_gap_tolerance": RELATIVE_GAP, "worker_count": 1,
                  "shared_model_build_seconds": build_seconds, "staff_count": len(model.people),
                  "variable_count": len(model.costs), "constraint_count": len(model.constraints),
                  "recommended_solver": recommended, "metrics": metrics,
                  "selection_rule": "Complete draft first; then lower exact shared weighted objective; runtime breaks objective ties. Human approval required.",
                  "runtime_note": "One sequential run per solver; wall time includes adapter construction, solve and verification, excludes shared model build. Timing may vary."}
    return results, comparison


def workforce_plan(patients, available, capacities, hours, minimum, weights, budget):
    """Two independent models: minimum-hours staff availability and bounded hour knapsack."""
    needed=np.array([max(minimum[i],math.ceil(patients/capacities[i])) for i in range(4)])
    avail=np.array(available)
    # Minimum hours with separable lower bounds has closed-form integer optimum if feasible.
    selected=np.minimum(needed,avail)
    shortage=np.maximum(needed-avail,0)
    # Independently maximize user-defined utility under hours cap, role minimums & availability.
    if np.any(avail<minimum) or np.dot(minimum,hours)>budget:
        knapsack={"status":"Infeasible: minimums exceed supply or hours cap","counts":None}
    else:
        res=scipy_milp(-np.array(weights,dtype=float),integrality=np.ones(4),
                 bounds=Bounds(minimum,avail),constraints=LinearConstraint(np.array([hours]),0,budget), rel_gap=0.0)
        if res.x is None: knapsack={"status":"No feasible solution","counts":None}
        else:
            n=np.rint(res.x).astype(int)
            knapsack={"status":"Optimal" if res.status==0 else "Feasible incumbent","counts":dict(zip(ROLES,map(int,n))),
                      "total_hours":float(np.dot(n,hours)),"utility":float(np.dot(n,weights))}
    return {"required":dict(zip(ROLES,map(int,needed))),"available":dict(zip(ROLES,map(int,avail))),
            "selected":dict(zip(ROLES,map(int,selected))),"shortage":dict(zip(ROLES,map(int,shortage))),
            "hours":float(np.dot(selected,hours)),"minimum_hours_feasible":bool(np.all(shortage==0)),"knapsack":knapsack,
            "note":"User-configured scenario parameters are illustrative planning assumptions, not clinical staffing standards."}
