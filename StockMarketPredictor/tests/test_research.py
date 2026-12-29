import datetime as dt,io,os,tempfile,unittest
from unittest.mock import patch
from pathlib import Path
import numpy as np,pandas as pd
import research_uploads as u
import research_sources as s
from openpyxl import Workbook
from pypdf import PdfWriter
class TestResearch(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.patch=patch.object(u,"DATA_ROOT",Path(self.temp.name));self.patch.start()
        self.token=u.new_workspace()
    def tearDown(self):self.patch.stop();self.temp.cleanup()
    def test_csv_and_group_and_isolation(self):
        f=u.add_file(self.token,"demo.csv",b"firm,profit,leverage\nA,10,0.3\nA,20,0.4\nB,30,0.5\n")
        tid=f["tables"][0]["id"]
        self.assertEqual(u.table_query(self.token,{f["id"]},tid,"sum","profit")["value"],60)
        self.assertEqual(u.table_query(self.token,{f["id"]},tid,"mean","profit","firm")["data"][0],{"group":"B","value":30.0})
        self.assertAlmostEqual(u.table_query(self.token,{f["id"]},tid,"correlation","profit",other="leverage")["pearson_r"],1)
        with self.assertRaises(ValueError):u.get_table(self.token,set(),tid)
        with self.assertRaises(ValueError):u.get_table(u.new_workspace(),{f["id"]},tid)
        with self.assertRaises(ValueError):u.list_files("a"*48)
        u.remove_file(self.token,f["id"]);self.assertEqual(u.list_files(self.token),[])
    def test_excel_multiple_sheets(self):
        w=Workbook();w.active.title="Income";w.active.append(["Revenue","Profit"]);w.active.append([100,12]);w.active.append([200,24]);ws=w.create_sheet("Balance");ws.append(["Assets","Debt"]);ws.append([220,50]);b=io.BytesIO();w.save(b)
        f=u.add_file(self.token,"company.xlsx",b.getvalue());self.assertEqual(len(f["tables"]),2)
        r=u.table_profile(self.token,{f["id"]},f["tables"][0]["id"])
        self.assertEqual(r["rows"],2);self.assertEqual(r["columns"][0]["mean"],150)
    def test_pdf_text_and_page(self):
        # Programmatic text-only PDF fixture via reportlab, when present; pypdf below verifies blank rejection.
        try:from reportlab.pdfgen import canvas
        except ImportError:self.skipTest("Optional reportlab fixture generation not installed")
        b=io.BytesIO();c=canvas.Canvas(b);c.drawString(50,700,"Revenue rose to 120 million during fiscal year.");c.showPage();c.drawString(50,700,"Debt and liquidity improved.");c.save()
        f=u.add_file(self.token,"report.pdf",b.getvalue());hits=u.search_documents(self.token,{f["id"]},"revenue million")
        self.assertTrue(hits);self.assertIn("page 1",hits[0]["position"]);self.assertIn("120 million",hits[0]["body"])
        self.assertEqual(u.search_documents(u.new_workspace(),{f["id"]},"revenue"),[])
    def test_bad_uploads(self):
        for name,raw in [("evil.py",b"print(1)"),("unreadable.pdf",b"not a pdf"),("empty.csv",b"")]:
            with self.assertRaises(ValueError):u.add_file(self.token,name,raw)
        w=PdfWriter();w.add_blank_page(width=100,height=100);b=io.BytesIO();w.write(b)
        with self.assertRaises(ValueError):u.add_file(self.token,"blank.pdf",b.getvalue())
    def test_panel(self):
        path=Path(__file__).resolve().parents[1]/"web"/"sample_financial_panel.csv"
        f=u.add_file(self.token,path.name,path.read_bytes());tid=f["tables"][0]["id"]
        result=u.table_regime_regression(self.token,{f["id"]},tid,"roa","leverage","policy_rate_pct",3,"issuer")
        self.assertEqual(result["n"],32);self.assertIn("high_rate_slope",result)
        self.assertTrue(np.isfinite(result["r_squared"]))
    def test_sec_facts_cutoff_and_ratios(self):
        def fact(v,flow=False,filed="2023-02-01"):
            d={"end":"2022-12-31","filed":filed,"form":"10-K","val":v,"accn":"fixture"}
            if flow:d["start"]="2022-01-01"
            return d
        us={tag:{"units":{"USD":[fact(val,flow),fact(val*100,flow,"2025-01-01")]}} for tag,val,flow in [("Revenues",100,True),("NetIncomeLoss",20,True),("Assets",200,False),("Liabilities",80,False),("StockholdersEquity",120,False)]}
        with patch.object(s,"sec_id",return_value=("0000000001","Mock")),patch.object(s,"_companyfacts",return_value={"facts":{"us-gaap":us}}):
            result=s.fundamentals("MOCK",dt.date(2024,1,1))
        r=result["records"][0];self.assertEqual(r["net_income"],20);self.assertAlmostEqual(r["roa_ending_assets"],.1);self.assertAlmostEqual(r["liabilities_to_assets"],.4);self.assertIsNone(r["long_term_debt_to_equity"])
    def test_fred_vintage_and_missing(self):
        cut=dt.date(2024,1,1)
        with patch.dict(os.environ,{"FRED_API_KEY":"fixture-key"}),patch.object(s,"_json",return_value={"observations":[{"date":"2023-11-01","value":"5.3"},{"date":"2023-12-01","value":"."},{"date":"2025-01-01","value":"8"}]}) as req:
            d=s.macro("FEDFUNDS",cut);self.assertEqual(len(d["records"]),1);self.assertEqual(req.call_args.kwargs["params"]["realtime_start"],str(cut))
        with patch.dict(os.environ,{"FRED_API_KEY":""}):
            with self.assertRaises(ValueError):s.macro("FEDFUNDS",cut)
    def test_regression(self):
        rng=np.random.default_rng(10);x=np.arange(40);y=3+2*x+rng.normal(size=40)
        d=s.regression(y,np.column_stack([np.ones(40),x]),["const","x"]);self.assertAlmostEqual(d["coefficients"][1]["coefficient"],2,places=1);self.assertEqual(d["n"],40)
        with self.assertRaises(ValueError):s.regression(y,np.column_stack([x,x]),["a","b"])
if __name__=="__main__":unittest.main()
