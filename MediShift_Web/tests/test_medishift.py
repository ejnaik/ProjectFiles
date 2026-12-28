import os,tempfile,unittest
from pathlib import Path
from datetime import date,timedelta
from collections import Counter
from unittest.mock import patch
TEST_DIR=tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"]=os.getenv("TEST_POSTGRES_URL") or "sqlite:///"+str(Path(TEST_DIR.name)/"test.db")
os.environ["MEDISHIFT_DEMO"]="1"
os.environ["COOKIE_SECURE"]="0"
from fastapi.testclient import TestClient
from app.main import app
from app.db import connect,ROLES
from app.ml import forecast
TODAY=date.today().isoformat()
class MediShiftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client=TestClient(app)
        cls.client.__enter__()
        cls.addClassCleanup(cls.client.__exit__,None,None,None)
        r=cls.client.post("/api/login",json={"email":"admin@medishift.demo","password":"DemoShift!2026"})
        assert r.status_code==200,r.text
    def api(self,method,path,data=None,status=200):
        kw={"json":data if data is not None else {}} if method in ("POST","PUT","PATCH") else {}
        r=self.client.request(method,"/api"+path,**kw)
        self.assertEqual(r.status_code,status,r.text)
        return r.json()
    def test_01_security(self):
        self.assertEqual(self.client.get("/health").status_code,200)
        with TestClient(app) as guest:
            self.assertEqual(guest.get("/api/staff").status_code,401)
            self.assertEqual(guest.post("/api/login",json={"email":"fake@example.test","password":"x"}).status_code,401)
        self.assertEqual(self.client.post("/api/forecasts",json={},headers={"origin":"https://evil.example"}).status_code,403)
        with connect() as db:
            p=db.one("SELECT password_hash FROM user_accounts WHERE email=?",("admin@medishift.demo",))
            self.assertNotIn("DemoShift!",p["password_hash"])
    def test_02_forecast(self):
        rows=self.api("GET","/history")
        self.assertEqual(len(rows),140)
        f=self.api("POST","/forecasts")
        self.assertEqual(len(f["points"]),7)
        self.assertEqual(f["weekly_total"],sum(p["prediction"] for p in f["points"]))
        self.assertEqual(f["validation_days"],21)
        self.assertEqual(len(f["metrics"]),8)
        self.assertEqual(f["forecast_version"],"2")
        self.assertEqual(f["holdout"]["days"],7)
        self.assertEqual(f["holdout"]["model"],f["selected_model"])
        self.assertEqual(sum(m["selected"] for m in f["metrics"]),1)
        self.assertEqual(f["metrics"][0]["model"],f["selected_model"])
        for name in ("XGBoost","LightGBM"):
            self.assertEqual(next(m for m in f["metrics"] if m["model"]==name)["status"],"eligible")
        self.assertLess(f["validation_folds"][-1]["test_end"],f["holdout"]["start_day"])
        self.assertFalse(self.api("GET","/forecasts")["stale"])
        scenario=self.api("POST","/forecasts",{"reason":"Holiday","adjustment_pct":-10})
        self.assertLess(scenario["scenario"]["weekly_total"],scenario["weekly_total"])
        self.assertEqual(f["source"],"Synthetic demo")
        self.assertRaises(ValueError,forecast,rows[:20])
        self.assertRaises(ValueError,forecast,rows[:60]+rows[61:90])
        self.api("POST","/history",{"rows":[{"day":rows[-1]["day"],"patient_count":rows[-1]["patient_count"]+5}]})
        self.assertTrue(self.api("GET","/forecasts")["stale"])
        self.api("POST","/forecasts")
        self.assertFalse(self.api("GET","/forecasts")["stale"])
    def test_03_roster_and_publication(self):
        result=self.api("POST","/rosters",{"start":TODAY})
        self.assertEqual(result["filled"],56)
        self.assertTrue(result["publishable"])
        assignments=result["assignments"]
        self.assertEqual(len({(a["staff_id"],a["day"]) for a in assignments}),len(assignments))
        self.assertLessEqual(max(Counter(a["staff_id"] for a in assignments).values()),5)
        per={(a["staff_id"],a["day"]):a["shift"] for a in assignments}
        for a in assignments:
            after=(date.fromisoformat(a["day"])+timedelta(days=1)).isoformat()
            self.assertNotIn((a["shift"],per.get((a["staff_id"],after))),[("Evening","Morning"),("Night","Morning"),("Night","Evening")])
        rid=result["id"]
        self.api("POST","/rosters/"+rid+"/publish")
        self.assertEqual(self.api("GET","/rosters/"+rid)["status"],"Published")
        self.api("POST","/requirements",{"rows":[{"day":TODAY,"shift":"Morning","role":"Doctor","needed":2}]},409)
        self.api("POST","/rosters/"+rid+"/archive")
        # Infeasible coverage stays explicit (no phantom staff), cannot publish.
        self.api("POST","/requirements",{"rows":[{"day":TODAY,"shift":"Morning","role":"Doctor","needed":50,"senior_needed":10}]})
        gap=self.api("POST","/rosters",{"start":TODAY})
        self.assertFalse(gap["publishable"])
        self.assertTrue(gap["gaps"])
        self.api("POST","/rosters/"+gap["id"]+"/publish",status=409)
        self.api("POST","/requirements",{"rows":[{"day":TODAY,"shift":"Morning","role":"Doctor","needed":1,"senior_needed":0}]})
        draft=self.api("POST","/rosters",{"start":TODAY})
        # Update a soft preference, then stale draft must not publish.
        staff=self.api("GET","/staff")
        s=next(s for s in staff if s["id"]=="s01")
        s["day_off"]="Wednesday"
        self.api("PUT","/staff/"+s["id"],s)
        self.api("POST","/rosters/"+draft["id"]+"/publish",status=409)
        self.assertTrue(self.api("GET","/rosters/"+draft["id"])["stale"])
        fresh=self.api("POST","/rosters",{"start":TODAY})
        self.api("POST","/rosters/"+fresh["id"]+"/publish")
        MediShiftTests.published=fresh["id"]
        overlap=self.api("POST","/rosters",{"start":TODAY})
        self.api("POST","/rosters/"+overlap["id"]+"/publish",status=409)
    def test_04_workforce(self):
        p={"patients":810,"capacities":[160,100,300,250],"hours":[40,36,40,38],"minimum":[1,2,1,1],"weights":[100,70,50,40],"budget":600}
        x=self.api("POST","/workforce",p)
        self.assertLessEqual(x["knapsack"]["total_hours"],600)
        self.assertTrue(all(x["selected"][r]<=x["available"][r] for r in ROLES))
        p["budget"]=1
        x=self.api("POST","/workforce",p)
        self.assertIsNone(x["knapsack"]["counts"])
    def test_05_appointments(self):
        data={"patient_ref":"TEST-VISIT","day":TODAY,"time_slot":"12:44","doctor_id":"s01","type":"Consultation"}
        r=self.api("POST","/appointments",data)
        self.api("POST","/appointments",data,409)
        self.api("PATCH","/appointments/"+r["id"],{"status":"Completed"})
        self.api("PATCH","/appointments/"+r["id"],{"status":"Scheduled"},409)
    def test_06_hr_finance(self):
        email="testhire@example.test"
        self.api("POST","/candidates",{"name":"Test Hire","email":email,"role":"Nurse","seniority":"Junior"})
        self.api("PATCH","/candidates/"+email+"/status",{"status":"Hired"},409)
        self.api("PATCH","/candidates/"+email+"/status",{"status":"Shortlisted"})
        self.api("PATCH","/candidates/"+email+"/compensation",{"salary":50000,"allowances":5000})
        self.api("PATCH","/candidates/"+email+"/status",{"status":"Hired"})
        self.assertTrue(any(s["name"]=="Test Hire" for s in self.api("GET","/staff")))
    def test_07_roles_messages(self):
        self.api("POST","/users",{"name":"Test Clinician","email":"staff@example.test","password":"Strong-Test-2026","role":"Staff","staff_id":"s01"})
        r=self.api("POST","/messages",{"receiver_email":"staff@example.test","subject":"Test roster","body":"Review schedule."})
        with TestClient(app) as clinician:
            self.assertEqual(clinician.post("/api/login",json={"email":"staff@example.test","password":"Strong-Test-2026"}).status_code,200)
            self.assertEqual(clinician.get("/api/staff").status_code,403)
            self.assertEqual(clinician.post("/api/rosters",json={"start":TODAY}).status_code,403)
            self.assertEqual(clinician.get("/api/preferences").status_code,200)
            self.assertEqual(clinician.put("/api/preferences",json={"day_off":"Monday","shift_preference":"Morning"}).status_code,200)
            rosters=clinician.get("/api/rosters").json()
            if rosters:
                rr=clinician.get("/api/rosters/"+rosters[0]["id"]).json()
                self.assertTrue(all(a["staff_id"]=="s01" for a in rr["assignments"]))
            self.assertEqual(clinician.post("/api/messages/"+r["id"]+"/read",json={}).status_code,200)
            self.assertTrue(clinician.get("/api/messages").json()[0]["is_read"])
            self.assertEqual(clinician.post("/api/logout",json={}).status_code,200)
            self.assertEqual(clinician.get("/api/me").status_code,401)
        self.assertTrue(self.api("GET","/audit"))
    def test_08_throttle(self):
        with TestClient(app) as guest:
            for _ in range(5):
                self.assertEqual(guest.post("/api/login",json={"email":"throttle@example.test","password":"wrong"}).status_code,401)
            self.assertEqual(guest.post("/api/login",json={"email":"throttle@example.test","password":"wrong"}).status_code,429)
    def test_09_concurrent_forecast_update(self):
        # Simulate a history change during training; do not label the old output current.
        def train_and_change(rows):
            result=forecast(rows)
            with connect(write=True) as db:
                db.execute("UPDATE historical_inflow SET patient_count=patient_count+1 WHERE day=?", (rows[-1]["day"],))
            return result
        with patch("app.main.forecast", side_effect=train_and_change):
            self.api("POST","/forecasts",status=409)
        self.assertTrue(self.api("GET","/forecasts")["stale"])
        self.api("POST","/forecasts")
        self.assertFalse(self.api("GET","/forecasts")["stale"])
    def test_10_api_config_and_staff_not_found(self):
        config=self.api("GET","/config")
        self.assertEqual(config["roles"],list(ROLES))
        self.assertEqual(config["shifts"],["Morning","Evening","Night"])
        profile={"name":"Missing","employee_id":"NONE","role":"Doctor"}
        self.api("PUT","/staff/nonexistent",profile,404)
    def test_11_outdated_model_version(self):
        with patch("app.main.FORECAST_VERSION","future-version"):
            self.assertTrue(self.api("GET","/forecasts")["stale"])
            self.assertTrue(self.api("GET","/dashboard")["forecast"]["stale"])
        self.assertFalse(self.api("GET","/forecasts")["stale"])
    def test_12_solver_comparison(self):
        start=(date.today()+timedelta(days=9)).isoformat()
        self.api("POST","/requirements",{"rows":[{"day":start,"shift":"Morning","role":"Doctor",
                                                  "needed":1,"senior_needed":1}]})
        self.api("POST","/rosters",{"start":start,"solver":"invalid"},422)
        result=self.api("POST","/rosters",{"start":start,"solver":"compare"})
        comparison=result["comparison"]
        ids=comparison["draft_ids"]
        self.assertEqual(set(ids),{"milp","cp_sat"})
        self.assertEqual(result["id"],ids[comparison["recommended_solver"]])
        self.assertNotEqual(ids["milp"],ids["cp_sat"])
        for solver,rid in ids.items():
            detail=self.api("GET","/rosters/"+rid)
            self.assertEqual(detail["solver"],solver)
            self.assertEqual(detail["comparison"]["draft_ids"],ids)
            self.assertTrue(detail["publishable"])
            self.assertEqual(detail["status"],"Draft")
        # Either solver draft can be selected; publishing one must block overlap.
        self.api("POST","/rosters/"+ids["cp_sat"]+"/publish")
        self.api("POST","/rosters/"+ids["milp"]+"/publish",status=409)
    def test_13_request_hardening(self):
        invalid=self.client.post("/api/login",json={"email":"invalid@example.test","password":"LEAK-ME-"+"x"*300})
        self.assertEqual(invalid.status_code,422)
        self.assertNotIn("LEAK-ME",invalid.text)
        self.assertEqual(self.client.post("/api/login",content=b"{}",headers={"Content-Type":"application/jsonp"}).status_code,415)
        self.assertEqual(self.client.post("/api/login",content=b"x"*1000001,headers={"Content-Type":"application/json"}).status_code,413)
        streamed=self.client.post("/api/login",content=iter([b"x"*600000,b"x"*600000]),headers={"Content-Type":"application/json"})
        self.assertEqual(streamed.status_code,413)
        self.assertEqual(self.client.get("/").headers["Cache-Control"],"no-store")
        with patch.dict(os.environ, {"MEDISHIFT_ENV":"production","PUBLIC_ORIGIN":"https://workspace.example"}):
            self.assertEqual(self.client.post("/api/logout",json={}).status_code,403)
            self.assertEqual(self.client.post("/api/logout",json={},headers={"origin":"http://testserver"}).status_code,403)

    def test_codespaces_proxy_login_origin(self):
        env={"MEDISHIFT_ENV":"local", "MEDISHIFT_DEMO":"1", "CODESPACES":"true",
             "CODESPACE_NAME":"test-space", "GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN":"app.github.dev",
             "PUBLIC_ORIGIN":"https://test-space-8000.app.github.dev", "COOKIE_SECURE":"1"}
        headers={"origin":"http://localhost:8000", "host":"localhost:8000", "sec-fetch-site":"same-origin"}
        with patch.dict(os.environ,env):
            # Empty credentials deliberately return 422 only after origin validation passes.
            with TestClient(app,base_url="https://localhost:8000") as client:
                self.assertEqual(client.post("/api/login",json={},headers=headers).status_code,422)
                for change in ({"sec-fetch-site":"cross-site"}, {"sec-fetch-site":"none"},
                               {"origin":"https://evil.example"}, {"host":"evil.example"}):
                    self.assertEqual(client.post("/api/login",json={},headers={**headers,**change}).status_code,403)
                for change in ({"MEDISHIFT_ENV":"production"}, {"CODESPACES":"false"},
                               {"MEDISHIFT_DEMO":"0"}, {"COOKIE_SECURE":"0"},
                               {"PUBLIC_ORIGIN":"https://unrelated.example"}):
                    with patch.dict(os.environ,change):
                        self.assertEqual(client.post("/api/login",json={},headers=headers).status_code,403)

    def test_14_schema_migration_and_compute_admission(self):
        from app.main import compute_slot
        from app.db import initialize
        initialize()
        with connect() as db:
            self.assertEqual([v["version"] for v in db.all("SELECT version FROM schema_migrations ORDER BY version")],[1,2])
        self.assertTrue(compute_slot.acquire(blocking=False))
        try:
            r=self.client.post("/api/forecasts",json={})
            self.assertEqual(r.status_code,503)
            self.assertEqual(r.headers["Retry-After"],"5")
            self.assertEqual(self.client.post("/api/rosters",json={"start":TODAY}).status_code,503)
        finally: compute_slot.release()

    def test_15_account_lifecycle(self):
        email="rotation@example.test"
        old="Rotation-Test-2026"; new="New-Rotation-2026"
        self.api("POST","/users",{"email":email,"name":"Rotation test","password":old,"role":"Finance"})
        with TestClient(app) as first, TestClient(app) as second:
            for c in (first,second):
                self.assertEqual(c.post("/api/login",json={"email":email,"password":old}).status_code,200)
            self.assertEqual(first.post("/api/account/password",json={"current_password":"wrong","new_password":new}).status_code,403)
            self.assertEqual(first.post("/api/account/password",json={"current_password":old,"new_password":new}).status_code,200)
            self.assertEqual(first.get("/api/me").status_code,401)
            self.assertEqual(second.get("/api/me").status_code,401)
            self.assertEqual(first.post("/api/login",json={"email":email,"password":old}).status_code,401)
            self.assertEqual(first.post("/api/login",json={"email":email,"password":new}).status_code,200)
            self.assertEqual(first.patch("/api/users/"+email+"/status",json={"active":False}).status_code,403)
            self.api("PATCH","/users/"+email+"/status",{"active":False})
            self.assertEqual(first.get("/api/me").status_code,401)
            self.assertEqual(first.post("/api/login",json={"email":email,"password":new}).status_code,401)
            self.api("PATCH","/users/"+email+"/status",{"active":True})
            self.assertEqual(first.post("/api/login",json={"email":email,"password":new}).status_code,200)
            self.api("PATCH","/users/admin@medishift.demo/status",{"active":False},409)

if __name__=="__main__":unittest.main()
