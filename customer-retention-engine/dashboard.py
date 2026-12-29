"""Local Streamlit UI; shares the actual inference engine, not mocked results."""
import streamlit as st
import pandas as pd
from retention.service import get_service
st.set_page_config(page_title="Olist Retention Lab",layout="wide")
engine=get_service();metrics=engine.metrics
st.title("Olist Retention Intelligence")
st.caption("Real Brazilian e-commerce reviews and purchase histories · non-commercial research demo")
st.caption("Storage: PostgreSQL with persistent history" if engine.cohort.persistent else "Storage: in-memory demo (history is not persisted)")
a,b,c,d=st.columns(4)
m=metrics["full"]["metrics"]["tabular"]
a.metric("Source orders",f'{metrics["cohort"]["source_counts"]["orders"]:,}')
b.metric("ROC-AUC",f'{m["roc_auc"]:.4f}')
c.metric("Recall@Top-20%",f'{m["recall_top20"]:.2%}')
d.metric("Repeat AP",f'{m["pr_auc_repeat"]:.3%}')
st.warning("Inactivity is a 90-day proxy; almost all first-time customers do not repurchase. No reliable text-feature lift or treatment impact has been established.")
tab,explore,campaign=st.tabs(["Benchmarks","Customer explorer","Campaign simulation"])
with tab:
    scope=st.radio("Evaluation cohort",["full","pilot"],horizontal=True,format_func=lambda x:"Full temporal cohort" if x=="full" else "Weighted LLM pilot")
    st.dataframe(pd.DataFrame(metrics[scope]["metrics"]).T[["roc_auc","pr_auc_repeat","recall_top20","precision_top20","lift_top20","brier"]],use_container_width=True)
    st.write("Cohort counts",metrics[scope]["counts"])
    st.json(metrics[scope]["comparison"])
    st.subheader("Matched 60 / 90 / 180-day horizon study")
    st.dataframe(pd.DataFrame([{"horizon":d,"model":name,**m} for d,r in engine.horizon_benchmark["horizons"].items() for name,m in r["models"].items()]))

with explore:
    search=st.text_input("Search historical customer ID","")
    page=int(st.number_input("Page",min_value=1,max_value=max(1,(engine.cohort.count+14)//15),value=1,step=1))
    result=engine.cohort.page(search=search,offset=(page-1)*15,limit=15,sort="id")
    st.caption(f'{result["total"]:,} matching customers; tabular scores for all, text models for featured examples.')
    if not result["items"]:
        st.info("No customers on this page.")
    else:
        case_id=st.selectbox("Historical case",[c["id"] for c in result["items"]])
        case=engine.case(case_id)
        model=st.selectbox("Scoring model",list(case["models"]))
        score=engine.score(case_id,model)
        st.metric("Predicted inactivity",f'{score["inactivity_probability"]:.3%}')
        st.caption("Model explanations represent log-odds contributions, not causal effects.")
        st.bar_chart(pd.DataFrame(score["drivers"]).set_index("feature")["contribution"],horizontal=True)
        st.write("Historical features",engine.summary(case))
        if st.button("Generate policy-grounded review plan"):
            st.json(engine.plan(case_id,model))
        st.caption("No actual customer outreach. Original review content and identifiers are not exposed.")

with campaign:
    from retention.campaign import optimize
    st.warning("Simulation only: assumed review costs and treatment effects, not observed uplift. No contact authorized.")
    budget=st.number_input("Review budget (BRL)",min_value=0,max_value=50000,value=500)
    slots=st.number_input("Specialist slots",min_value=0,max_value=6756,value=40)
    margin=st.slider("Assumed contribution margin",.05,.8,.3)
    scenario=st.selectbox("Scenario",["base","pessimistic","optimistic"])
    roi=st.slider("Minimum simulated ROI ratio",0.,5.,.2)
    focus=st.selectbox("Customer priority",["all","active_or_frequent","active_and_frequent"])
    if st.button("Optimize capacity"):
        r=optimize(engine.cohort,engine.agent,budget,slots,scenario,margin,1-m["prevalence"],roi,focus)
        st.write(r["solver_status"])
        st.dataframe(pd.DataFrame([{"method":"MILP",**r["optimized"]},{"method":"Greedy",**r["greedy"]},{"method":"Risk-only",**r["risk_only"]}]))
        st.json(r["experiment_design"])
        engine.cohort.save_campaign(r,{"budget_brl":budget,"specialist_limit":slots,"margin_rate":margin,"scenario":scenario,"min_roi":roi,"focus":focus})
    st.subheader("Saved campaign history")
    history=engine.cohort.history()
    if history["campaigns"]:st.dataframe(pd.DataFrame(history["campaigns"]))
    else:st.caption("No saved simulations.")
