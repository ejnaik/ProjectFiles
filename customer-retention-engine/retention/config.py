"""Shared schema and settings. Do not allow IDs or protected attributes into the model."""
from pathlib import Path
import os
ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = Path(os.getenv('RETENTION_ARTIFACT_DIR', str(ROOT / 'artifacts' / 'demo')))
POLICY_PATH = ROOT / 'policies' / 'playbook.json'
SEED = 42
TARGET = 'Churn'
ID = 'id'
# Gender and age proxies / household status are excluded from scoring and offer selection.
# This does not prove fairness: correlated service/contract features can remain.
NUMERIC = ['tenure', 'MonthlyCharges', 'TotalCharges']
CATEGORICAL = ['PhoneService','MultipleLines','InternetService','OnlineSecurity',
               'OnlineBackup','DeviceProtection','TechSupport','StreamingTV',
               'StreamingMovies','Contract','PaperlessBilling','PaymentMethod']
BASE_FEATURES = NUMERIC + CATEGORICAL
SUPPORT_FEATURES = ['support_present','support_sentiment','support_urgency','support_issue_count',
                    'support_billing','support_reliability','support_cancellation','support_unresolved']
FEATURES = BASE_FEATURES + SUPPORT_FEATURES
