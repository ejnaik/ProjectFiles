"""Regression tests for actual estimators and temporal leakage."""
from datetime import date, timedelta
import math
import random
import unittest
from unittest.mock import patch

from app.ml import BASE_MODELS, MODEL_NAMES, forecast


def observations(n=140):
    rng = random.Random(2026)
    start = date(2026, 8, 9)
    rows = []
    for i in range(n):
        day = start + timedelta(days=i)
        count = round(110 + .18*i + [16,10,5,8,14,-19,-28][day.weekday()]
                      + 6*math.sin(i/12) + rng.gauss(0,6))
        rows.append({"day": day.isoformat(), "patient_count": count, "source": "Synthetic demo"})
    return rows


class ForecastBenchmarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = observations()
        cls.result = forecast(cls.rows)

    def test_actual_model_candidates(self):
        result = self.result
        self.assertEqual(set(m["model"] for m in result["metrics"]), set(MODEL_NAMES))
        self.assertEqual(len(BASE_MODELS), 6)
        for name in ("XGBoost", "LightGBM", "SARIMA"):
            row = next(m for m in result["metrics"] if m["model"] == name)
            self.assertEqual(row["status"], "eligible")
            self.assertEqual(row["validation_days"], 21)
            self.assertIsNotNone(row["mae"])
            self.assertTrue(all(name in point["components"] for point in result["points"]))
        self.assertTrue(all(p["lower"] <= p["prediction"] <= p["upper"] for p in result["points"]))
        self.assertEqual(result["metrics"][0]["model"], result["selected_model"])

    def test_holdout_does_not_select_model(self):
        changed = [dict(r) for r in self.rows]
        for row in changed[-7:]:
            row["patient_count"] += 7
        result = forecast(changed)
        self.assertEqual(result["selected_model"], self.result["selected_model"])
        self.assertEqual(result["metrics"], self.result["metrics"])
        self.assertEqual(result["holdout"]["points"][0]["actual"],
                         self.result["holdout"]["points"][0]["actual"] + 7)
        self.assertEqual([p["prediction"] for p in result["holdout"]["points"]],
                         [p["prediction"] for p in self.result["holdout"]["points"]])
        for fold in result["validation_folds"]:
            self.assertLess(fold["training_end"], fold["test_start"])
            self.assertLess(fold["test_end"], result["holdout"]["start_day"])

    def test_failure_is_not_silently_substituted(self):
        with patch("app.ml.sarima_horizon", side_effect=ValueError("SARIMA did not converge")):
            result = forecast(self.rows)
        by_name = {m["model"]: m for m in result["metrics"]}
        for name in ("SARIMA", "Six-model ensemble"):
            self.assertEqual(by_name[name]["status"], "unavailable")
            self.assertIsNone(by_name[name]["mae"])
            self.assertNotEqual(result["selected_model"], name)
            self.assertIn(name, result["full_fit_failures"])
            self.assertNotIn(name, result["points"][0]["components"])

    def test_minimum_history(self):
        result = forecast(observations(56))
        self.assertEqual(result["history_count"], 56)
        self.assertEqual(len(result["points"]), 7)
        self.assertEqual(result["validation_days"], 21)
        self.assertEqual(result["holdout"]["days"], 7)


    def test_imputed_tail_does_not_select_or_evaluate_models(self):
        extended=[dict(r) for r in self.rows]
        last=date.fromisoformat(extended[-1]["day"])
        extended.extend({"day":(last+timedelta(days=i)).isoformat(),"patient_count":500+i*3,"source":"Synthetic imputed"} for i in range(1,8))
        result=forecast(extended)
        self.assertEqual(result["metrics"],self.result["metrics"])
        self.assertEqual(result["holdout"],self.result["holdout"])
        self.assertEqual(result["imputed_days"],7)
        self.assertEqual(result["validation_history_end"],self.rows[-1]["day"])
        self.assertEqual(result["history_end"],extended[-1]["day"])
