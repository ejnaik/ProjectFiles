import unittest,sys
from pathlib import Path
import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app_analytics import read_daily, read_intervals, filter_daily, compute_kpis, solve_scenario, error_metrics, SEASONS
ROOT=Path(__file__).resolve().parents[1]

class TestWebAnalytics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.daily=read_daily()
    def test_summary(self):
        k=compute_kpis(self.daily)
        self.assertEqual(k['sales'],12972051)
        self.assertEqual(k['redemptions'],12785293)
        self.assertEqual(k['observed_days'],3882)
        self.assertEqual(k['eligible_days'],3864)
        self.assertEqual(k['observed_buckets'],261538)
    def test_filter_and_reconcile(self):
        d=filter_daily(self.daily,'2025-01-01','2025-12-21',SEASONS,'Weekends')
        self.assertTrue(d.weekend.all())
        r=read_intervals()
        self.assertEqual(d.redemptions.sum(),r.loc[r.date.isin(d.date),'redemptions'].sum())
    def test_optimization(self):
        p=pd.read_csv(ROOT/'outputs/bi/capacity_plan.csv').query("scenario=='Reference'")
        plan,m=solve_scenario(p.demand,19609.11480490025,400,6,45)
        self.assertLessEqual(plan.dispatches.sum(),45)
        self.assertTrue((plan.dispatches<=6).all())
        self.assertTrue(np.allclose(plan.uncovered_demand,np.maximum(plan.demand-plan.capacity,0)))
        self.assertAlmostEqual(m['coverage'],91.169,places=2)
    def test_metrics(self):
        p=pd.read_csv(ROOT/'outputs/bi/test_predictions.csv')
        m=error_metrics(p.actual,p['Histogram gradient boosting'])
        self.assertAlmostEqual(m['mae'],1027.9363,places=2)
        self.assertAlmostEqual(m['wape'],23.75899,places=2)
    def test_all_pages(self):
        try: from streamlit.testing.v1 import AppTest
        except ImportError: self.skipTest('Install requirements-web.txt for page tests.')
        app=AppTest.from_file(str(ROOT/'streamlit_app.py'),default_timeout=60).run()
        self.assertFalse(app.exception)
        for name in ['Demand diagnostics','Demand profiles','Forecast intelligence','Capacity planning','Data quality','Data explorer','Methodology','Overview']:
            app.radio(key='page').set_value(name).run()
            self.assertFalse(app.exception,msg=name)
            if name=='Capacity planning':
                app.slider(key='mult_Reference').set_value(1.25).run()
                self.assertFalse(app.exception)
                self.assertEqual(app.metric[2].value,'73.4%')
            if name=='Forecast intelligence':
                app.selectbox[0].set_value('Weekly naive').run()
                self.assertFalse(app.exception)
                self.assertEqual(app.metric[0].value,'1,526.7')

if __name__=='__main__':unittest.main()
