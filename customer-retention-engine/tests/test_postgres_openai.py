"""Local PostgreSQL integration and offline, mocked OpenAI contract tests.

Set RETENTION_TEST_DATABASE_URL to a disposable loopback PostgreSQL database
(e.g. Docker Compose). Never target a production/shared Render database here.
"""
import os,unittest
from unittest.mock import patch
from sqlalchemy import text,select,func
from fastapi.testclient import TestClient
from langchain_core.runnables import RunnableLambda
from retention.api import app
from retention.agent import OpenAIDraft
from retention.service import Engine,get_service
from retention.database import (make_engine,local_database,features,customers,predictions,shap,plans,campaigns,actions,draft_attempts)

class OpenAITests(unittest.TestCase):
    def test_no_key_or_persistent_ledger_fails_closed(self):
        with patch.dict(os.environ,{"OPENAI_API_KEY":"test-key","RETENTION_DATABASE_URL":""}),patch("langchain_openai.ChatOpenAI") as mock:
            with TestClient(app) as c:
                self.assertFalse(c.get("/health").json()["openai_configured"])
                body={"customer_id":"OL-005","model":"full_bert"}
                result=c.post("/analyze",json=body).json()
                self.assertEqual(result["plan"]["llm_status"],"not_configured")
                self.assertEqual(result["plan"]["policy_id"],"P04")
                self.assertFalse(result["plan"]["contact_authorized"])
                self.assertLess(result["score"]["shap_additivity_error"],1e-5)
                self.assertEqual(c.post("/retention-plan",json=body|{"use_openai":True}).json()["llm_status"],"not_configured")
                mock.assert_not_called()

@unittest.skipUnless(os.getenv("RETENTION_TEST_DATABASE_URL"),"Set disposable local PostgreSQL test URL to exercise database")
class PostgresTests(unittest.TestCase):
    def test_automatic_openai_cache_budget_and_guards(self):
        url=os.environ["RETENTION_TEST_DATABASE_URL"]
        self.assertTrue(local_database(url))
        env={"RETENTION_DATABASE_URL":url,"RETENTION_PUBLIC_DEMO":"true","OPENAI_API_KEY":"test-only-no-external-call"}
        received=[]
        with patch.dict(os.environ,env),patch("langchain_openai.ChatOpenAI") as mock:
            def draft(prompt):
                received.append(prompt.to_string())
                is_positive="Policy ID: P06" in received[-1]
                return OpenAIDraft(policy_id="P06" if is_positive else "P04",
                    message="Positive feedback review." if is_positive else "Service issue draft "+str(len(received)),
                    explanation="Model evidence informs review, not causality.")
            mock.return_value.with_structured_output.return_value=RunnableLambda(draft)
            body={"customer_id":"OL-005","model":"full_bert"}
            with TestClient(app) as c:
                self.assertTrue(c.get("/health").json()["openai_configured"])
                # No authorization header, token, or pasted key is required.
                self.assertEqual(c.post("/analyze",json=body|{"customer_id":"OL-9999"}).status_code,404)
                self.assertEqual(c.post("/analyze",json=body|{"model":"invalid"}).status_code,400)
                mock.assert_not_called()
                r=c.post("/analyze",json=body).json()
                self.assertEqual(r["plan"]["llm_status"],"generated")
                self.assertFalse(r["plan"]["contact_authorized"])
                self.assertEqual(r["plan"]["policy_id"],"P04")
                self.assertIn("unverified_llm_draft",r["plan"])
                self.assertLess(r["score"]["shap_additivity_error"],1e-5)
                self.assertNotIn("OL-005",received[0]);self.assertNotIn("total_payment",received[0])
                self.assertNotIn("review_text",received[0])
                mock.assert_called_once()
                for endpoint,payload in (("/analyze",body),("/retention-plan",body|{"use_openai":True})):
                    r=c.post(endpoint,json=payload).json()
                    p=r.get("plan",r)
                    self.assertEqual(p["llm_status"],"cached")
                    self.assertEqual(p["unverified_llm_draft"],"Service issue draft 1")
                mock.assert_called_once()
                # A different featured customer is independently analyzed and
                # receives its own policy and newly returned draft (no global cache).
                other=body|{"customer_id":"OL-001"}
                p=c.post("/analyze",json=other).json()["plan"]
                self.assertEqual((p["case_id"],p["model"],p["policy_id"],p["llm_status"]),("OL-001","full_bert","P06","generated"))
                self.assertEqual(p["unverified_llm_draft"],"Positive feedback review.")
                self.assertEqual(mock.call_count,2)
                self.assertNotIn("OL-001",received[-1])
                self.assertIn("magnitude",received[0])
                # Explicit regeneration of the SAME customer performs multiple
                # paid calls, updates only that key's cache, and returns identity.
                for n in (3,4):
                    p=c.post("/retention-plan",json=body|{"use_openai":True,"force_refresh":True}).json()
                    self.assertEqual((p["case_id"],p["model"],p["llm_status"]),("OL-005","full_bert","generated"))
                    self.assertEqual(p["unverified_llm_draft"],"Service issue draft "+str(n))
                self.assertEqual(mock.call_count,4)
                p=c.post("/analyze",json=body).json()["plan"]
                self.assertEqual(p["llm_status"],"cached");self.assertEqual(p["unverified_llm_draft"],"Service issue draft 4")
                self.assertEqual(c.post("/analyze",json=other).json()["plan"]["unverified_llm_draft"],"Positive feedback review.")
                # Different model: invalid policy output must never replace the canonical decision.
                mock.return_value.with_structured_output.return_value=RunnableLambda(lambda _:OpenAIDraft(policy_id="P99",message="Invalid",explanation="Invalid"))
                bad=body|{"model":"full_tabular"}
                p=c.post("/analyze",json=bad).json()["plan"]
                self.assertEqual(p["llm_status"],"unavailable");self.assertNotIn("unverified_llm_draft",p)
                self.assertEqual(p["policy_id"],"P04")
                self.assertEqual(c.post("/analyze",json=bad).json()["plan"]["llm_status"],"cooldown")
                self.assertEqual(mock.call_count,5)
                # A persistent total cap prevents restart-based cost abuse.
                with patch("retention.database.DRAFT_TOTAL_LIMIT",5):
                    self.assertEqual(c.post("/analyze",json=body|{"model":"full_tfidf"}).json()["plan"]["llm_status"],"limit")
                    self.assertEqual(c.post("/analyze",json=body).json()["plan"]["llm_status"],"cached")
                    p=c.post("/retention-plan",json=body|{"use_openai":True,"force_refresh":True}).json()
                    self.assertEqual(p["llm_status"],"limit");self.assertNotIn("unverified_llm_draft",p)
                with patch("retention.database.DRAFT_DAILY_LIMIT",5):
                    self.assertEqual(c.post("/analyze",json=body|{"model":"full_tfidf"}).json()["plan"]["llm_status"],"limit")
            with TestClient(app) as c:
                self.assertEqual(c.post("/analyze",json=body).json()["plan"]["llm_status"],"cached")
                self.assertEqual(mock.call_count,5)
            # Simultaneous requests reserve just one call for the same key; no
            # provider is called during the SQL concurrency test.
            from concurrent.futures import ThreadPoolExecutor
            s=Engine()
            try:
                with ThreadPoolExecutor(max_workers=4) as pool:
                    outcomes=list(pool.map(lambda _:s.cohort.reserve_draft("test-concurrency"),range(4)))
                self.assertEqual([x[0] for x in outcomes].count("reserved"),1)
                self.assertEqual([x[0] for x in outcomes].count("busy"),3)
                rid=next(x[1] for x in outcomes if x[0]=="reserved")
                s.cohort.finish_draft(rid)
                with patch("retention.database.DRAFT_KEY_LIMIT",1):
                    self.assertEqual(s.cohort.reserve_draft("test-concurrency"),("limit",None))
                    with s.cohort.engine.begin() as conn:
                        conn.execute(draft_attempts.update().where(draft_attempts.c.id==rid).values(attempted_at=func.now()-text("interval '1 day'"),finished_at=func.now()-text("interval '1 day'")))
                    unlocked,new_id=s.cohort.reserve_draft("test-concurrency")
                    self.assertEqual(unlocked,"reserved")
                    s.cohort.finish_draft(new_id)
                with s.cohort.engine.connect() as conn:
                    self.assertGreaterEqual(conn.execute(select(func.count()).select_from(draft_attempts)).scalar_one(),3)
            finally:s.cohort.close()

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
