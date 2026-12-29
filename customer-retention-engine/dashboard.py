"""Local Streamlit UI; shares the actual inference engine, not mocked results."""
import streamlit as st
import pandas as pd
from retention.service import get_service
st.set_page_config(page_title="Olist Retention Lab",layout="wide")
engine=get_service();metrics=engine.metrics
st.title("Olist Retention Intelligence")
st.caption("Real Brazilian e-commerce reviews and purchase histories · non-commercial research demo")
a,b,c,d=st.columns(4)
m=metrics["full"]["metrics"]["tabular"]
a.metric("Source orders",f'{metrics["cohort"]["source_counts"]["orders"]:,}')
b.metric("ROC-AUC",f'{m["roc_auc"]:.4f}')
c.metric("Recall@Top-20%",f'{m["recall_top20"]:.2%}')
d.metric("Repeat AP",f'{m["pr_auc_repeat"]:.3%}')
st.warning("Inactivity is a 90-day proxy; almost all first-time customers do not repurchase. No reliable text-feature lift or treatment impact has been established.")
tab,explore=st.tabs(["Benchmarks","Customer explorer"])
with tab:
    scope=st.radio("Evaluation cohort",["full","pilot"],horizontal=True,format_func=lambda x:"Full temporal cohort" if x=="full" else "Weighted LLM pilot")
    st.dataframe(pd.DataFrame(metrics[scope]["metrics"]).T[["roc_auc","pr_auc_repeat","recall_top20","precision_top20","lift_top20","brier"]],use_container_width=True)
    st.write("Cohort counts",metrics[scope]["counts"])
    st.json(metrics[scope]["comparison"])
with explore:
    case_id=st.selectbox("Historical case",list(engine.cases))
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
