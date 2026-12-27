import unittest,base64,tempfile,os
import numpy as np,pandas as pd
from fastapi.testclient import TestClient
from data_store import bars,documents,put_documents,symbols
from pipeline import analyze,compute,resolve
from quant_baseline import feature_frame
from vector_store import retrieve
from nlp_router import classify
from main import app
class TestSystem(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.client=TestClient(app)
    def test_data(self):
        s=symbols(); self.assertTrue(any(x["ticker"]=="AAPL" and x["sessions"]==506 for x in s)); self.assertTrue(any(x["ticker"]=="DEMO" and x["sessions"]==700 for x in s))
    def test_no_lookahead(self):
        t="DEMO";d="synthetic";cut="2022-06-01T21:00:00+00:00"
        b=bars(t,d,cut);docs=documents(t,d,cut);f=feature_frame(b,docs)
        fullb=bars(t,d,"2025-01-01T00:00:00+00:00");fulldocs=documents(t,d,"2025-01-01T00:00:00+00:00");full=feature_frame(fullb,fulldocs)
        cols=["r1","momentum20","vol20","news_score","news_count"];np.testing.assert_allclose(f[cols].to_numpy(),full.iloc[:len(f)][cols].to_numpy())
        self.assertTrue(all(x["available_at"]<=cut for x in docs));self.assertTrue(pd.isna(f.target.iloc[-1]))
    def test_retrieval_isolation(self):
        early="2022-02-01T21:00:00+00:00"; late="2025-01-01T00:00:00+00:00"
        retrieve("DEMO","synthetic",late,"earnings growth risk")
        e,_=retrieve("DEMO","synthetic",early,"earnings growth risk"); self.assertTrue(e)
        self.assertTrue(all(x["ticker"]=="DEMO" and x["dataset"]=="synthetic" and x["available_at"]<=early for x in e))
        a,_=retrieve("AAPL","historical",late,"earnings");self.assertEqual(a,[])
        no,_=retrieve("DEMO","synthetic",late,"unrelated quasar astrophysics");self.assertEqual(no,[])
    def test_document_time_validation(self):
        with self.assertRaises(ValueError):
            put_documents([dict(ticker="TEST",dataset="user",published_at="2024-01-02T00:00:00Z",available_at="2024-01-01T00:00:00Z",title="x",text="x",source="test")])
    def test_sentiment_determinism(self):
        t="Strong growth beat guidance"; self.assertEqual(classify(t),classify(t));self.assertEqual(classify(t)["sentiment"],"bullish")
        self.assertEqual(classify("weak results loss warning")["sentiment"],"bearish");self.assertEqual(classify("regular results")["sentiment"],"neutral")
    def test_api_aapl(self):
        r=self.client.post("/predict",json={"ticker":"AAPL"});self.assertEqual(r.status_code,200);d=r.json()
        self.assertEqual(d["evidence"],[]);self.assertFalse(d["backtest"]["news_ablation_available"]);self.assertEqual(d["brief_method"],"deterministic evidence brief")
        self.assertEqual(d["forecast"]["model"],d["backtest"]["selected_model"]); self.assertTrue(base64.b64decode(d["chart_image"]).startswith(b"\x89PNG"))
        self.assertEqual(self.client.get("/chart/AAPL").content,base64.b64decode(d["chart_image"]))
    def test_api_demo(self):
        r=self.client.post("/predict",json={"ticker":"DEMO","query":"earnings weak growth"});self.assertEqual(r.status_code,200);d=r.json()
        self.assertTrue(d["backtest"]["news_ablation_available"]);self.assertTrue(d["evidence"]);self.assertIn("Synthetic",d["warning"])
        m=d["backtest"]["metrics"]; self.assertEqual(m["price_only"]["n"],m["price_news"]["n"]);self.assertIn("final_fold_metrics",d["backtest"])
    def test_validation(self):
        self.assertEqual(self.client.post("/predict",json={"ticker":"UNKNOWN"}).status_code,400)
        self.assertEqual(self.client.post("/predict",json={"ticker":"AAPL","as_of":"2015-01-01"}).status_code,400)
        self.assertEqual(self.client.get("/").status_code,200);self.assertEqual(self.client.get("/health").status_code,200)
if __name__=="__main__":unittest.main()
