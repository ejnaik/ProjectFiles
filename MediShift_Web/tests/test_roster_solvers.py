"""Shared objective and hard-constraint parity across actual MILP / CP-SAT."""
from collections import Counter
from datetime import date, timedelta
import unittest
from unittest.mock import patch

from app.optimizer import (ROSTER_SOLVERS, SolverUnavailable, benchmark_rosters,
                           build_roster_model, solve_model, solve_roster)
from scripts.benchmark_rosters import synthetic_instance, START


def doctor(sid, senior=True, cap=5, active=1):
    return {"id": sid, "name": sid, "role": "Doctor", "skill_level": "Senior" if senior else "Junior",
            "max_shifts": cap, "shift_preference": "None", "day_off": "None", "active": active}


def req(day, shift, count=1, seniors=0, role="Doctor"):
    return {"day": day.isoformat(), "shift": shift, "role": role, "needed": count,
            "senior_needed": seniors}


class RosterSolverTests(unittest.TestCase):
    def test_exact_fractional_fairness_objective(self):
        staff = [doctor("a"), doctor("b"), doctor("c")]
        demands = [req(START, "Morning")]
        model = build_roster_model(staff, demands, START)
        self.assertEqual(model.scale, 3)
        for solver in ROSTER_SOLVERS:
            with self.subTest(solver=solver):
                r = solve_model(model, solver)
                self.assertTrue(r["publishable"])
                self.assertEqual(r["objective_units"], 4)
                self.assertAlmostEqual(r["objective_value"], 4 / 3, places=5)
                self.assertAlmostEqual(r["fairness_mean_absolute_deviation"], 4 / 9, places=4)
                self.assertEqual(r["optimality_gap"], 0)

    def test_actual_full_comparison(self):
        staff, demands = synthetic_instance(1)
        results, comparison = benchmark_rosters(staff, demands, START)
        self.assertEqual(set(results), set(ROSTER_SOLVERS))
        self.assertEqual(comparison["worker_count"], 1)
        self.assertEqual(comparison["staff_count"], 20)
        self.assertIn(comparison["recommended_solver"], ROSTER_SOLVERS)
        for r in results.values():
            self.assertTrue(r["publishable"])
            self.assertEqual(r["filled"], 56)
            self.assertEqual(r["senior_shortfall"], 0)
            self.assertEqual(len({(a["staff_id"], a["day"]) for a in r["assignments"]}), 56)
            self.assertLessEqual(max(Counter(a["staff_id"] for a in r["assignments"]).values()), 5)
            self.assertGreaterEqual(r["runtime_seconds"], 0)
            self.assertGreaterEqual(r["optimality_gap"], 0)
            self.assertLessEqual(r["best_bound"], r["objective_value"] + 1e-6)

    def test_senior_and_role_shortages(self):
        staff = [doctor("junior", senior=False), doctor("inactive", active=0)]
        demands = [req(START, "Morning", seniors=1), req(START, "Morning", role="Nurse")]
        for solver in ROSTER_SOLVERS:
            r = solve_roster(staff, demands, START, solver=solver)
            self.assertFalse(r["publishable"])
            self.assertEqual(r["filled"], 1)
            self.assertEqual(r["unfilled"], 1)
            self.assertEqual(r["senior_shortfall"], 1)
            self.assertEqual(r["assignments"][0]["staff_id"], "junior")

    def test_adjacent_published_rest_and_caps(self):
        next_day = START + timedelta(days=1)
        last_day = START + timedelta(days=6)
        staff = [doctor("a", cap=2)]
        demands = [req(START, "Morning"), req(next_day, "Night"),
                   req(next_day + timedelta(days=1), "Morning"), req(last_day, "Night")]
        boundary = [{"staff_id": "a", "day": (START-timedelta(days=1)).isoformat(), "shift": "Night"},
                    {"staff_id": "a", "day": (START+timedelta(days=7)).isoformat(), "shift": "Morning"}]
        for solver in ROSTER_SOLVERS:
            r = solve_roster(staff, demands, START, boundary, solver=solver)
            assigned = {(a["day"], a["shift"]) for a in r["assignments"]}
            self.assertNotIn((START.isoformat(), "Morning"), assigned)
            self.assertNotIn((last_day.isoformat(), "Night"), assigned)
            self.assertFalse({(next_day.isoformat(), "Night"),
                              ((next_day+timedelta(days=1)).isoformat(), "Morning")} <= assigned)
            self.assertEqual(r["filled"], 1)
            self.assertEqual(r["unfilled"], 3)
            self.assertFalse(r["publishable"])

    def test_failed_solver_explicitly_unavailable(self):
        with patch("app.optimizer._solve_cp_sat", side_effect=SolverUnavailable("No incumbent")):
            results, comparison = benchmark_rosters([doctor("a")], [req(START, "Morning")], START)
        self.assertEqual(set(results), {"milp"})
        self.assertEqual(comparison["recommended_solver"], "milp")
        failed = next(m for m in comparison["metrics"] if m["solver"] == "cp_sat")
        self.assertFalse(failed["available"])
        self.assertNotIn("coverage_pct", failed)

    def test_invalid_planning_window(self):
        with self.assertRaises(ValueError):
            build_roster_model([doctor("a")], [req(START - timedelta(days=1), "Morning")], START)
