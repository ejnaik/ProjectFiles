"""Preprocessing, XGBoost training, ranking metrics and faithful SHAP explanations."""
import math
import os
import gzip
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.metrics import roc_auc_score, average_precision_score, brier_score_loss
from xgboost import XGBClassifier
from .config import NUMERIC,CATEGORICAL,BASE_FEATURES,SUPPORT_FEATURES

def validate_data(df, labeled=False):
    required=set(BASE_FEATURES+['id']+(['Churn'] if labeled else []))
    if required-set(df): raise ValueError(f'Missing columns: {required-set(df)}')
    if df.id.isna().any() or df.id.duplicated().any(): raise ValueError('IDs must be unique and non-null')
    if labeled and not set(df.Churn.unique()) <= {'Yes','No'}: raise ValueError('Churn must contain Yes/No only')
    for col in NUMERIC:
        df[col]=pd.to_numeric(df[col],errors='raise')
        if (df[col].dropna()<0).any(): raise ValueError(f'Negative {col}')
    return df

def fit_model(train, y_train, val, y_val, augmented, device='cpu'):
    # Fit the transformer ONLY on training rows to avoid information leakage.
    nums=NUMERIC+(SUPPORT_FEATURES if augmented else [])
    pre=ColumnTransformer([
        ('num',SimpleImputer(strategy='median'),nums),
        ('cat',Pipeline([('impute',SimpleImputer(strategy='most_frequent')),
                         ('onehot',OneHotEncoder(handle_unknown='ignore',sparse_output=False,dtype=np.float32))]),CATEGORICAL)
    ], verbose_feature_names_out=False)
    x_train=pre.fit_transform(train).astype(np.float32)
    x_val=pre.transform(val).astype(np.float32)
    # Early stopping on validation only. Same settings/splits for the two models.
    clf=XGBClassifier(n_estimators=350,max_depth=5,learning_rate=.055,
        subsample=.85,colsample_bytree=.85,min_child_weight=12,reg_lambda=4,
        objective='binary:logistic',eval_metric='aucpr',early_stopping_rounds=30,
        tree_method='hist',device=device,random_state=42,n_jobs=4)
    clf.fit(x_train,y_train,eval_set=[(x_val,y_val)],verbose=False)
    return {'preprocessor':pre,'classifier':clf,'augmented':augmented,
            'features':BASE_FEATURES+(SUPPORT_FEATURES if augmented else [])}

def load_classifier(path):
    """Load locally trained JSON or the byte-for-byte identical compressed Git artifact."""
    clf=XGBClassifier()
    if path.exists():
        clf.load_model(path)
    else:
        with gzip.open(str(path)+'.gz','rb') as stream:
            clf.load_model(bytearray(stream.read()))
    return clf

def predict(bundle, df):
    return bundle['classifier'].predict_proba(bundle['preprocessor'].transform(df).astype(np.float32))[:,1]

def top_metrics(y,p,ids,fraction=.2):
    y=np.asarray(y); p=np.asarray(p); ids=np.asarray(ids)
    k=max(1,math.ceil(len(y)*fraction))
    # Stable, auditable tie-breaker; ID is never a model predictor.
    order=np.lexsort((ids,-p))[:k]
    positives=int(y.sum()); hits=int(y[order].sum())
    precision=hits/k; recall=hits/positives if positives else 0
    return {'population':len(y),'churners':positives,'contact_capacity':k,'captured_churners':hits,
            'recall_at_20':recall,'precision_at_20':precision,
            'lift_at_20':precision/(positives/len(y)) if positives else 0,
            'roc_auc':float(roc_auc_score(y,p)),'pr_auc':float(average_precision_score(y,p)),
            'brier':float(brier_score_loss(y,p))}

def paired_bootstrap(y,a,b,ids,n=150,seed=42):
    """Paired nonparametric bootstrap: both model scores use identical sampled customers."""
    rng=np.random.default_rng(seed); y=np.asarray(y); ids=np.asarray(ids)
    ds=[]
    for _ in range(n):
        ix=rng.integers(0,len(y),len(y)); yy=y[ix]
        k=math.ceil(.2*len(ix))
        if not yy.sum(): continue
        def r(p):
            return yy[np.lexsort((ids[ix],-p[ix]))[:k]].sum()/yy.sum()
        ds.append(float(r(b)-r(a)))
    return [float(q) for q in np.quantile(ds,[.025,.975])]

def explain(bundle, row):
    """Exact TreeSHAP in log-odds space, aggregated from one-hot columns to source fields.
    A contribution is directional model attribution, NOT causal impact.
    """
    pre=bundle['preprocessor']; clf=bundle['classifier']
    x=pre.transform(row).astype(np.float32)
    # Use the same early-stopped tree count as predict_proba.
    booster=clf.get_booster()[:clf.best_iteration+1]
    # Render's free service uses the exact native TreeSHAP implementation
    # built into XGBoost, avoiding the additional SHAP runtime import.
    if os.getenv('RETENTION_NATIVE_TREESHAP') == '1':
        from xgboost import DMatrix
        contributions = booster.predict(DMatrix(x, nthread=1), pred_contribs=True)[0]
        values, base = contributions[:-1], float(contributions[-1])
    else:
        import shap
        exp=shap.TreeExplainer(booster)(x)
        values=np.asarray(exp.values)[0]; base=float(np.asarray(exp.base_values).reshape(-1)[0])
    names=list(pre.get_feature_names_out())
    numeric=NUMERIC+(SUPPORT_FEATURES if bundle['augmented'] else [])
    groups={name:0. for name in numeric+CATEGORICAL}
    for name, val in zip(names,values):
        source=name if name in groups else next(c for c in CATEGORICAL if name.startswith(c+'_'))
        groups[source]+=float(val)
    rows=[{'feature':name,'value':str(row.iloc[0][name]),'shap_log_odds':value}
          for name,value in groups.items()]
    rows.sort(key=lambda d:abs(d['shap_log_odds']),reverse=True)
    log_odds=base+sum(groups.values())
    return {'base_log_odds':base,'reconstructed_probability':float(1/(1+np.exp(-log_odds))),
            'drivers':rows}
