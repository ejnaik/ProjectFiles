"""Local PostgreSQL integration and offline, mocked OpenAI contract tests.

Set RETENTION_TEST_DATABASE_URL to a disposable loopback PostgreSQL database
(e.g. Docker Compose). Never target a production/shared Render database here.
"""
import os,unittest
from unittest.mock import patch
from sqlalchemy import text,select,func
from fastapi.testclient import TestClient
from langchain_core.runnables import RunnableLambda
from retention.api import app,_calls
from retention.agent import OpenAIDraft
from retention.service import Engine,get_service
from retention.database import (make_engine,local_database,features,customers,predictions,shap,plans,campaigns,actions)

class OpenAITests(unittest.TestCase):
    def setUp(self):_calls.clear()
    def test_public_free_template_and_missing_secrets(self):
        with patch.dict(os.environ,{"OPENAI_API_KEY":"","RETENTION_OPERATOR_TOKEN":""}):
            with TestClient(app) as c:
                self.assertFalse(c.get("/health").json()["openai_configured"])
                self.assertEqual(c.post("/operator/verify").status_code,503)
                p=c.post("/retention-plan",json={"customer_id":"OL-005","model":"full_bert"})
                self.assertEqual(p.status_code,200);self.assertFalse(p.json()["contact_authorized"])
                self.assertEqual(c.post("/retention-plan",json={"customer_id":"OL-005","use_openai":True}).status_code,503)

    def test_operator_token_and_llm_contract(self):
        env={"OPENAI_API_KEY":"test-only-no-external-call","RETENTION_OPERATOR_TOKEN":"x"*32}
        with patch.dict(os.environ,env),patch("langchain_openai.ChatOpenAI") as mock:
            received=[]
            def draft(prompt):
                received.append(prompt.to_string())
                return OpenAIDraft(policy_id="P04",message="Review the service issue internally.",
                     explanation="Historical service evidence can inform human review; the model is not causal.")
            mock.return_value.with_structured_output.return_value=RunnableLambda(draft)
            with TestClient(app) as c:
                self.assertTrue(c.get("/health").json()["openai_configured"])
                body={"customer_id":"OL-005","model":"full_bert","use_openai":True}
                self.assertEqual(c.post("/operator/verify").status_code,401)
                self.assertEqual(c.post("/operator/verify",headers={"X-Operator-Token":"incorrect"}).status_code,401)
                verified=c.post("/operator/verify",headers={"X-Operator-Token":"x"*32})
                self.assertEqual(verified.status_code,200)
                self.assertEqual(verified.json(),{"authorized":True})
                self.assertEqual(verified.headers["cache-control"],"no-store")
                self.assertEqual(len(_calls),0,"Unlocking must not consume the paid call quota")
                self.assertEqual(c.post("/retention-plan",json=body).status_code,401)
                mock.assert_not_called()
                p=c.post("/retention-plan",json=body,headers={"X-Operator-Token":"x"*32})
                self.assertEqual(p.status_code,200);result=p.json()
                self.assertEqual(result["llm_status"],"generated")
                self.assertEqual(result["policy_id"],"P04");self.assertFalse(result["contact_authorized"])
                self.assertIn("unverified_llm_draft",result);self.assertNotIn("OL-005",received[0])
                self.assertNotIn("total_payment",received[0]);self.assertNotIn("review_text",received[0])
                # Reject a hallucinated policy ID; the canonical route remains authoritative.
                mock.return_value.with_structured_output.return_value=RunnableLambda(lambda _:OpenAIDraft(policy_id="P99",message="Invalid",explanation="Invalid"))
                p=c.post("/retention-plan",json=body,headers={"X-Operator-Token":"x"*32}).json()
                self.assertEqual(p["llm_status"],"unavailable");self.assertNotIn("unverified_llm_draft",p)
                self.assertEqual(p["policy_id"],"P04")
                # A configured API key alone must not permit unlimited paid calls.
                _calls.extend([__import__("time").monotonic()]*8)
                self.assertEqual(c.post("/retention-plan",json=body,headers={"X-Operator-Token":"x"*32}).status_code,429)
        _calls.clear()

@unittest.skipUnless(os.getenv("RETENTION_TEST_DATABASE_URL"),"Set disposable local PostgreSQL test URL to exercise database")
class PostgresTests(unittest.TestCase):
    def test_real_database_persistence_and_isolation(self):
        url=os.environ["RETENTION_TEST_DATABASE_URL"]
        self.assertTrue(local_database(url),"Refusing to run integration fixtures on a remote DB")
        check=make_engine(url)
        # A sentinel in a different schema proves qualified DDL leaves it alone.
        with check.begin() as conn:
            conn.execute(text("CREATE SCHEMA IF NOT EXISTS retention_test_other"))
            conn.execute(text("CREATE TABLE IF NOT EXISTS retention_test_other.sentinel (value text)"))
            conn.execute(text("INSERT INTO retention_test_other.sentinel VALUES ('untouched')"))
        with patch.dict(os.environ,{"RETENTION_DATABASE_URL":url,"RETENTION_PUBLIC_DEMO":"true"}):
            get_service.cache_clear()
            with TestClient(app) as c:
                h=c.get("/health").json();self.assertEqual(h["database_backend"],"postgresql");self.assertEqual(h["cases"],12)
                self.assertEqual(c.get("/cohort?search=%25").json()["total"],0)
                self.assertEqual(c.get("/cohort?search=OL-005").json()["total"],1)
                p=c.post("/score",json={"customer_id":"OL-005","model":"full_bert"}).json()
                self.assertLess(p["shap_additivity_error"],1e-5)
                self.assertEqual(c.post("/retention-plan",json={"customer_id":"OL-005","model":"full_bert"}).status_code,200)
                a=c.post("/campaign/optimize",json={"budget_brl":500}).json()
                b=c.post("/campaign/optimize",json={"budget_brl":500}).json()
                self.assertTrue(a["persisted"]);self.assertEqual(a["run_id"],b["run_id"])
                hist=c.get("/history").json();self.assertGreaterEqual(hist["campaigns"][0]["runs"],2)
                self.assertGreaterEqual(hist["prediction_records"],1);self.assertGreaterEqual(hist["plan_records"],1)
            # New Engine/connection simulates a restart; run still exists.
            s=Engine();self.assertEqual(s.cohort.count,12)
            self.assertGreaterEqual(s.cohort.history()["campaign_records"],1);s.cohort.close()
            with check.connect() as conn:
                for t in (customers,features,predictions,shap,plans,campaigns):
                    self.assertGreater(conn.execute(select(func.count()).select_from(t).where(t.c.scope=="featured_only")).scalar_one(),0)
                self.assertEqual(conn.execute(text("SELECT value FROM retention_test_other.sentinel LIMIT 1")).scalar_one(),"untouched")
        check.dispose()
