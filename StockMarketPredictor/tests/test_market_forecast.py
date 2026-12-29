import datetime as dt
import json
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from main import app
from data_store import symbols
import market_forecast as market


def daily_fixture(cutoff):
    # Fictional provider-shaped test observations, never returned by the live service.
    dates = pd.bdate_range(end=pd.Timestamp(cutoff), periods=325)
    rng = np.random.default_rng(121)
    close = 100 * np.exp(np.cumsum(rng.normal(.0004, .014, len(dates))))
    frame = pd.DataFrame(
        {"Open": close * .999, "High": close * 1.02, "Low": close * .98,
         "Close": close, "Volume": rng.integers(5000, 20000, len(dates))},
        index=dates,
    )
    return frame


class TestMarketForecast(unittest.TestCase):
    def setUp(self):
        market._snapshot.cache_clear()
        self.client = TestClient(app)
        self.cutoff = dt.date(2025, 6, 13)

    def tearDown(self):
        market._snapshot.cache_clear()

    def test_normalization_and_cutoff(self):
        f = daily_fixture(self.cutoff)
        f.iloc[0, f.columns.get_loc("Volume")] = -1
        f.iloc[1, f.columns.get_loc("Close")] = np.nan
        clean = market.normalize_daily(f, "MSFT", self.cutoff)
        self.assertEqual(len(clean), len(f) - 3)
        self.assertTrue((clean.date < str(self.cutoff)).all())
        self.assertFalse(clean.duplicated("date").any())
        self.assertTrue((pd.to_datetime(clean.available_at) <= pd.Timestamp(self.cutoff, tz="UTC")).all())

    def test_market_end_to_end_and_cache(self):
        before = symbols()
        raw = daily_fixture(self.cutoff)
        with patch.object(market, "_download", return_value=(raw, "INR")) as fetch:
            body = {"ticker":"reliance.ns","years":3,"as_of":"2025-06-13T00:00:00Z"}
            first = self.client.post("/market/forecast", json=body)
            self.assertEqual(first.status_code, 200, first.text[:500])
            d = first.json()
            self.assertEqual(d["ticker"], "RELIANCE.NS")
            self.assertEqual(d["currency"], "INR")
            self.assertEqual(d["dataset"], "yahoo")
            self.assertEqual(d["last_date"], "2025-06-12")
            self.assertEqual(d["forecast"]["date"], d["last_date"])
            self.assertTrue(d["chart_image"])
            self.assertTrue(d["predictions"])
            self.assertFalse(d["backtest"]["news_ablation_available"])
            self.assertIn("zero_return", d["backtest"]["final_fold_metrics"])
            self.assertIn("price_only", d["backtest"]["final_fold_metrics"])
            self.assertIn("not a live quote", d["warning"])
            again = self.client.post("/market/forecast",json=body)
            self.assertEqual(again.status_code,200)
            self.assertEqual(fetch.call_count,1)
            # Exact forecast command is supported without a remote model.
            with patch("research_agent.llm_configured",return_value=False):
                response=self.client.post("/chat/stream",json={
                    "ticker":"AAPL","dataset":"historical","research_mode":"multi",
                    "as_of":body["as_of"],"message":"Forecast RELIANCE.NS using 3 years"})
            end=json.loads(response.text.splitlines()[-1])
            self.assertEqual(end["mode"],"Local market forecast")
            self.assertIn("[S1]",end["text"])
            self.assertEqual(fetch.call_count,1)
        self.assertEqual(before,symbols())

    def test_no_fabricated_fallback(self):
        with patch.object(market,"_download", side_effect=ValueError("Provider unavailable")):
            d=self.client.post("/market/forecast",json={"ticker":"AAPL"})
        self.assertEqual(d.status_code,400)
        self.assertEqual(d.json()["detail"],"Provider unavailable")

    def test_invalid_requests(self):
        with patch.object(market,"_download",side_effect=AssertionError("must not fetch")):
            self.assertEqual(self.client.post("/market/forecast",json={"ticker":"AAPL","years":8}).status_code,422)
            self.assertEqual(self.client.post("/market/forecast",json={"ticker":"invalid ticker"}).status_code,400)
            self.assertEqual(self.client.post("/market/forecast",json={"ticker":"AAPL","as_of":"2099-01-01T00:00:00Z"}).status_code,400)

    def test_external_disabled(self):
        with patch("research_agent.llm_configured",return_value=False),patch("research_agent.market_analysis",side_effect=AssertionError("must not fetch")):
            r=self.client.post("/chat/stream",json={"ticker":"AAPL","research_mode":"multi","message":"Forecast AAPL","external_enabled":False})
        self.assertNotIn("Local market forecast",r.text)

    def test_short_history(self):
        with self.assertRaisesRegex(ValueError,"Insufficient"):
            market.normalize_daily(daily_fixture(self.cutoff).tail(15),"AAPL",self.cutoff)


if __name__ == "__main__":
    unittest.main()
