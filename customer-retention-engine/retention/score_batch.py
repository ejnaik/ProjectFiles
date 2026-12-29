"""Score the user's unlabeled test CSV; never use it to report performance."""
import argparse
from pathlib import Path
import joblib
import pandas as pd
from .model import validate_data,predict,load_classifier
from .config import ARTIFACTS
from .support import read_logs,feature_rows

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--test',required=True,type=Path); p.add_argument('--out',required=True,type=Path)
    p.add_argument('--artifacts',type=Path,default=ARTIFACTS); p.add_argument('--model',choices=['tabular','augmented'],default='tabular')
    p.add_argument('--logs',type=Path); p.add_argument('--allow-remote',action='store_true')
    a=p.parse_args(); df=validate_data(pd.read_csv(a.test))
    b=joblib.load(a.artifacts/f'{a.model}.joblib'); clf=load_classifier(a.artifacts/f'{a.model}.xgb.json')
    clf.set_params(device='cpu',n_jobs=4); b['classifier']=clf
    if a.model=='augmented':
        if b['extractor']=='llm' and not a.allow_remote: p.error('Remote extraction requires explicit permission')
        if not a.logs: p.error('Augmented batch scoring requires historical support logs; use tabular for the supplied test CSV')
        sig,_=feature_rows(df.id,read_logs(a.logs),b['extractor'],Path('data/private_cache/extraction.json'))
        df=pd.concat([df,sig],axis=1)
    scores=predict(b,df)
    out=pd.DataFrame({'id':df.id,'churn_probability':scores})
    order=out.sort_values(['churn_probability','id'],ascending=[False,True]).index
    out.loc[order,'priority_rank']=range(1,len(out)+1)
    out['priority_rank']=out['priority_rank'].astype(int)
    a.out.parent.mkdir(parents=True,exist_ok=True); out.to_csv(a.out,index=False)
    print(f'Scored {len(out):,} customers. Test has no labels, so no evaluation metrics are claimed.')
if __name__=='__main__':main()
