"""Reproducible ticket-demand intelligence. All outputs are from the bundled snapshot."""
from pathlib import Path
import argparse, json, sqlite3
import numpy as np
import pandas as pd
from scipy import stats
from scipy.optimize import milp, Bounds, LinearConstraint
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.metrics import mean_absolute_error, mean_squared_error, silhouette_score
from sklearn.cluster import KMeans
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
OUT = ROOT/'outputs'; BI = OUT/'bi'; FIG = OUT/'figures'
DOW = ['Mon','Tue','Wed','Thu','Fri','Sat','Sun']
SEASONS = ['Winter','Spring','Summer','Autumn']
SEED = 42

def season(m):
    return np.select([m.isin([12,1,2]),m.isin([3,4,5]),m.isin([6,7,8])],SEASONS[:3],default='Autumn')

def load_data(path=None):
    files=[Path(path)] if path else sorted((ROOT/'data/raw').glob('*.csv.gz'))
    if not files: raise FileNotFoundError('Place source CSV in data/raw or use --input.')
    raw=pd.concat([pd.read_csv(f) for f in files],ignore_index=True)
    expected=['_id','Timestamp','Redemption Count','Sales Count']
    if set(raw.columns)!=set(expected): raise ValueError('Expected columns: '+str(expected))
    d=raw.rename(columns={'_id':'id','Timestamp':'timestamp','Redemption Count':'redemptions','Sales Count':'sales'})
    d.timestamp=pd.to_datetime(d.timestamp,errors='coerce')
    for c in ['redemptions','sales']: d[c]=pd.to_numeric(d[c],errors='coerce')
    invalid=d.timestamp.isna()|d[['sales','redemptions']].isna().any(axis=1)|(d[['sales','redemptions']]<0).any(axis=1)|(d[['sales','redemptions']]%1!=0).any(axis=1)
    invalid |= (d.timestamp.dt.minute%15!=0)|(d.timestamp.dt.second!=0)
    duplicate=d.duplicated()
    conflicting=d.loc[~invalid & ~duplicate,'timestamp'].duplicated(keep=False)
    if conflicting.any(): raise ValueError('Conflicting duplicate timestamps; resolve before analysis.')
    d=d.loc[~invalid & ~duplicate].sort_values('timestamp').reset_index(drop=True)
    if d.empty: raise ValueError('No valid observations.')
    d[['sales','redemptions']]=d[['sales','redemptions']].astype('int64')
    d['date']=d.timestamp.dt.normalize(); d['year']=d.timestamp.dt.year
    d['month']=d.timestamp.dt.month; d['weekday']=d.timestamp.dt.dayofweek
    d['hour']=d.timestamp.dt.hour; d['quarter']=d.hour*4+d.timestamp.dt.minute//15
    d['weekend']=d.weekday>=5; d['season']=season(d.month)
    q={'raw_rows':len(raw),'valid_rows':len(d),'invalid_rows':int(invalid.sum()),'exact_duplicate_rows':int(duplicate.sum()),
       'first_timestamp':str(d.timestamp.min()),'last_timestamp':str(d.timestamp.max()),
       'calendar_buckets':int((d.timestamp.max()-d.timestamp.min())/pd.Timedelta(minutes=15))+1,
       'recorded_zero_sales':int((d.sales==0).sum()),'recorded_zero_redemptions':int((d.redemptions==0).sum())}
    q['unobserved_buckets_in_span']=q['calendar_buckets']-len(d)
    return d,q

def aggregate(d):
    daily=d.groupby('date').agg(sales=('sales','sum'),redemptions=('redemptions','sum'),observed_buckets=('id','size'),
                                max_15min_redemptions=('redemptions','max'))
    daily=daily.reindex(pd.date_range(daily.index.min(),daily.index.max(),freq='D',name='date'))
    daily.observed_buckets=daily.observed_buckets.fillna(0).astype(int)
    daily['year']=daily.index.year; daily['month']=daily.index.month
    daily['weekday']=daily.index.dayofweek; daily['weekend']=daily.weekday>=5; daily['season']=season(daily.month)
    daily['observed']=daily.observed_buckets>0
    daily['low_coverage']=(daily.observed_buckets<24)
    daily.loc[[daily.index[0],daily.index[-1]],'low_coverage']=True
    daily['eligible']=daily.observed & ~daily.low_coverage
    daily['net_sales_minus_redemptions']=daily.sales-daily.redemptions
    daily['rolling_7d_redemptions']=daily.redemptions.rolling(7,min_periods=5).mean()
    return daily

def summary(daily,keys):
    z=daily.reset_index().groupby(keys,observed=True).agg(
        sales=('sales',lambda s:s.sum(min_count=1)),redemptions=('redemptions',lambda s:s.sum(min_count=1)),
        calendar_days=('date','size'),observed_days=('observed','sum'),eligible_days=('eligible','sum'),
        observed_buckets=('observed_buckets','sum'),avg_daily_redemptions=('redemptions','mean'),
        median_daily_redemptions=('redemptions','median'),peak_daily_redemptions=('redemptions','max')).reset_index()
    z['redemption_to_sales_ratio']=z.redemptions/z.sales.replace(0,np.nan)
    return z

def analytics(d,daily,q):
    BI.mkdir(parents=True,exist_ok=True); FIG.mkdir(parents=True,exist_ok=True)
    daily.to_csv(BI/'daily.csv',float_format='%.4f')
    for name,keys in [('annual',['year']),('monthly',['year','month']),('seasonal',['year','season']),('weekday',['year','weekday']),('segment',['year','season','weekend'])]:
        summary(daily,keys).to_csv(BI/f'{name}.csv',index=False,float_format='%.4f')
    hourly=d.groupby(['year','season','weekday','hour']).agg(sales=('sales','sum'),redemptions=('redemptions','sum'),
                      observed_buckets=('id','size'),mean_redemptions=('redemptions','mean'),p90_redemptions=('redemptions',lambda x:x.quantile(.9))).reset_index()
    hourly.to_csv(BI/'hourly_segments.csv',index=False,float_format='%.3f')
    quarter=d.groupby(['weekday','quarter']).agg(mean_redemptions=('redemptions','mean'),median_redemptions=('redemptions','median'),
              p90_redemptions=('redemptions',lambda x:x.quantile(.9)),observed_buckets=('id','size')).reset_index()
    quarter.to_csv(BI/'quarter_hour_heatmap.csv',index=False,float_format='%.3f')
    gap=daily.loc[~daily.eligible,['observed_buckets','sales','redemptions','observed']]
    gap.to_csv(BI/'coverage_flags.csv')
    # Robust anomaly score compares an eligible day against its own weekday's last 12 eligible observations.
    series=daily.redemptions.where(daily.eligible)
    median=series.groupby(daily.weekday).transform(lambda x:x.shift(1).rolling(12,min_periods=6).median())
    mad=series.groupby(daily.weekday).transform(lambda x:x.shift(1).rolling(12,min_periods=6).apply(lambda a:np.nanmedian(np.abs(a-np.nanmedian(a))),raw=True))
    score=(series-median)/(1.4826*mad.replace(0,np.nan))
    anomalies=pd.DataFrame({'redemptions':series,'trailing_weekday_median':median,'robust_z':score})
    anomalies.loc[score.abs()>4].sort_values('robust_z',key=abs,ascending=False).to_csv(BI/'anomalies.csv',float_format='%.3f')
    eligible=daily[daily.eligible].copy()
    # Compare weekend and weekday average within complete eligible weeks, then bootstrap whole weeks.
    e=eligible.copy(); e['week_start']=e.index-pd.to_timedelta(e.weekday,unit='D')
    wk=e.groupby('week_start').agg(n=('redemptions','count'))
    paired=e.groupby(['week_start','weekend']).redemptions.mean().unstack().loc[wk.n==7].dropna()
    delta=(paired[True]-paired[False]).to_numpy()
    rng=np.random.default_rng(SEED)
    boot=rng.choice(delta,size=(3000,len(delta)),replace=True).mean(axis=1)
    corr=stats.spearmanr(eligible.sales,eligible.redemptions).statistic
    lags=[]
    for lag in range(-7,8):
        a=pd.concat([daily.sales.where(daily.eligible).shift(lag),series],axis=1).dropna()
        lags.append({'sales_lag_days':lag,'spearman':float(stats.spearmanr(a.iloc[:,0],a.iloc[:,1]).statistic),'pairs':len(a)})
    pd.DataFrame(lags).to_csv(BI/'sales_redemption_lags.csv',index=False)
    vals=d.redemptions.sort_values(ascending=False)
    q.update({'total_sales':int(d.sales.sum()),'total_redemptions':int(d.redemptions.sum()),
          'calendar_days':len(daily),'observed_days':int(daily.observed.sum()),'eligible_days':int(daily.eligible.sum()),
          'low_coverage_or_boundary_days':int(daily.low_coverage.sum()),'peak_day':str(daily.redemptions.idxmax().date()),
          'peak_day_redemptions':int(daily.redemptions.max()),'peak_15min_redemptions':int(d.redemptions.max()),
          'peak_15min_timestamp':str(d.loc[d.redemptions.idxmax(),'timestamp']),
          'top_10pct_bucket_share':float(vals.iloc[:int(np.ceil(len(vals)*.1))].sum()/vals.sum()),
          'weekend_mean_daily':float(eligible.loc[eligible.weekend,'redemptions'].mean()),
          'weekday_mean_daily':float(eligible.loc[~eligible.weekend,'redemptions'].mean()),
          'weekend_paired_difference':float(delta.mean()),'weekend_difference_ci95':[float(x) for x in np.quantile(boot,[.025,.975])],
          'paired_weeks':len(delta),'sales_redemption_daily_spearman':float(corr),'anomaly_days':int((score.abs()>4).sum())})
    (OUT/'quality_and_kpis.json').write_text(json.dumps(q,indent=2))
    return hourly,quarter,q

def features(y):
    x=pd.DataFrame(index=y.index)
    for lag in [1,2,7,14,28,56,364]: x[f'lag_{lag}']=y.shift(lag)
    for window in [7,14,28,56]: 
        x[f'avg_{window}']=y.shift().rolling(window,min_periods=max(2,window//2)).mean()
        x[f'std_{window}']=y.shift().rolling(window,min_periods=max(2,window//2)).std()
    for k in [1,2]:
        x[f'year_sin_{k}']=np.sin(2*np.pi*k*x.index.dayofyear/365.25)
        x[f'year_cos_{k}']=np.cos(2*np.pi*k*x.index.dayofyear/365.25)
    x['weekday']=x.index.dayofweek; x['weekend']=(x.weekday>=5).astype(int)
    x['month']=x.index.month; x['trend']=(x.index-pd.Timestamp('2015-05-01')).days
    return x

def models():
    return {'Ridge':make_pipeline(SimpleImputer(strategy='median'),StandardScaler(),Ridge(alpha=15)),
            'Random forest':make_pipeline(SimpleImputer(strategy='median'),RandomForestRegressor(n_estimators=220,min_samples_leaf=5,max_features=.75,n_jobs=2,random_state=SEED)),
            'Histogram gradient boosting':HistGradientBoostingRegressor(max_iter=220,learning_rate=.045,max_leaf_nodes=20,l2_regularization=10,random_state=SEED)}

def predict(name,model,x):
    if name=='Weekly naive': p=x.lag_7.fillna(x.avg_28).fillna(0)
    elif name=='Annual naive': p=x.lag_364.fillna(x.avg_28).fillna(0)
    else: p=model.predict(x)
    return np.maximum(0,np.asarray(p))

def metrics(y,p):
    return {'MAE':float(mean_absolute_error(y,p)),'RMSE':float(mean_squared_error(y,p)**.5),
            'WAPE_pct':float(np.abs(y-p).sum()/y.sum()*100),'bias_pct':float((p-y).sum()/y.sum()*100),'days':len(y)}

def forecasting(daily):
    # Daily one-step-ahead rolling evaluation. Actual historical lags only; no future data or same-day sales.
    y=daily.redemptions.where(daily.eligible); x=features(y)
    train=(x.index>='2016-06-01')&(x.index<'2024-01-01')&y.notna()
    val=(x.index>='2024-01-01')&(x.index<'2025-01-01')&y.notna()
    test=(x.index>='2025-01-01')&y.notna()
    if min(train.sum(),val.sum(),test.sum())<30: raise ValueError('Snapshot must span the documented train, validation, and test periods.')
    fitted={**{n:None for n in ['Weekly naive','Annual naive']},**models()}
    rows=[]; valpred={}; testpred={}
    for name,m in fitted.items():
        if m is not None: m.fit(x.loc[train],y.loc[train])
        pv=predict(name,m,x.loc[val]); pt=predict(name,m,x.loc[test])
        valpred[name]=pv; testpred[name]=pt
        rows += [{'model':name,'split':'validation_2024',**metrics(y.loc[val],pv)},
                 {'model':name,'split':'test_2025',**metrics(y.loc[test],pt)}]
    scores=pd.DataFrame(rows); scores.to_csv(BI/'model_metrics.csv',index=False,float_format='%.4f')
    winner=scores[scores.split=='validation_2024'].sort_values('MAE').iloc[0].model
    # Empirical symmetric 90% absolute-error band, calibrated exclusively on validation residuals.
    radius=float(np.quantile(np.abs(y.loc[val]-valpred[winner]),.90))
    p=testpred[winner]; testout=pd.DataFrame({'date':x.index[test],'actual':y.loc[test].values,'prediction':p,
             'lower_90_heuristic':np.maximum(0,p-radius),'upper_90_heuristic':p+radius})
    for name,pr in testpred.items(): testout[name]=pr
    testout.to_csv(BI/'test_predictions.csv',index=False,float_format='%.3f')
    coverage=float(((testout.actual>=testout.lower_90_heuristic)&(testout.actual<=testout.upper_90_heuristic)).mean())
    # Upcoming seven-day scenario from snapshot end, recursively feeding predictions. Widening unresolved.
    future=pd.date_range(y.index.max()+pd.Timedelta(days=1),periods=7); yf=y.reindex(y.index.union(future))
    for date in future:
        xf=features(yf).loc[[date]]
        yf.loc[date]=predict(winner,fitted[winner],xf)[0]
    outlook=pd.DataFrame({'date':future,'prediction':yf.loc[future].values})
    outlook['lower_90_heuristic']=np.maximum(0,outlook.prediction-radius); outlook['upper_90_heuristic']=outlook.prediction+radius
    outlook.to_csv(BI/'forecast_7day.csv',index=False,float_format='%.3f')
    # Historical demonstration of peak-season planning, using highest forecast day in held-out 2025.
    peak=testout.loc[testout.prediction.idxmax()]
    info={'selected_on_validation':winner,'validation_MAE':float(scores.query("split=='validation_2024' and model==@winner").MAE.iloc[0]),
          'test_MAE':float(scores.query("split=='test_2025' and model==@winner").MAE.iloc[0]),
          'test_WAPE_pct':float(scores.query("split=='test_2025' and model==@winner").WAPE_pct.iloc[0]),
          'test_RMSE':float(scores.query("split=='test_2025' and model==@winner").RMSE.iloc[0]),
          'test_empirical_band_coverage':coverage,'validation_band_half_width':radius,'train_days':int(train.sum()),'validation_days':int(val.sum()),'test_days':int(test.sum()),
          'peak_plan_date':str(pd.Timestamp(peak.date).date()),'peak_plan_daily_forecast':float(peak.prediction)}
    (OUT/'forecast_summary.json').write_text(json.dumps(info,indent=2))
    return scores,testout,outlook,info

def optimize_capacity(demand,seats=400,max_trips=6,budget=45,trip_cost=1,shortage_cost=.02):
    # Decision: hourly integer dispatch counts and continuous uncovered demand.
    # No backlog/turnaround assumptions: independent hourly service windows, scenario only.
    demand=np.asarray(demand,dtype=float); n=len(demand)
    A=np.hstack([np.eye(n)*seats,np.eye(n)])
    budgetrow=np.r_[np.ones(n),np.zeros(n)][None,:]
    result=milp(np.r_[np.full(n,trip_cost),np.full(n,shortage_cost)],integrality=np.r_[np.ones(n),np.zeros(n)],
        bounds=Bounds(np.zeros(2*n),np.r_[np.full(n,max_trips),np.full(n,np.inf)]),
        constraints=[LinearConstraint(A,demand,np.inf),LinearConstraint(budgetrow,-np.inf,budget)])
    if not result.success: raise RuntimeError(result.message)
    trips=np.rint(result.x[:n]).astype(int); capacity=seats*trips
    return trips,capacity,np.maximum(0,demand-capacity)

def cluster_profiles(d,daily):
    # Cluster intraday shape, not size: only days with eligible observations and nonzero demand.
    h=d.groupby(['date','hour']).agg(redemptions=('redemptions','sum'),observed=('id','size')).reset_index()
    # Missing hour observations are unknown. Use fixed 10:00–19:59 comparison window;
    # require at least 3 recorded quarters in each of the ten hours.
    window=h[h.hour.between(10,19)]
    counts=window.pivot(index='date',columns='hour',values='observed').reindex(columns=range(10,20))
    v=window.pivot(index='date',columns='hour',values='redemptions').reindex(columns=range(10,20))
    ok=(counts>=3).all(axis=1)&daily.eligible.reindex(counts.index,fill_value=False)&(v.sum(axis=1)>0)
    v=v.loc[ok]; shares=v.div(v.sum(axis=1),axis=0)
    if len(shares)<30: raise ValueError('Too few comparable days for load-shape clustering.')
    scores=[]
    for k in range(2,7):
        model=KMeans(n_clusters=k,n_init=15,random_state=SEED).fit(shares)
        scores.append({'k':k,'silhouette':float(silhouette_score(shares,model.labels_,sample_size=min(1500,len(shares)),random_state=SEED))})
    pd.DataFrame(scores).to_csv(BI/'cluster_validation.csv',index=False)
    k=max(scores,key=lambda x:x['silhouette'])['k']
    model=KMeans(n_clusters=k,n_init=15,random_state=SEED).fit(shares)
    # Label in peak-hour order for an interpretable, reproducible sequence.
    order=np.argsort(np.argmax(model.cluster_centers_,axis=1),kind='stable')
    labels={int(c):i+1 for i,c in enumerate(order)}
    assignment=pd.DataFrame({'date':shares.index,'cluster':[labels[int(c)] for c in model.labels_],
                             'window_redemptions':v.sum(axis=1).values})
    assignment=assignment.merge(daily.reset_index()[['date','season','weekend','redemptions']],on='date')
    assignment.to_csv(BI/'demand_cluster_days.csv',index=False)
    profiles=pd.DataFrame(model.cluster_centers_[order],columns=range(10,20))
    profiles.insert(0,'cluster',range(1,k+1));profiles.to_csv(BI/'demand_cluster_profiles.csv',index=False)
    profile_summary=assignment.groupby('cluster').agg(days=('date','size'),median_daily_redemptions=('redemptions','median'),weekend_share=('weekend','mean')).reset_index()
    profile_summary['peak_hour']=profiles.iloc[:,1:].idxmax(axis=1).astype(int)
    profile_summary.to_csv(BI/'demand_cluster_summary.csv',index=False)
    return profiles,profile_summary

def scenarios(d,info):
    date=pd.Timestamp(info['peak_plan_date'])
    s=season(pd.Series([date.month]))[0]
    # Learn historical intraday share using data strictly before the test period.
    h=d[(d.year>=2022)&(d.year<=2024)&(d.season==s)&(d.weekday==date.dayofweek)].groupby('hour').redemptions.sum().reindex(range(24),fill_value=0)
    share=h/h.sum(); base=share.to_numpy()*info['peak_plan_daily_forecast']
    detail=[]; summary_rows=[]
    for label,mult,seats,maxtrips,budget in [('Constrained',1,350,5,35),('Reference',1,400,6,45),('Surge',1.25,400,6,45),('Expanded',1.25,450,7,60)]:
        demand=base*mult; trips,cap,short=optimize_capacity(demand,seats,maxtrips,budget)
        for hour in range(24): detail.append({'scenario':label,'hour':hour,'demand':demand[hour],'dispatches':int(trips[hour]),'capacity':int(cap[hour]),'uncovered_demand':short[hour]})
        summary_rows.append({'scenario':label,'demand_multiplier':mult,'assumed_seats_per_dispatch':seats,'max_dispatches_per_hour':maxtrips,
            'dispatch_budget':budget,'modeled_demand':float(demand.sum()),'planned_dispatches':int(trips.sum()),'planned_capacity':int(cap.sum()),
            'uncovered_demand':float(short.sum()),'modeled_coverage_pct':100*(1-short.sum()/demand.sum()),
            'modeled_capacity_loading_pct':100*(demand.sum()-short.sum())/cap.sum() if cap.sum() else 0})
    a=pd.DataFrame(detail); b=pd.DataFrame(summary_rows)
    a.to_csv(BI/'capacity_plan.csv',index=False,float_format='%.3f');b.to_csv(BI/'capacity_scenarios.csv',index=False,float_format='%.3f')
    return a,b

def warehouse(d,daily):
    db=OUT/'ferry_analytics.db'
    if db.exists(): db.unlink()
    with sqlite3.connect(db) as conn:
        dim=daily.reset_index()[['date','year','month','weekday','weekend','season','observed','eligible','observed_buckets']].copy()
        dim.date=dim.date.dt.strftime('%Y-%m-%d'); dim.to_sql('dim_date',conn,index=False)
        f=d[['id','timestamp','date','hour','quarter','sales','redemptions']].copy()
        f.date=f.date.dt.strftime('%Y-%m-%d'); f.timestamp=f.timestamp.dt.strftime('%Y-%m-%d %H:%M:%S')
        f.to_sql('fact_ticket_interval',conn,index=False)
        pd.DataFrame({'quarter':range(96),'hour':np.repeat(range(24),4),'minute':np.tile([0,15,30,45],24)}).to_sql('dim_time',conn,index=False)
        conn.executescript((ROOT/'sql/schema.sql').read_text())
        # Assert reconciliations between raw facts and BI queries.
        assert conn.execute('SELECT SUM(sales),SUM(redemptions) FROM fact_ticket_interval').fetchone()==(int(d.sales.sum()),int(d.redemptions.sum()))
        for name in ['annual','monthly','segment','hourly_segments','model_metrics','capacity_scenarios','capacity_plan','forecast_7day','test_predictions','anomalies','coverage_flags','cluster_validation','demand_cluster_days','demand_cluster_profiles','demand_cluster_summary']:
            pd.read_csv(BI/f'{name}.csv').to_sql(name,conn,index=False)

def plots(d,daily,hourly,quarter,scores,test,plan,scenarios,profiles):
    plt.rcParams.update({'figure.facecolor':'#ffffff','axes.facecolor':'#ffffff','axes.spines.top':False,'axes.spines.right':False,'axes.labelcolor':'#334155','xtick.color':'#475569','ytick.color':'#475569','font.size':10,'axes.titleweight':'bold','axes.grid':True,'grid.alpha':.15})
    blue='#2367a2'; teal='#0e9f91'; orange='#dc7745'
    def save(fig,name):
        fig.tight_layout(); fig.savefig(FIG/f'{name}.png',dpi=135,bbox_inches='tight');plt.close(fig)
    fig,ax=plt.subplots(figsize=(11,4)); mon=daily[['sales','redemptions']].resample('MS').sum(min_count=1)
    mon.plot(ax=ax,color=[blue,teal]); ax.set(title='Monthly ticket volume • 2015–2025',ylabel='Tickets recorded',xlabel='');save(fig,'01_monthly_trends')
    fig,ax=plt.subplots(figsize=(10,4)); a=summary(daily,['year']); ax.bar(a.year,a.redemptions/1e6,color=teal);ax.set(title='Annual ticket redemptions (boundary years partial)',ylabel='Million redemptions',xticks=a.year);save(fig,'02_annual_trends')
    fig,ax=plt.subplots(figsize=(10,4)); e=daily[daily.eligible]; ax.boxplot([e.loc[e.month==m,'redemptions'] for m in range(1,13)],showfliers=False,patch_artist=True,boxprops={'facecolor':'#ccece9'});ax.set(title='Daily demand seasonality • eligible days',ylabel='Redemptions',xticks=range(1,13),xticklabels=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec']);save(fig,'03_monthly_distribution')
    fig,ax=plt.subplots(figsize=(12,4)); grid=quarter.pivot(index='weekday',columns='quarter',values='mean_redemptions').reindex(index=range(7),columns=range(96)); im=ax.imshow(grid,aspect='auto',cmap='YlGnBu');ax.set(title='Mean redemptions per observed 15-minute bucket',yticks=range(7),yticklabels=DOW,xticks=range(0,96,8),xticklabels=[f'{h:02d}:00' for h in range(0,24,2)]);fig.colorbar(im,ax=ax,label='Mean recorded redemptions');save(fig,'04_intraday_heatmap')
    fig,ax=plt.subplots(figsize=(9,4)); seg=e.groupby(['season','weekend']).redemptions.mean().unstack().reindex(SEASONS);seg.plot.bar(ax=ax,color=[blue,teal]);ax.legend(['Weekday','Weekend']);ax.set(title='Demand segmentation by season and day type',ylabel='Mean daily redemptions',xlabel='');ax.tick_params(axis='x',rotation=0);save(fig,'05_segments')
    fig,ax=plt.subplots(figsize=(8,4)); ax.scatter(e.sales,e.redemptions,s=4,alpha=.22,color=blue);ax.set(title='Sales and redemptions • same-day association',xlabel='Ticket sales',ylabel='Ticket redemptions');save(fig,'06_sales_redemptions')
    fig,ax=plt.subplots(figsize=(8,4)); v=np.sort(d.redemptions.to_numpy())[::-1];ax.plot(np.arange(1,len(v)+1)/len(v)*100,np.cumsum(v)/v.sum()*100,color=teal);ax.plot([0,100],[0,100],ls='--',color='#94a3b8');ax.set(title='Demand concentration (sorted observed intervals)',xlabel='Top percentage of intervals',ylabel='Cumulative redemption share (%)');save(fig,'07_pareto')
    fig,ax=plt.subplots(figsize=(10,4)); daily.observed_buckets.plot(ax=ax,color=blue,alpha=.7,lw=.6);ax.axhline(24,c=orange,ls='--');ax.set(title='Observation coverage • recorded daily buckets',ylabel='Observed 15-minute intervals',xlabel='');save(fig,'08_data_coverage')
    fig,ax=plt.subplots(figsize=(9,4)); scores.pivot(index='model',columns='split',values='MAE').sort_values('validation_2024').plot.barh(ax=ax,color=[teal,blue]);ax.set(title='Chronological backtest | lower MAE is better',xlabel='Mean absolute error (tickets)',ylabel='');save(fig,'09_forecast_benchmark')
    fig,ax=plt.subplots(figsize=(11,4)); dates=pd.to_datetime(test.date);ax.plot(dates,test.actual,label='Actual',color=teal,lw=1);ax.plot(dates,test.prediction,label='Forecast',color=blue,lw=1);ax.fill_between(dates,test.lower_90_heuristic,test.upper_90_heuristic,alpha=.15,color=blue);ax.legend();ax.set(title='2025 held-out rolling daily forecast',ylabel='Redemptions');save(fig,'10_forecast_test')
    fig,ax=plt.subplots(figsize=(10,4)); p=plan[plan.scenario=='Reference'];ax.bar(p.hour,p.capacity,color=blue,alpha=.7,label='Modeled capacity');ax.plot(p.hour,p.demand,color=orange,marker='o',ms=3,label='Modeled demand');ax.legend();ax.set(title='Illustrative peak-day dispatch allocation (not actual ferry capacity)',xlabel='Hour',ylabel='Ticket-demand / capacity units',xticks=range(0,24,2));save(fig,'11_capacity_plan')
    fig,ax=plt.subplots(figsize=(8,4));ax.bar(scenarios.scenario,scenarios.modeled_coverage_pct,color=[orange,blue,'#9c87d4',teal]);ax.set(title='Scenario sensitivity: modeled demand coverage',ylabel='Coverage (%)',ylim=(0,105));save(fig,'12_scenario_comparison')
    fig,ax=plt.subplots(figsize=(10,4)); anomalies=pd.read_csv(BI/'anomalies.csv',parse_dates=['date']);ax.plot(e.index,e.redemptions,color=blue,lw=.6,alpha=.6);ax.scatter(anomalies.date,anomalies.redemptions,s=15,color=orange,label='Robust |z| > 4');ax.legend();ax.set(title='Demand exceptions for operational investigation',ylabel='Redemptions',xlabel='');save(fig,'13_anomaly_detection')

    fig,ax=plt.subplots(figsize=(10,4))
    for _,r in profiles.iterrows(): ax.plot(range(10,20),r.iloc[1:]*100,marker='o',label=f"Profile {int(r.cluster)}")
    ax.legend();ax.set(title='Intraday demand-shape clusters | comparable 10:00–19:59 windows',ylabel='Share of window redemptions (%)',xlabel='Hour',xticks=range(10,20));save(fig,'14_demand_clusters')

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--input',help='Optional original CSV path');args=parser.parse_args()
    d,q=load_data(args.input); daily=aggregate(d); hourly,quarter,q=analytics(d,daily,q)
    profiles,cluster_summary=cluster_profiles(d,daily); scores,test,outlook,info=forecasting(daily); plan,scen=scenarios(d,info)
    warehouse(d,daily);plots(d,daily,hourly,quarter,scores,test,plan,scen,profiles)
    from dashboard import build_dashboard
    build_dashboard(ROOT)
    print(json.dumps({'kpis':q,'forecast':info},indent=2));print('Outputs in',OUT)
if __name__=='__main__': main()
