"""Serving layer shared by the API and tests. All case data shipped with the demo is fictional."""
from functools import lru_cache
import json
import os
from pathlib import Path
from typing import Literal
import joblib
import pandas as pd
from pydantic import BaseModel,ConfigDict,Field
from .config import ARTIFACTS,ROOT
from .model import predict,explain,load_classifier
from .support import feature_rows
from .agent import RetentionAgent

YesNo=Literal['Yes','No']
InternetFeature=Literal['Yes','No','No internet service']
class Customer(BaseModel):
    model_config=ConfigDict(extra='forbid')
    id:int
    tenure:int=Field(ge=0,le=120)
    PhoneService:YesNo
    MultipleLines:Literal['Yes','No','No phone service']
    InternetService:Literal['DSL','Fiber optic','No']
    OnlineSecurity:InternetFeature
    OnlineBackup:InternetFeature
    DeviceProtection:InternetFeature
    TechSupport:InternetFeature
    StreamingTV:InternetFeature
    StreamingMovies:InternetFeature
    Contract:Literal['Month-to-month','One year','Two year']
    PaperlessBilling:YesNo
    PaymentMethod:Literal['Electronic check','Mailed check','Bank transfer (automatic)','Credit card (automatic)']
    MonthlyCharges:float=Field(ge=0,le=10000,allow_inf_nan=False)
    TotalCharges:float=Field(ge=0,le=1000000,allow_inf_nan=False)

class Case(BaseModel):
    model_config=ConfigDict(extra='forbid')
    customer:Customer
    support_text:str=Field(default='',max_length=6000)
    consent:bool=False
    days_since_offer:int|None=Field(default=None,ge=0)
    label:str=''

class ScoreRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    case:Case
    model:Literal['tabular','augmented']='tabular'
    allow_remote_extraction:bool=False
    use_llm:bool=False

class RetentionService:
    def __init__(self,artifact_dir=ARTIFACTS):
        self.path=Path(artifact_dir)
        self.metrics=json.loads((self.path/'metrics.json').read_text())
        self.bundles={}
        for name in ['tabular','augmented']:
            # Only load joblib files you created/trust: pickle-based artifacts can execute code.
            bundle=joblib.load(self.path/f'{name}.joblib')
            clf=load_classifier(self.path/f'{name}.xgb.json')
            clf.set_params(device='cpu',n_jobs=1 if os.getenv('RETENTION_PUBLIC_DEMO')=='1' else 2)
            bundle['classifier']=clf; self.bundles[name]=bundle
        self.agent=RetentionAgent()
        cases=json.loads((ROOT/'data'/'demo_cases.json').read_text())
        self.cases={c.customer.id:c for c in map(Case.model_validate,cases)}

    def row(self,case,model,allow_remote):
        bundle=self.bundles[model]
        # Keep the augmented inference feature extractor consistent with its training mode.
        # Tabular models never consume these features, but policy filtering can use them.
        mode=bundle['extractor'] if model=='augmented' else 'offline'
        if mode=='llm' and not allow_remote:
            raise ValueError('This augmented artifact requires authorized remote extraction.')
        f,_=feature_rows([case.customer.id],{case.customer.id:case.support_text},mode)
        return pd.concat([pd.DataFrame([case.customer.model_dump()]),f],axis=1)

    def score(self,req,include_explanation=True):
        row=self.row(req.case,req.model,req.allow_remote_extraction)
        bundle=self.bundles[req.model]
        p=float(predict(bundle,row)[0]); thresholds=bundle['thresholds']
        tier='high' if p>=thresholds['high'] else ('medium' if p>=thresholds['medium'] else 'low')
        result={'id':req.case.customer.id,'model':req.model,'score':p,'tier':tier,
                'thresholds':thresholds,'support_source':bundle['support_source'],
                'extractor':bundle['extractor'] if req.model=='augmented' else 'offline (policy only)',
                'experimental':req.model=='augmented' and bundle['support_source'].startswith('synthetic'),
                'support_features':row.filter(regex='^support_').iloc[0].to_dict()}
        if include_explanation: result.update(explain(bundle,row))
        return result,row

    def plan(self,req):
        risk,row=self.score(req)
        result=self.agent.run(row.iloc[0].to_dict(),risk['drivers'],risk['score'],risk['tier'],
                              req.case.consent,req.case.days_since_offer,req.use_llm)
        return {'risk':risk,'plan':result}

    def queue(self,model='tabular'):
        if self.bundles[model]['extractor']=='llm' and model=='augmented':
            raise ValueError('Queue disabled for remote extraction; score explicitly authorized cases instead.')
        out=[]
        for cid,case in self.cases.items():
            r,_=self.score(ScoreRequest(case=case,model=model),include_explanation=False)
            out.append({'id':cid,'label':case.label,'score':r['score'],'tier':r['tier'],
                        'consent':case.consent,'monthly_charges':case.customer.MonthlyCharges})
        return sorted(out,key=lambda r:(-r['score'],r['id']))

@lru_cache(maxsize=1)
def get_service(): return RetentionService()
