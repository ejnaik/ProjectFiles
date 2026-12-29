"""Streamlit customer operations dashboard; uses the real FastAPI endpoints."""
import os
import pandas as pd
import streamlit as st
import httpx
import altair as alt

st.set_page_config(page_title='Retention Intelligence',page_icon='◈',layout='wide')
st.markdown("""<style>
[data-testid="stAppViewContainer"] {background:#0d1726;}
[data-testid="stSidebar"] {background:#142338;}
[data-testid="stMetric"] {background:#16283d;border:1px solid #2e455c;border-radius:12px;padding:18px;}
[data-testid="stMetricValue"] {color:#87e3c3;}
[data-testid="stDataFrame"] {border-radius:12px;}
h1,h2,h3 {letter-spacing:-.025em}
</style>""",unsafe_allow_html=True)
BASE=os.getenv('RETENTION_API_URL','http://127.0.0.1:8000').rstrip('/')

def call(path,body=None):
    response=httpx.get(BASE+path,timeout=90,trust_env=False) if body is None else httpx.post(BASE+path,json=body,timeout=90,trust_env=False)
    response.raise_for_status(); return response.json()

st.title('Retention intelligence')
st.caption('Customer risk • explainability • policy-grounded decision support')
with st.sidebar:
    st.header('Workspace')
    model=st.radio('Scoring model',['tabular','augmented'],format_func=lambda x:'Tabular · recommended' if x=='tabular' else 'Support-augmented · simulation')
    st.caption('Demo cases and retention policies are fictional. No offers are sent.')
    use_llm=st.toggle('Optional live LLM drafting',value=False,help='Requires configured model and API key on the backend. Sends structured drivers and approved policy evidence; never the raw support transcript.')
    if use_llm: st.warning('LLM output is a draft. The canonical offer is policy-validated.')
try:
    metrics=call('/metrics'); queue=call('/customers?model='+model)
except Exception:
    st.error('Cannot connect to the API. Start it with: python -m uvicorn retention.api:app --port 8000')
    st.stop()

m=metrics['models'][model]['holdout']
p,q,r,s=st.columns(4)
p.metric('Holdout ROC-AUC',f"{m['roc_auc']:.4f}")
q.metric('Recall @ top 20%',f"{m['recall_at_20']:.2%}")
r.metric('Precision @ top 20%',f"{m['precision_at_20']:.2%}")
s.metric('Lift @ top 20%',f"{m['lift_at_20']:.2f}×")
st.caption(f"Held-out dataset: {m['population']:,} labeled rows • {m['captured_churners']:,} churners captured within {m['contact_capacity']:,} contacts.")
if model=='augmented':
    st.warning('Experimental: the added support logs are simulated, not real conversations. This does not establish LLM uplift.')

left,right=st.columns([1.08,1.8])
with left:
    st.subheader('Prioritized demo queue')
    table=pd.DataFrame(queue)
    chosen=st.selectbox('Customer',table.id.tolist(),format_func=lambda cid:f"{cid} · {table.loc[table.id==cid,'label'].iloc[0]}")
    st.dataframe(table[['id','label','score','tier','consent']],hide_index=True,height=440,
      column_config={'score':st.column_config.ProgressColumn('Risk',format='%.2f',min_value=0,max_value=1),'id':'ID','label':'Scenario','tier':'Tier','consent':'Consent'},use_container_width=True)
    case=call(f'/customers/{chosen}')
    with st.expander('Fictional support notes',expanded=True):
        st.write(case['support_text'] or 'No support notes available.')
        st.caption('Source: synthetic customer scenario')
with right:
    st.subheader(f'Customer {chosen}')
    key=(chosen,model)
    if st.session_state.get('score_key')!=key:
        try:
            st.session_state.score=call('/score',{'case':case,'model':model})
            st.session_state.score_key=key
            st.session_state.pop('plan',None)
        except Exception:
            st.error('Unable to score customer. Check API logs.'); st.stop()
    risk=st.session_state.score
    a,b,c=st.columns(3)
    a.metric('Churn risk score',f"{risk['score']:.1%}")
    b.metric('Risk band',risk['tier'].upper())
    c.metric('Tenure',f"{case['customer']['tenure']} mo")
    st.caption('Scores are model estimates, not calibrated guarantees. Risk bands use validation quantiles, not live capacity enforcement.')
    st.subheader('What drives the score?')
    frame=pd.DataFrame(risk['drivers'][:9]); frame['direction']=frame.shap_log_odds.apply(lambda v:'Raises risk' if v>0 else 'Lowers risk')
    chart=alt.Chart(frame).mark_bar(cornerRadiusEnd=3).encode(
        x=alt.X('shap_log_odds:Q',title='TreeSHAP contribution (log-odds)'),
        y=alt.Y('feature:N',sort=frame.feature.tolist(),title=None),
        color=alt.Color('direction:N',scale=alt.Scale(domain=['Raises risk','Lowers risk'],range=['#fb8a83','#61d9b9']),legend=alt.Legend(orient='bottom')),
        tooltip=['feature','value',alt.Tooltip('shap_log_odds:Q',format='.3f')]).properties(height=260)
    st.altair_chart(chart,use_container_width=True)
    st.caption('Grouped one-hot TreeSHAP values are additive on the log-odds scale. Positive increases risk; negative lowers risk. Not causal.')
    if st.button('Generate retention plan',type='primary',use_container_width=True):
        with st.spinner('Routing customer, retrieving eligible policies, checking constraints…'):
            try: st.session_state.plan=call('/retention-plan',{'case':case,'model':model,'use_llm':use_llm})['plan']
            except Exception: st.error('Plan generation failed. Check the backend.')
    if 'plan' in st.session_state:
        plan=st.session_state.plan
        st.success(f"Recommended policy: {plan['selected_policy'] or 'Manual review'}")
        st.write(plan['action'])
        st.write(plan['plain_english'])
        if plan['llm_draft_insight']:
            with st.expander('Unverified LLM draft insight'): st.text(plan['llm_draft_insight'])
        st.caption(f"Approval required: {'Yes' if plan['human_approval_required'] else 'No'} • route: {plan['route']} • engine: {plan['generation_engine']} • workflow: {plan['workflow_ms']:.0f} ms • not executed")
        with st.expander('Policy citations and workflow trace',expanded=False):
            for policy in plan['retrieved_policies']:
                st.markdown(f"**{policy['id']} · {policy['title']}**")
                st.write(policy['evidence'])
            st.code('\n'.join(plan['trace']),language=None)
with st.expander('Model evaluation and limitations'):
    compar=pd.DataFrame({k:v['holdout'] for k,v in metrics['models'].items()}).T
    st.dataframe(compar[['roc_auc','pr_auc','recall_at_20','precision_at_20','lift_at_20','brier']])
    st.write(f"Augmented minus baseline recall: {metrics['holdout_recall_delta_pp']:+.3f} percentage points (paired bootstrap 95% CI {metrics['paired_bootstrap_ci_delta_pp'][0]:+.3f} to {metrics['paired_bootstrap_ci_delta_pp'][1]:+.3f}).")
    st.write('No historical treatment/control outcomes or analyst timings were supplied; no churn reduction or human time savings are claimed.')
