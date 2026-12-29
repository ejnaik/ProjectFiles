"""Automated inference, attribution, guardrails, chronology and metric checks."""
import hashlib,io,json,unittest,tempfile,zipfile
from unittest.mock import Mock, patch
from pathlib import Path
import numpy as np
from fastapi.testclient import TestClient
from retention.api import app
from retention.service import Engine,ROOT
from retention.snapshots import SPLITS,HORIZON,OBS_END
from retention.train import ranking
from retention.text_features import ReviewFeature,pilot_indices,llm

class TestEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.s=Engine()
    def test_models(self):
        self.assertEqual(len(self.s.bundles),7)
    def test_all_cases_score_and_shap(self):
        for c in self.s.cases.values():
            for k,x in c["models"].items():
                r=self.s.score(c["id"],k)
                self.assertAlmostEqual(r["inactivity_probability"],x["expected_inactivity"],places=6)
                self.assertAlmostEqual(r["inactivity_probability"]+r["repeat_probability"],1,places=7)
                self.assertLess(r["shap_additivity_error"],1e-5)
                self.assertTrue(0<=r["risk_percentile"]<=100)
    def test_guardrails(self):
        for c in self.s.cases.values():
            p=self.s.plan(c["id"],"full_tabular")
            self.assertFalse(p["contact_authorized"]);self.assertFalse(p["offer_executed"])
            self.assertTrue(p["human_review_required"]);self.assertIn(p["policy_id"],{f"P0{i}" for i in range(1,8)})
    def test_no_raw_text_or_identifier(self):
        for c in self.s.cases.values():
            self.assertNotIn("customer_unique_id",c);self.assertNotIn("review_text",c); self.assertRegex(c["id"],r"^OL-\d{3}$")
    def test_no_text_case_rejects_pilot(self):
        c=next(c for c in self.s.cases.values() if not c["has_text"])
        with self.assertRaises(ValueError):self.s.score(c["id"],"pilot_llm")
    def test_unknown_case(self):
        with self.assertRaises(KeyError):self.s.score("OL-9999")
    def test_native_exact_additivity(self):
        c=next(iter(self.s.cases));r=self.s.score(c,"full_tabular")
        self.assertAlmostEqual(np.log(r["inactivity_probability"]/(1-r["inactivity_probability"])),r["inactivity_log_odds"],places=4)
    def test_api(self):
        with TestClient(app) as c:
            for path in ("/","/health","/metrics","/customers","/docs"):
                self.assertEqual(c.get(path).status_code,200)
            self.assertEqual(c.post("/score",json={"customer_id":"OL-001","model":"full_tabular"}).status_code,200)
            self.assertEqual(c.post("/retention-plan",json={"customer_id":"OL-001","model":"full_tabular"}).status_code,200)
            self.assertEqual(c.post("/score",json={"customer_id":"OL-9999","model":"full_tabular"}).status_code,404)
            self.assertEqual(c.post("/score",json={"customer_id":"OL-001","model":"made_up"}).status_code,400)
    def test_dashboard_cache_and_revision(self):
        with TestClient(app) as c:
            for path in ('/', '/dashboard'):
                response=c.get(path)
                self.assertEqual(response.status_code,200)
                self.assertIn('no-store',response.headers['cache-control'])
                self.assertEqual(response.headers['x-olist-ui-revision'],'retention-v9')
                self.assertIn('id="reviewSection"',response.text)
                self.assertNotIn('id="operatorToken"',response.text)
                self.assertNotIn('id="savedDraftPanel"',response.text)
                self.assertIn('Regenerate AI draft',response.text)
                self.assertIn('/analyze',response.text)
                self.assertIn('name="olist-ui-revision" content="retention-v9"',response.text)
    def test_metrics_arithmetic(self):
        m=self.s.metrics["full"]["metrics"]["tabular"]
        self.assertAlmostEqual(m["recall_top20"],m["captured"]/m["inactive_weighted"])
        self.assertAlmostEqual(m["lift_top20"],m["precision_top20"]/m["prevalence"])
        self.assertEqual(m["n"],6756)
    def test_ranking_example(self):
        y=np.array([1]*18+[0]*2+[1]*12+[0]*68)
        r=ranking(y,np.arange(100)[::-1])
        self.assertAlmostEqual(r["recall_top20"],.6);self.assertAlmostEqual(r["precision_top20"],.9)
    def test_chronological_maturation(self):
        import pandas as pd
        d=self.s.metrics["cohort"]["splits"]
        self.assertLess(pd.Timestamp(d["train"]["last_label_end"]),pd.Timestamp(d["validation"]["start"]))
        self.assertLess(pd.Timestamp(d["validation"]["last_label_end"]),pd.Timestamp(d["test"]["start"]))
        self.assertLessEqual(pd.Timestamp(d["test"]["last_label_end"]),OBS_END)
    def test_snapshot_event_cutoff_and_customer_join(self):
        # A small explicit fixture checks that a late review/delivery and the
        # future order never enter the feature vector, even when the order/customer IDs differ.
        import pandas as pd
        from retention.snapshots import build
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            orders=[];customers=[];reviews=[];payments=[];items=[]
            entries=[
              ("a","a1","person-a","2017-02-01","2017-04-01","2017-02-12","late hidden", "2017-04-02",1),
              ("b","a2","person-a","2017-02-12","2017-02-18","2017-02-20","visible review","2017-02-20",5),
              ("c","a3","person-a","2017-04-03","2017-04-10","2017-04-12","future review","2017-04-10",1),
              ("d","b1","person-b","2017-12-15","2017-12-20","2017-12-22","validation","2017-12-20",4),
              ("e","c1","person-c","2018-04-15","2018-04-22","2018-04-25","test","2018-04-22",5)]
            for oid,cid,uid,order,delivered,estimate,review,answer,rating in entries:
                orders.append(dict(order_id=oid,customer_id=cid,order_purchase_timestamp=order,order_delivered_customer_date=delivered,order_estimated_delivery_date=estimate))
                customers.append(dict(customer_id=cid,customer_unique_id=uid))
                payments.append(dict(order_id=oid,payment_value=10,payment_installments=1,payment_sequential=1))
                items.append(dict(order_id=oid,order_item_id=1,product_id="p",seller_id="s",price=9,freight_value=1))
                reviews.append(dict(review_id=oid,order_id=oid,review_score=rating,review_comment_title="",review_comment_message=review,review_answer_timestamp=answer))
            for name,rows in [("orders",orders),("customers",customers),("order_payments",payments),("order_items",items),("order_reviews",reviews),("products",[{"product_id":"p","product_category_name":"cat"}])]:
                pd.DataFrame(rows).to_csv(root/f"olist_{name}_dataset.csv",index=False)
            result=build(root,root/"out");a=result.loc["person-a"]
            self.assertEqual(a.orders_30d,2);self.assertEqual(a.repeat_order_90d,1)
            self.assertEqual(a.delivered_orders,1);self.assertEqual(a.review_count,1)
            self.assertEqual(a.review_text,"visible review");self.assertEqual(a.mean_review_score,5)
    def test_structured_codes(self):
        self.assertEqual(ReviewFeature(issue_code=1).issue,"delivery")
        with self.assertRaises(ValueError):ReviewFeature(issue_code=10)
        with self.assertRaises(ValueError):ReviewFeature(issue_code="1")
    def test_llm_cache_retries_only_unsuccessful_rows(self):
        import pandas as pd
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);df=pd.DataFrame({"split":["train"]*3,"has_review_text":[1]*3,
                "repeat_order_90d":[0,0,1],"review_text":["cached", "delivery issue", "quality issue"]})
            snap=root/"snapshots.parquet";df.to_parquet(snap);out=root/"llm.jsonl"
            out.write_text('\n'.join([json.dumps({"row":0,"issue_code":0,"status":"ok"}),
                json.dumps({"row":1,"issue_code":7,"status":"failed"}),
                json.dumps({"row":2,"issue_code":99,"status":"ok"}),
                json.dumps({"row":99,"issue_code":0,"status":"ok"}),'{truncated'])+'\n')
            response=Mock();response.json.return_value={"content":"delivery"}
            with patch("requests.post",return_value=response) as post:
                llm(snap,out,workers=1);self.assertEqual(post.call_count,2)
                llm(snap,out,workers=1);self.assertEqual(post.call_count,2)
            rows=[json.loads(x) for x in out.read_text().splitlines()]
            self.assertEqual({row['row']:row['issue_code'] for row in rows},{0:0,1:1,2:1})
            self.assertEqual(len(rows),3);self.assertTrue(all(row['status']=='ok' for row in rows))
    def test_downloads_are_atomic_and_resume(self):
        from scripts import download_data,download_models
        import requests
        archive=io.BytesIO()
        with zipfile.ZipFile(archive,'w') as z:z.writestr('example.csv','col\n1\n')
        data=archive.getvalue();model=b'model fixture'
        def stream_response(payload,fail=False):
            response=Mock();response.raise_for_status=Mock()
            def chunks(*args,**kwargs):
                yield payload[:4]
                if fail:raise requests.ConnectionError('interrupted download')
                yield payload[4:]
            response.iter_content=chunks
            ctx=Mock();ctx.__enter__=Mock(return_value=response);ctx.__exit__=Mock(return_value=False)
            return ctx
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            with patch.object(download_data,'SHA',hashlib.sha256(data).hexdigest()),patch('requests.get',side_effect=[stream_response(data,True),stream_response(data)]):
                with self.assertRaises(requests.ConnectionError):download_data.main(root/'raw')
                self.assertEqual(list((root/'raw').iterdir()),[])
                download_data.main(root/'raw');self.assertEqual((root/'raw'/'example.csv').read_text(),'col\n1\n')
            spec=[('test.bin','https://example.invalid/model',hashlib.sha256(model).hexdigest())]
            with patch.object(download_models,'FILES',spec),patch('requests.get',side_effect=[stream_response(model,True),stream_response(model)]):
                with self.assertRaises(requests.ConnectionError):download_models.main(root/'models')
                self.assertEqual(list((root/'models').iterdir()),[])
                download_models.main(root/'models');self.assertEqual((root/'models'/'test.bin').read_bytes(),model)
    def test_pilot_samples_are_matched(self):
        p=self.s.metrics["pilot"];self.assertEqual(p["llm"]["successful_outputs"],sum(g["n"] for g in p["counts"].values()))
        self.assertEqual(len(set(m["n"] for m in p["metrics"].values())),1)
        self.assertEqual(sum(p["llm"]["counts_by_issue"].values()),p["llm"]["successful_outputs"])
    def test_audit(self):
        a=self.s.metrics["llm_audit"];self.assertEqual(len(a["manual_labels"]),40)
        self.assertAlmostEqual(a["category_accuracy"],np.mean(np.array(a["manual_labels"])==np.array(a["predicted_labels"])))

if __name__=="__main__":unittest.main()
