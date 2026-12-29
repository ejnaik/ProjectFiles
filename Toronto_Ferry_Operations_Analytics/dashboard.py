"""Build a single-file, dependency-free offline BI dashboard from computed outputs."""
import json
from pathlib import Path
import pandas as pd

def build_dashboard(root):
    out=Path(root)/'outputs'; bi=out/'bi'
    def rows(name,cols=None):
        d=pd.read_csv(bi/f'{name}.csv')
        if cols: d=d[cols]
        return json.loads(d.round(2).to_json(orient='records'))
    payload={'daily':rows('daily',['date','year','month','weekday','season','weekend','sales','redemptions','observed_buckets','eligible']),
        'hourly':rows('hourly_segments',['year','season','weekday','hour','redemptions','observed_buckets']),
        'models':rows('model_metrics'),'test':rows('test_predictions',['date','actual','prediction','lower_90_heuristic','upper_90_heuristic']),
        'forecast':rows('forecast_7day'),'scenario':rows('capacity_scenarios'),'plan':rows('capacity_plan'),
        'cluster':rows('demand_cluster_summary'),'profiles':rows('demand_cluster_profiles'),'kpi':json.loads((out/'quality_and_kpis.json').read_text()),'ml':json.loads((out/'forecast_summary.json').read_text())}
    # Compact records to column names + row arrays for the offline HTML.
    for key in ('daily','hourly','test'):
        records=payload[key]; fields=list(records[0]);payload[key]={'fields':fields,'rows':[[r[f] for f in fields] for r in records]}
    template=(Path(root)/'dashboard_template.html').read_text()
    (out/'dashboard.html').write_text(template.replace('/* DATA_PLACEHOLDER */',json.dumps(payload,separators=(',',':')).replace('</','<\\/')),encoding='utf-8')
