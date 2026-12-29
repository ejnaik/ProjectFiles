"""Regression checks for population explorer, benchmark and constrained planning."""
import unittest
import numpy as np
import xgboost as xgb
from fastapi.testclient import TestClient
from retention.api import app
from retention.service import Engine
from retention.campaign import solve, experiment_design, candidates,value_proxy

class DecisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.s=Engine()

    def test_every_case_prediction_matches(self):
        # Validate actual scoring artifact for all 6,756 customers in one batch.
        s=self.s
        if s.cohort.scope!="full_historical":self.skipTest("Build full historical cohort locally to run this test")
        cases=[s.cohort.get(f"OL-{i:03d}") for i in range(1,6757)]
        vectors=np.array([c["models"]["full_tabular"]["vector"] for c in cases],dtype=np.float32)
        expected=np.array([c["models"]["full_tabular"]["expected_inactivity"] for c in cases])
        model=s.bundles["full_tabular"]
        got=1-model.predict(xgb.DMatrix(vectors,feature_names=model.feature_names))
        np.testing.assert_allclose(got,expected,atol=1e-6,rtol=0)
        self.assertEqual(len(cases),6756)
        self.assertEqual(len({c["id"] for c in cases}),6756)
        for i in [13,299,1000,2000,5000,6756]:
            r=s.score(f"OL-{i:03d}");self.assertLess(r["shap_additivity_error"],1e-5)
            self.assertEqual(s.case(f"OL-{i:03d}")["contact_consent"],"unknown")

    def test_search_pagination(self):
        s=self.s.cohort
        if s.scope!="full_historical":self.skipTest("Build full cohort locally to run this test")
        a=s.page(limit=15,sort="id");b=s.page(offset=15,limit=15,sort="id")
        self.assertEqual(a["total"],6756)
        self.assertEqual(a["items"][0]["id"],"OL-001")
        self.assertFalse({x["id"] for x in a["items"]}&{x["id"] for x in b["items"]})
        self.assertEqual(s.page(search="OL-6756")["total"],1)
        self.assertEqual(s.page(search="%")["total"],0)
        self.assertTrue(all(c["service_evidence"] for c in s.page(evidence=True)["items"]))

    def test_horizons(self):
        h=self.s.horizon_benchmark
        self.assertEqual(h["test_n"],11754)
        self.assertEqual(set(h["horizons"]),{"60","90","180"})
        counts=[h["horizons"][d]["test_repeats"] for d in ("60","90","180")]
        self.assertEqual(counts,sorted(counts))
        for v in h["horizons"].values():
            self.assertEqual(len(v["models"]),4)
            self.assertAlmostEqual(v["repeat_prevalence"],v["test_repeats"]/h["test_n"])

    def test_known_milp(self):
        def opt(id,action,cost,net):
            return {"id":id,"action":action,"policy":"P01","cost_brl":cost,"net_brl":net,"assumed_incremental_repeat":.02}
        o=[opt("a","standard_review",3,5),opt("a","specialist_review",4,7),
           opt("b","standard_review",3,5),opt("c","specialist_review",4,7)]
        r=solve(o,7,1)
        self.assertEqual(r["optimized"]["simulated_net_brl"],12)
        self.assertEqual(r["optimized"]["customers"],2)
        self.assertLessEqual(r["optimized"]["spend_brl"],7)
        self.assertEqual(solve(o,0,0)["optimized"]["customers"],0)

    def test_rfm_value_and_roi_floor(self):
        self.assertGreater(value_proxy(200,2,20,180),value_proxy(100,1,20,180))
        self.assertGreater(value_proxy(100,1,5,180),value_proxy(100,1,120,180))
        option={"id":"a","policy":"P01","action":"standard_review","cost_brl":2.,"net_brl":.1,"assumed_incremental_repeat":.02}
        r=solve([option],100,0,min_roi=.2)
        self.assertEqual(r["optimized"]["customers"],0)
        self.assertEqual(r["below_roi_floor_customers"],1)
        self.assertEqual(r["risk_only"]["customers"],1)
        self.assertIsNone(r["optimized"]["simulated_roi"])

    def test_portfolio_aggregates(self):
        import json
        a=json.loads((self.s.root/"artifacts/demo/rfm_portfolio.json").read_text())
        self.assertEqual(a["profile"]["population"],40304)
        self.assertEqual(len(a["results"]),27)
        self.assertFalse(any("selected" in r for r in a["results"]))
        for r in a["results"]:
            o=r["optimized"]
            self.assertLessEqual(o["spend_brl"],r["budget_brl"])
            if o["customers"]:
                self.assertGreaterEqual(o["simulated_roi"],r["min_roi"]-.00001)
            if r["focus"]=="active_and_frequent":
                self.assertEqual(o["frequent_customers"],o["customers"])
                self.assertEqual(o["recent_customers"],o["customers"])

    def test_api_and_campaign(self):
        with TestClient(app) as c:
            self.assertEqual(c.get("/health").json()["cases"],self.s.cohort.count)
            self.assertEqual(len(c.get("/customers").json()),12)
            id="OL-6756" if self.s.cohort.scope=="full_historical" else "OL-012"
            self.assertEqual(c.get("/cohort?search="+id).json()["total"],1)
            self.assertEqual(c.post("/score",json={"customer_id":id}).status_code,200)
            self.assertEqual(c.get("/cohort?limit=101").status_code,422)
            self.assertEqual(c.post("/campaign/optimize",json={"budget_brl":-1}).status_code,422)
            r=c.post("/campaign/optimize",json={"budget_brl":500,"specialist_limit":40}).json()
            self.assertTrue(r["simulation_only"]);self.assertFalse(r["contact_authorized"])
            self.assertGreater(r["eligible_customers"],0)
            self.assertLessEqual(r["optimized"]["spend_brl"],500)
            self.assertLessEqual(r["optimized"]["action_counts"].get("specialist_review",0),40)
            self.assertGreaterEqual(r["optimized"]["simulated_net_brl"],r["greedy"]["simulated_net_brl"])
            if r["optimized"]["customers"]:self.assertGreaterEqual(r["optimized"]["simulated_roi"],.2)
            self.assertEqual(c.post("/campaign/optimize",json={"min_roi":-1}).status_code,422)
            self.assertEqual(c.get("/research/rfm-portfolio").status_code,200)
            self.assertTrue(all(x["policy"] in {"P01","P02","P03","P04"} for x in r["selected"]))
            self.assertEqual(len({x["customer_id"] for x in r["selected"]}),len(r["selected"]))
            self.assertEqual(r["experiment_design"]["total"],2*r["experiment_design"]["per_arm"])
            print("Default scenario:",{k:r[k] for k in ["eligible_customers","solver_status","mip_gap","optimized","greedy","experiment_design"]})
