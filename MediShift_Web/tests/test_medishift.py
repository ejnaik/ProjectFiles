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
        self.assertEqual(f["forecast_version"],"3")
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
        self.api("POST","/users",{"name":"Test Clinician","email":"staff@example.test","password":"StrongTest2026","role":"Staff","staff_id":"s01"})
        r=self.api("POST","/messages",{"receiver_email":"staff@example.test","subject":"Test roster","body":"Review schedule."})
        with TestClient(app) as clinician:
            self.assertEqual(clinician.post("/api/login",json={"email":"staff@example.test","password":"StrongTest2026"}).status_code,200)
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

    def test_13b_codespaces_proxy_origin(self):
        config={"MEDISHIFT_ENV":"local","MEDISHIFT_DEMO":"1","COOKIE_SECURE":"1",
                "CODESPACES":"true","CODESPACE_NAME":"test-space",
                "GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN":"app.github.dev",
                "PUBLIC_ORIGIN":"https://test-space-8000.app.github.dev"}
        headers={"host":"localhost:8000","origin":"http://localhost:8000","sec-fetch-site":"same-origin"}
        payload={"email":"admin@medishift.demo","password":"DemoShift!2026"}
        with patch.dict(os.environ,config), TestClient(app) as client:
            self.assertEqual(client.post("/api/login",json=payload,headers=headers).status_code,200)
            self.assertEqual(client.post("/api/login",json=payload,headers={**headers,"sec-fetch-site":"cross-site"}).status_code,403)
            self.assertEqual(client.post("/api/login",json=payload,headers={**headers,"host":"elsewhere"}).status_code,403)
            with patch.dict(os.environ,{"MEDISHIFT_ENV":"production"}):
                self.assertEqual(client.post("/api/login",json=payload,headers=headers).status_code,403)

    def test_14_schema_migration_and_compute_admission(self):
        from app.main import compute_slot
        from app.db import initialize
        initialize()
        with connect() as db:
            self.assertEqual([v["version"] for v in db.all("SELECT version FROM schema_migrations ORDER BY version")],[1,2,3,4])
        self.assertTrue(compute_slot.acquire(blocking=False))
        try:
            r=self.client.post("/api/forecasts",json={})
            self.assertEqual(r.status_code,503)
            self.assertEqual(r.headers["Retry-After"],"5")
            self.assertEqual(self.client.post("/api/rosters",json={"start":TODAY}).status_code,503)
        finally: compute_slot.release()

    def test_15_account_lifecycle(self):
        email="rotation@example.test"
        old="RotationTest26"; new="NewRotation2026"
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

    def test_16_portal_identity_and_authorization(self):
        from contextlib import ExitStack
        from app.db import DEMO_ACCOUNTS
        self.assertEqual(len(self.api("GET","/config")["demo_accounts"]),9)
        expected=("admin","operations","reception","hr","finance","doctor","nurse","pharmacist","lab")
        with ExitStack() as stack:
            clients={}
            for account,portal in zip(DEMO_ACCOUNTS,expected):
                email,_,role,sid,_=account
                c=stack.enter_context(TestClient(app))
                login=c.post("/api/login",json={"email":email,"password":"DemoShift!2026"})
                self.assertEqual(login.status_code,200,login.text)
                self.assertEqual(login.json()["portal"],portal)
                self.assertEqual(c.get("/api/me").json()["portal"],portal)
                d=c.get("/api/portal")
                self.assertEqual(d.status_code,200,d.text)
                self.assertEqual(d.json()["user"]["staff_id"],sid)
                clients[portal]=c
            reception,doctor,nurse=(clients[k] for k in ("reception","doctor","nurse"))
            for path in ("/staff","/rosters","/forecasts","/candidates","/audit","/dashboard","/my-schedule"):
                self.assertEqual(reception.get("/api"+path).status_code,403,path)
            # All roles have the minimal internal-message directory, not admin controls.
            self.assertTrue(all(set(x)=={"email","name","role"} for x in reception.get("/api/users").json()))
            self.assertEqual(reception.post("/api/users",json={"email":"blocked@example.test","name":"Blocked","role":"Admin","password":"NotAllowed2026"}).status_code,403)
            providers=reception.get("/api/appointment-providers").json()
            self.assertTrue(providers)
            self.assertTrue(all(set(x)=={"id","name","role"} and x["role"] in ("Doctor","Nurse") for x in providers))
            for kind in ("doctor","nurse","pharmacist","lab"):
                c=clients[kind]
                for path in ("/staff","/dashboard","/forecasts","/appointment-providers","/candidates"):
                    self.assertEqual(c.get("/api"+path).status_code,403,(kind,path))
                sid=c.get("/api/me").json()["staff_id"]
                actual=c.get("/api/my-schedule?start="+TODAY).json()["assignments"]
                with connect() as db:
                    expected_shifts=db.all("""SELECT f.day,f.shift,r.id AS roster_id FROM final_roster f
                      JOIN roster_runs r ON r.id=f.run_id WHERE r.status='Published' AND f.staff_id=?
                      AND f.day BETWEEN ? AND ? ORDER BY f.day,f.shift""",(sid,TODAY,(date.today()+timedelta(days=6)).isoformat()))
                self.assertEqual(actual,expected_shifts)
                for row in c.get("/api/rosters").json():
                    self.assertEqual(row["status"],"Published")
            for k in ("pharmacist","lab","hr","finance"):
                self.assertEqual(clients[k].get("/api/appointments").status_code,403,k)
            self.assertIn("pipeline",clients["hr"].get("/api/portal").json())
            self.assertIn("pipeline",clients["finance"].get("/api/portal").json())
            self.assertEqual(clients["finance"].get("/api/staff").status_code,403)
            self.assertEqual(clients["hr"].get("/api/workforce").status_code,403)
            booking={"patient_ref":"PORTAL-TEST","day":TODAY,"time_slot":"13:37","doctor_id":"s02","nurse_id":"s08","type":"Consultation"}
            r=reception.post("/api/appointments",json=booking)
            self.assertEqual(r.status_code,200,r.text)
            aid=r.json()["id"]
            self.assertEqual(reception.post("/api/appointments",json={**booking,"doctor_id":"s03"}).status_code,409)
            self.assertEqual(reception.post("/api/appointments",json={**booking,"time_slot":"13:38","nurse_id":"s02"}).status_code,422)
            for c in (doctor,nurse):
                rows=c.get("/api/appointments").json()
                self.assertIn(aid,{a["id"] for a in rows})
                self.assertNotIn("demo-visit",{a["id"] for a in rows})
                self.assertEqual(c.post("/api/appointments",json=booking).status_code,403)
                self.assertEqual(c.put("/api/appointments/"+aid,json=booking).status_code,403)
                self.assertEqual(c.patch("/api/appointments/"+aid,json={"status":"Completed"}).status_code,403)
            r=reception.put("/api/appointments/"+aid,json={**booking,"doctor_id":"s03","nurse_id":"s09"})
            self.assertEqual(r.status_code,200,r.text)
            for c in (doctor,nurse):
                self.assertNotIn(aid,{a["id"] for a in c.get("/api/appointments").json()})
            self.assertEqual(reception.put("/api/appointments/"+aid,json=booking).status_code,200)
            self.assertEqual(reception.patch("/api/appointments/"+aid,json={"status":"Checked in"}).status_code,200)
            self.assertEqual(reception.put("/api/appointments/"+aid,json=booking).status_code,409)
            self.assertEqual(reception.patch("/api/appointments/"+aid,json={"status":"Completed"}).status_code,200)
            self.assertEqual(reception.patch("/api/appointments/"+aid,json={"status":"Scheduled"}).status_code,409)

    def test_17_employee_onboarding_and_password_policy(self):
        base={"name":"Onboarding test","role":"Nurse"}
        generated=self.api("POST","/employees",base)
        self.assertTrue(generated["employee_id"].startswith("MS-"))
        self.assertTrue(8<=len(generated["temporary_password"])<=15)
        custom=self.api("POST","/employees",{**base,"role":"Doctor","employee_id":"TEST-ID-876","password":"abcdefgh"})
        self.assertEqual(custom["temporary_password"],"abcdefgh")
        self.api("POST","/employees",{**base,"employee_id":"TEST-ID-876"},409)
        for bad in ("1234567","a"*16):
            self.api("POST","/employees",{**base,"password":bad},422)
        with TestClient(app) as staff:
            self.assertEqual(staff.post("/api/login",json={"email":custom["employee_id"],"password":custom["temporary_password"]}).status_code,200)
            self.assertEqual(staff.get("/api/me").json()["portal"],"doctor")
            self.assertEqual(staff.post("/api/employees",json=base).status_code,403)
            self.assertEqual(staff.post("/api/logout",json={}).status_code,200)
            self.assertEqual(staff.post("/api/login",json={"email":custom["email"],"password":custom["temporary_password"]}).status_code,200)
        with connect() as db:
            self.assertNotEqual(db.one("SELECT password_hash FROM user_accounts WHERE email=?",(custom["email"],))["password_hash"],custom["temporary_password"])

if __name__=="__main__":unittest.main()
