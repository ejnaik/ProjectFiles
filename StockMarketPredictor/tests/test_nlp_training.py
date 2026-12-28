import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import pandas as pd
from train_classifier import train
class TestTraining(unittest.TestCase):
    def test_train_smoke(self):
        # Toy fixtures validate mechanics only. They are never shipped as a trained model or real score.
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            data=[]
            for i in range(6):
                data.extend([(f"strong growth beats estimates {i}","bullish"),(f"weak profit losses warning {i}","bearish"),(f"quarterly routine announcement {i}","neutral")])
            test=[("strong growth beat projections","bullish"),("weak earnings warning loss","bearish"),("routine corporate announcement","neutral"),data[0]]
            a=root/"train.csv";b=root/"test.csv";pd.DataFrame(data,columns=["text","label"]).to_csv(a,index=False);pd.DataFrame(test,columns=["text","label"]).to_csv(b,index=False)
            with patch("train_classifier.ROOT",root):
                m=train("sentiment",a,b)
                self.assertEqual(m["test_duplicates_removed"],1);self.assertEqual(m["test_rows"],3)
                self.assertTrue((root/"artifacts"/"sentiment_model.joblib").exists())
