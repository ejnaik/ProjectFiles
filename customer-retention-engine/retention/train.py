"""Train two XGBoost models on identical stratified splits; save reproducible artifacts."""
import argparse,json,platform,time
from pathlib import Path
import importlib.metadata as im
import joblib
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from .config import SEED,BASE_FEATURES
from .model import validate_data,fit_model,predict,top_metrics,paired_bootstrap
from .support import simulate_logs,read_logs,feature_rows

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--train',required=True,type=Path)
    parser.add_argument('--out',type=Path,default=Path('artifacts/local'))
    parser.add_argument('--sample',type=int,default=0,help='Optional stratified sample; 0 uses all rows')
    parser.add_argument('--logs',type=Path,help='Real pre-cutoff support CSV; omitted = synthetic logs')
    parser.add_argument('--extractor',choices=['offline','llm'],default='offline')
    parser.add_argument('--allow-remote',action='store_true',help='Authorize sending sanitized text to the configured LLM provider')
    parser.add_argument('--cache',type=Path,default=Path('data/private_cache/extraction.json'))
    parser.add_argument('--device',choices=['cpu','cuda'],default='cpu')
    parser.add_argument('--bootstrap',type=int,default=150)
    args=parser.parse_args()
    if args.extractor=='llm' and not args.allow_remote: parser.error('--llm extraction requires --allow-remote')
    if args.bootstrap<10: parser.error('--bootstrap must be at least 10')
    start=time.perf_counter()
    df=validate_data(pd.read_csv(args.train),True)
    original_n=len(df)
    if args.sample and args.sample<len(df):
        df,_=train_test_split(df,train_size=args.sample,stratify=df.Churn,random_state=SEED)
    df=df.reset_index(drop=True)
    # Never supply the target to the simulator or the classifier's input matrix.
    logs=read_logs(args.logs) if args.logs else simulate_logs(df[['id']+BASE_FEATURES])
    signals,stats=feature_rows(df.id,logs,args.extractor,args.cache if args.extractor=='llm' else None)
    df=pd.concat([df,signals],axis=1)
    y=df.Churn.eq('Yes').astype(int).to_numpy()
    development,holdout=train_test_split(np.arange(len(df)),test_size=.2,stratify=y,random_state=SEED)
    train,val=train_test_split(development,test_size=.25,stratify=y[development],random_state=SEED)
    assert not set(train)&set(val) and not set(holdout)&set(development)
    args.out.mkdir(parents=True,exist_ok=True)
    metrics={'dataset_rows_received':original_n,'rows_used':len(df),'seed':SEED,
             'split_sizes':{'train':len(train),'validation':len(val),'holdout':len(holdout)},
             'churn_rate':float(y.mean()),'support_source':'real_pre_cutoff' if args.logs else 'synthetic_target_blind',
             'extractor':args.extractor,'support_stats':stats,'device':args.device,'versions':{},
             'models':{}}
    holdout_scores={}; validation_scores={}
    for name in ('tabular','augmented'):
        print('Training',name,flush=True)
        bundle=fit_model(df.iloc[train],y[train],df.iloc[val],y[val],name=='augmented',args.device)
        pval=predict(bundle,df.iloc[val]); ph=predict(bundle,df.iloc[holdout])
        validation_scores[name]=pval; holdout_scores[name]=ph
        # Quantiles are chosen on validation, not on untouched holdout rows.
        bundle['thresholds']={'high':float(np.quantile(pval,.80)),'medium':float(np.quantile(pval,.50))}
        bundle['support_source']=metrics['support_source']; bundle['extractor']=args.extractor
        metrics['models'][name]={'validation':top_metrics(y[val],pval,df.id.iloc[val]),
            'holdout':top_metrics(y[holdout],ph,df.id.iloc[holdout]),
            'best_iteration':int(bundle['classifier'].best_iteration),'thresholds':bundle['thresholds']}
        # Save XGBoost as JSON for portability; joblib only for trusted fitted preprocessor.
        bundle['classifier'].save_model(args.out/f'{name}.xgb.json')
        bundle.pop('classifier')
        joblib.dump(bundle,args.out/f'{name}.joblib',compress=3)
    a=metrics['models']['tabular']['holdout']['recall_at_20']; b=metrics['models']['augmented']['holdout']['recall_at_20']
    metrics['holdout_recall_delta_pp']=100*(b-a)
    metrics['holdout_relative_recall_change_pct']=100*(b-a)/a if a else None
    metrics['paired_bootstrap_ci_delta_pp']=[100*i for i in paired_bootstrap(y[holdout],holdout_scores['tabular'],holdout_scores['augmented'],df.id.iloc[holdout],args.bootstrap)]
    metrics['bootstrap_replicates']=args.bootstrap
    metrics['recommended_model']='tabular' if not args.logs else max(metrics['models'],key=lambda n:metrics['models'][n]['validation']['recall_at_20'])
    # Observational subgroup diagnostic only; not a fairness certification.
    fairness={}
    for col in ('gender','SeniorCitizen'):
        if col not in df: continue
        fairness[col]={}
        for value in df[col].unique():
            mask=(df[col].iloc[holdout].to_numpy()==value)
            if mask.sum()>=30 and len(set(y[holdout][mask]))==2:
                fairness[col][str(value)]=top_metrics(y[holdout][mask],holdout_scores['tabular'][mask],df.id.iloc[holdout][mask])
    metrics['subgroup_diagnostics_tabular']=fairness
    for lib in ('numpy','pandas','scikit-learn','xgboost','shap','joblib'):
        metrics['versions'][lib]=im.version(lib)
    metrics['versions']['python']=platform.python_version()
    metrics['elapsed_seconds']=round(time.perf_counter()-start,2)
    (args.out/'metrics.json').write_text(json.dumps(metrics,indent=2),encoding='utf-8')
    print(json.dumps({k:metrics[k] for k in ('rows_used','models','holdout_recall_delta_pp','paired_bootstrap_ci_delta_pp','elapsed_seconds')},indent=2),flush=True)

if __name__=='__main__':main()
