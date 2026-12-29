import unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
import pandas as pd
from pipeline import load_data, aggregate, features, optimize_capacity

class FerryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d,cls.q=load_data(); cls.daily=aggregate(cls.d)
    def test_snapshot_reconciles(self):
        self.assertEqual(len(self.d),261538)
        self.assertEqual(self.d.sales.sum(),12972051)
        self.assertEqual(self.d.redemptions.sum(),12785293)
        self.assertEqual(self.daily.redemptions.sum(),self.d.redemptions.sum())
    def test_missing_not_zero(self):
        absent=self.daily[~self.daily.observed]
        self.assertEqual(len(absent),6)
        self.assertTrue(absent.redemptions.isna().all())
        self.assertTrue(self.daily.loc[self.daily.eligible,'observed_buckets'].ge(24).all())
    def test_no_target_leakage(self):
        y=self.daily.redemptions.where(self.daily.eligible)
        time=pd.Timestamp('2025-07-01'); x=features(y).loc[time]
        modified=y.copy();modified.loc[time:]=999999
        pd.testing.assert_series_equal(x,features(modified).loc[time])
    def test_milp_constraints(self):
        demand=np.array([0,700,1300,200])
        trips,cap,short=optimize_capacity(demand,seats=400,max_trips=3,budget=5)
        self.assertTrue(np.all(trips>=0));self.assertTrue(np.all(trips<=3))
        self.assertLessEqual(trips.sum(),5)
        self.assertTrue(np.all(cap+short>=demand-1e-8))
        self.assertTrue(np.allclose(short,np.maximum(0,demand-cap)))
if __name__=='__main__':unittest.main()
