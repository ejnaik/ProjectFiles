"""FerryOps interactive BI / data science / supply-chain decision studio."""
from pathlib import Path
import json
import math
import numpy as np
import pandas as pd
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
from app_analytics import (BI, ROOT, WEEKDAYS, MONTHS, SEASONS, read_intervals, read_daily,
    filter_daily, match_intervals, compute_kpis, error_metrics, solve_scenario)

st.set_page_config(page_title="FerryOps | Demand Intelligence", page_icon="⛴️", layout="wide",
                   initial_sidebar_state="expanded")
INK,TEAL,BLUE,GOLD,RED,MUTED = "#123247","#007E87","#366F9F","#E4AE52","#C85C4D","#607786"
COLORS=[TEAL,BLUE,GOLD,RED,"#8274AA","#84B298"]

st.markdown("""<style>
.block-container{padding-top:1.65rem;max-width:1500px;padding-bottom:3rem}
[data-testid="stSidebar"]{border-right:1px solid #dbe7ea}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h1{font-size:1.65rem;letter-spacing:-.07em;padding:0}
div[data-testid="stMetric"]{background:#fff;padding:1rem 1.1rem;border:1px solid #dce8eb;border-radius:13px;box-shadow:0 2px 6px #12324707;min-height:98px}
[data-testid="stMetricLabel"]{font-size:.84rem!important;color:#607786}
[data-testid="stMetricValue"]{font-weight:660;letter-spacing:-.05em;font-size:clamp(1.2rem,2.5vw,2rem)}
div[data-testid="stVerticalBlockBorderWrapper"]{background:#fff;border-radius:14px;border-color:#dce8eb}
h1,h2,h3{letter-spacing:-.035em} .hero{padding:1.25rem 1.45rem;border-radius:15px;background:linear-gradient(112deg,#123247,#1d5264);color:white;margin-bottom:.9rem}
.hero h1{color:white;font-size:2.1rem;line-height:1.1;margin:0 0 .4rem;font-weight:720}
.hero p{color:#c2e4e5;margin:0;font-size:.95rem}.subtitle{color:#607786}
</style>""",unsafe_allow_html=True)

@st.cache_resource(show_spinner=False)
def raw_data():
    return read_intervals()

@st.cache_data(show_spinner=False)
def daily_data():
    return read_daily()

@st.cache_data(show_spinner=False)
def csv(name, dates=False):
    return pd.read_csv(BI / f"{name}.csv",parse_dates=["date"] if dates else None)

@st.cache_data(show_spinner=False)
def json_output(name):
    return json.loads((ROOT/"outputs"/f"{name}.json").read_text())

def fmt(x, decimals=0):
    return "—" if pd.isna(x) else f"{x:,.{decimals}f}"

def metric_row(items):
    for col,(title,val) in zip(st.columns(len(items)),items): col.metric(title,val)

def hero(title, desc):
    st.markdown(f'<div class="hero"><h1>{title}</h1><p>{desc}</p></div>',unsafe_allow_html=True)

def chart(fig, y=None, x=None, height=335):
    fig.update_layout(template="plotly_white",height=height,paper_bgcolor="#FFFFFF",plot_bgcolor="#FFFFFF",
        margin=dict(l=12,r=14,t=18,b=15),font=dict(family="Arial",color=INK,size=12),
        legend=dict(orientation="h",yanchor="bottom",y=1.02,xanchor="left",x=0),
        colorway=COLORS,hoverlabel=dict(bgcolor=INK,font_color="white"))
    fig.update_xaxes(title_text=x,showgrid=False,zeroline=False)
    fig.update_yaxes(title_text=y,gridcolor="#e8eff1",zeroline=False)
    st.plotly_chart(fig,width="stretch",config={"displaylogo":False,"responsive":True})

def panel(title, caption=None):
    c=st.container(border=True)
    c.markdown(f"#### {title}")
    if caption:c.caption(caption)
    return c

def export(df, name, label):
    st.download_button(label,df.to_csv(index=False).encode("utf-8"),file_name=f"{name}.csv",mime="text/csv",key=f"export_{name}")

def select_period(d):
    st.sidebar.divider()
    st.sidebar.subheader("Filter observations")
    start = st.sidebar.date_input("From", value=d.date.min().date(),min_value=d.date.min().date(),max_value=d.date.max().date(),key="range_start")
    end = st.sidebar.date_input("Through", value=d.date.max().date(),min_value=d.date.min().date(),max_value=d.date.max().date(),key="range_end")
    seasons=st.sidebar.multiselect("Season",SEASONS,default=SEASONS)
    types=st.sidebar.radio("Day type",["All days","Weekdays","Weekends"],horizontal=True)
    if start>end: st.error("Start date must be on or before end date.");st.stop()
    f=filter_daily(d,start,end,seasons,types)
    if f.empty: st.info("No calendar dates match the selected filters.");st.stop()
    return f

def overview(f):
    hero("Demand overview","Historical ticket activity · Toronto Island ferry terminal")
    k=compute_kpis(f)
    metric_row([("Recorded sales",fmt(k["sales"])),("Recorded redemptions",fmt(k["redemptions"])),("Mean eligible-day demand",fmt(k["mean_eligible"])),("Observed days",f'{fmt(k["observed_days"])} / {len(f):,}')])
    if not k["observed_days"]:
        st.info("Selected dates contain no recorded observations.");return
    with panel("Ticket activity over time"):
        gran=st.radio("Aggregation",["Daily","Weekly","Monthly","Yearly"],index=2,horizontal=True,key="gran")
        col=f.set_index("date")[["sales","redemptions"]]
        freq={"Daily":"D","Weekly":"W-SUN","Monthly":"MS","Yearly":"YS"}[gran]
        agg=col.resample(freq).sum(min_count=1).reset_index()
        fig=go.Figure()
        for m,c in [("sales",BLUE),("redemptions",TEAL)]:
            fig.add_scatter(x=agg.date,y=agg[m],name=m.capitalize(),mode="lines",line=dict(color=c,width=2.2),connectgaps=False)
        chart(fig,"Tickets")
        st.caption("Totals use recorded values. Partial periods and unobserved dates are not extrapolated.")
    a,b=st.columns(2)
    e=f[f.eligible]
    with a:
        with panel("Weekday demand profile","Mean recorded redemptions per eligible day"):
            g=e.groupby("weekday").redemptions.mean().reindex(range(7))
            chart(go.Figure(go.Bar(x=WEEKDAYS,y=g.values,marker_color=[TEAL]*5+[GOLD]*2,hovertemplate="%{x}: %{y:,.0f}<extra></extra>")),"Redemptions")
    with b:
        with panel("Season and day type","Eligible-day means"):
            q=e.groupby(["season","weekend"]).redemptions.mean().reset_index()
            q["day_type"]=q.weekend.map({False:"Weekday",True:"Weekend"})
            chart(px.bar(q,x="season",y="redemptions",color="day_type",barmode="group",category_orders={"season":SEASONS},color_discrete_sequence=[TEAL,GOLD]),"Redemptions")
    a,b=st.columns([1.1,1])
    with a:
        with panel("Demand concentration"):
            r=match_intervals(raw_data(),f).redemptions.to_numpy()
            if len(r) and r.sum()>0:
                v=np.sort(r)[::-1]; top=max(1,math.ceil(.1*len(v)))
                st.metric("Share from top 10% of recorded intervals",f"{v[:top].sum()/v.sum():.1%}")
                ix=np.unique(np.linspace(0,len(v)-1,min(500,len(v)),dtype=int))
                chart(go.Figure(go.Scatter(x=(ix+1)/len(v)*100,y=np.cumsum(v)[ix]/v.sum()*100,fill="tozeroy",line_color=TEAL)),"Cumulative demand (%)","Top observed intervals (%)",265)
            else: st.info("No positive demand in this selection.")
    with b:
        with panel("Highest recorded demand days"):
            peak=f.dropna(subset=["redemptions"]).nlargest(10,"redemptions")[["date","sales","redemptions","observed_buckets"]]
            st.dataframe(peak,width="stretch",hide_index=True,column_config={"date":st.column_config.DateColumn("Date",format="YYYY-MM-DD")})
            export(f,"filtered_daily","Download daily data")

def demand_lab(f):
    hero("Demand diagnostics","Granular EDA · seasonality · concentration · statistical relationships")
    r=match_intervals(raw_data(),f)
    if r.empty: st.info("No recorded intervals match these filters.");return
    with panel("Intraday demand heatmap","Mean redemptions per observed 15-minute interval; blank cells are unobserved."):
        mode=st.radio("Metric",["Mean redemptions","90th percentile redemptions","Recorded intervals"],horizontal=True)
        g=r.groupby(["weekday","quarter"]).redemptions
        q={"Mean redemptions":g.mean,"90th percentile redemptions":lambda:g.quantile(.9),"Recorded intervals":g.size}[mode]().unstack().reindex(index=range(7),columns=range(96))
        labels=[f"{i//4:02d}:{(i%4)*15:02d}" for i in range(96)]
        fig=go.Figure(go.Heatmap(z=q.values,y=WEEKDAYS,x=labels,colorscale=[[0,"#EDF8F5"],[.5,"#55B8B0"],[1,"#075063"]],hovertemplate="%{y} %{x}<br>%{z:,.1f}<extra></extra>",colorbar=dict(title="Value")))
        fig.update_layout(yaxis=dict(autorange="reversed"));fig.update_xaxes(tickvals=labels[::8])
        chart(fig,height=340)
    e=f[f.eligible].copy()
    a,b=st.columns(2)
    with a:
        with panel("Seasonality and dispersion","Eligible days; distribution, median and quartiles"):
            chart(px.box(e,x="month_name",y="redemptions",category_orders={"month_name":MONTHS},color_discrete_sequence=[TEAL],points="outliers"),"Daily redemptions")
    with b:
        with panel("Sales vs redemption association","Eligible days; Spearman correlation is descriptive, not conversion"):
            co=e.sales.corr(e.redemptions,method="spearman")
            st.metric("Spearman correlation",fmt(co,3))
            chart(px.scatter(e,x="sales",y="redemptions",color="weekend",color_discrete_map={False:TEAL,True:GOLD},opacity=.55,hover_data=["date"]),"Redemptions","Sales",280)
    a,b=st.columns(2)
    with a:
        with panel("Demand distribution"):
            chart(px.histogram(e,x="redemptions",nbins=35,color_discrete_sequence=[TEAL]),"Eligible days","Daily redemptions")
    with b:
        with panel("Observed hourly intensity","Median and upper-tail redemptions per recorded quarter hour"):
            h=r.groupby("hour").redemptions.agg(median="median",p90=lambda x:x.quantile(.9)).reset_index()
            chart(px.line(h,x="hour",y=["median","p90"],markers=True,color_discrete_sequence=[TEAL,GOLD]),"Redemptions / observed interval","Hour")
    with panel("Statistical reference results","Full snapshot, not recalculated for the selection."):
        q=json_output("quality_and_kpis")
        metric_row([("Matched weekend uplift",fmt(q["weekend_paired_difference"])),("95% weekly bootstrap interval",f'{fmt(q["weekend_difference_ci95"][0])}–{fmt(q["weekend_difference_ci95"][1])}'),("Paired weeks",fmt(q["paired_weeks"]))])
        lag=csv("sales_redemption_lags")
        chart(px.line(lag,x="sales_lag_days",y="spearman",markers=True,color_discrete_sequence=[TEAL]),"Spearman rho","Sales lag days",255)
        st.caption("Complete matched weeks; positive lag aligns earlier sales with current redemptions. No causal or ticket-level link is inferred.")
        export(lag,"sales_lags","Download lag analysis")

def segmentation(f):
    hero("Demand profiles","K-means clustering of normalized 10:00–19:59 activity shapes")
    days=csv("demand_cluster_days",True)
    selected=days[days.date.isin(f.date)]
    if selected.empty: st.info("No comparable cluster days match the filters.");return
    p=csv("demand_cluster_profiles").melt(id_vars="cluster",var_name="hour",value_name="share")
    p["hour"]=p.hour.astype(int);p["cluster"]=p.cluster.map(lambda v:f"Profile {v}");p.share*=100
    score=csv("cluster_validation")
    metric_row([("Selected profiles",fmt(p.cluster.nunique())),("Best silhouette",fmt(score.silhouette.max(),3)),("Comparable selected days",fmt(len(selected)))])
    a,b=st.columns([1.35,1])
    with a:
        with panel("Learned demand profiles","Full-snapshot cluster centers; not retrained by filters."):
            chart(px.line(p,x="hour",y="share",color="cluster",markers=True,color_discrete_sequence=COLORS),"Window share (%)","Hour")
    with b:
        with panel("Cluster validation"):
            chart(px.bar(score,x="k",y="silhouette",color_discrete_sequence=[TEAL]),"Silhouette","Number of clusters")
    with panel("Selected profile composition"):
        selected=selected.copy();selected["profile"]=selected.cluster.map(lambda v:f"Profile {v}")
        c=selected.groupby("profile").agg(days=("date","size"),median_demand=("redemptions","median"),weekend_share=("weekend","mean")).reset_index()
        c.weekend_share*=100
        a,b=st.columns([1,1])
        with a: chart(px.bar(c,x="profile",y="days",color="profile",color_discrete_sequence=COLORS),"Comparable days",height=265)
        with b: chart(px.box(selected,x="profile",y="redemptions",color="profile",color_discrete_sequence=COLORS),"Daily redemption volume",height=265)
        st.dataframe(c,width="stretch",hide_index=True)
        export(selected,"selected_profiles","Download profile assignments")
    st.caption("The moderate silhouette indicates overlapping profiles. These are operating-day shapes, not customer groups or definitive service types.")

def forecast():
    hero("Forecast intelligence","Chronological validation and 2025 rolling one-step-ahead evaluation")
    m=json_output("forecast_summary");scores=csv("model_metrics");test=csv("test_predictions",True)
    st.caption("Models trained June 2016–2023; model selection used 2024 validation. Test records are eligible 2025 days.")
    model=st.selectbox("Evaluate model",options=scores.model.drop_duplicates().tolist(),index=scores.model.drop_duplicates().tolist().index(m["selected_on_validation"]))
    start,end=st.select_slider("Test period",options=test.date.dt.date.tolist(),value=(test.date.min().date(),test.date.max().date()),format_func=lambda d:str(d))
    selected=test[test.date.between(pd.Timestamp(start),pd.Timestamp(end))].copy()
    selected["model_prediction"]=selected[model]
    vals=error_metrics(selected.actual,selected.model_prediction)
    metric_row([("MAE",fmt(vals["mae"],1)),("RMSE",fmt(vals["rmse"],1)),("WAPE",fmt(vals["wape"],1)+"%"),("Bias",fmt(vals["bias"],1)+"%")])
    with panel("Actual vs predicted demand"):
        fig=go.Figure()
        if model==m["selected_on_validation"]:
            fig.add_scatter(x=selected.date,y=selected.lower_90_heuristic,line=dict(width=0),showlegend=False,hoverinfo="skip")
            fig.add_scatter(x=selected.date,y=selected.upper_90_heuristic,fill="tonexty",fillcolor="rgba(54,111,159,0.13)",line=dict(width=0),name="Heuristic band",hoverinfo="skip")
        fig.add_scatter(x=selected.date,y=selected.actual,line=dict(color=TEAL,width=2),name="Actual")
        fig.add_scatter(x=selected.date,y=selected.model_prediction,line=dict(color=BLUE,width=2),name=model)
        chart(fig,"Daily redemptions",height=395)
        st.caption("Prediction bands apply only to the selected 2024-calibrated winner; actual 2025 coverage is 88.9%.")
        export(selected,"filtered_forecast","Download model predictions")
    a,b=st.columns(2)
    with a:
        with panel("Model leaderboard","Original validation and test periods · not filtered by the test-period control."):
            chart(px.bar(scores,x="MAE",y="model",color="split",orientation="h",barmode="group",color_discrete_sequence=[TEAL,BLUE]),"Model","MAE")
    with b:
        with panel("Forecast residuals","Actual minus prediction; positive values indicate underprediction."):
            error=selected.assign(residual=selected.actual-selected.model_prediction)
            chart(px.histogram(error,x="residual",nbins=30,color_discrete_sequence=[TEAL]),"Days","Error in tickets")
    with panel("Seven-day outlook from dataset endpoint","Recursive demonstration dated December 2025, not a live forecast."):
        outlook=csv("forecast_7day",True)
        fig=go.Figure(go.Bar(x=outlook.date,y=outlook.prediction,marker_color=TEAL,error_y=dict(type="data",symmetric=False,array=outlook.upper_90_heuristic-outlook.prediction,arrayminus=outlook.prediction-outlook.lower_90_heuristic)))
        chart(fig,"Modeled redemptions",height=290)
        st.dataframe(outlook,width="stretch",hide_index=True)
        st.caption("The residual-derived bounds are not calibrated for multi-step uncertainty.")
        export(outlook,"recursive_outlook","Download historical outlook")

def capacity():
    hero("Capacity planning studio","Live mixed-integer dispatch optimization · resource and demand sensitivity")
    s=csv("capacity_scenarios"); p=csv("capacity_plan"); meta=json_output("forecast_summary")
    st.warning("Illustrative only. Actual vessels, route schedules, sailing times, queues and real capacity are not observed.")
    base=p[p.scenario=="Reference"].sort_values("hour").demand.to_numpy()
    with st.container(border=True):
        st.markdown("#### Configure a dispatch scenario")
        preset=st.selectbox("Start from",s.scenario.tolist(),index=1)
        v=s[s.scenario==preset].iloc[0]
        a,b,c,d=st.columns(4)
        with a:mult=st.slider("Demand multiplier",.25,2.0,float(v.demand_multiplier),.05,key=f"mult_{preset}")
        with b:seats=st.slider("Seats / modeled dispatch",100,800,int(v.assumed_seats_per_dispatch),25,key=f"seats_{preset}")
        with c:lim=st.slider("Max dispatches / hour",1,12,int(v.max_dispatches_per_hour),1,key=f"lim_{preset}")
        with d:budget=st.slider("Total dispatch budget",5,150,int(v.dispatch_budget),1,key=f"budget_{preset}")
        with st.expander("Cost weights"):
            e1,e2=st.columns(2)
            trip=e1.number_input("Relative dispatch cost",min_value=0.0,max_value=20.0,value=1.,step=.25)
            shortage=e2.number_input("Relative uncovered-unit penalty",min_value=.001,max_value=1.,value=.02,step=.005,format="%.3f")
        st.caption(f"Uses the historical forecast peak date {meta['peak_plan_date']} and a pre-2025 hourly demand shape.")
    try:
        plan,k=solve_scenario(base,meta["peak_plan_daily_forecast"]*mult,seats,lim,budget,trip,shortage)
    except (ValueError,RuntimeError) as ex:
        st.error(str(ex));return
    metric_row([("Modeled demand",fmt(k["demand"])),("Planned dispatches",fmt(k["dispatches"])),("Coverage",fmt(k["coverage"],1)+"%"),("Uncovered demand",fmt(k["uncovered"]))])
    with panel("Hourly dispatch allocation"):
        fig=go.Figure(go.Bar(x=plan.hour,y=plan.capacity,name="Hypothetical capacity",marker_color=BLUE))
        fig.add_scatter(x=plan.hour,y=plan.demand,name="Modeled demand",mode="lines+markers",line=dict(color=GOLD,width=2.5))
        fig.add_bar(x=plan.hour,y=plan.uncovered_demand,name="Uncovered demand",marker_color=RED,opacity=.8)
        fig.update_layout(barmode="overlay")
        chart(fig,"Demand / capacity units","Hour",375)
    a,b=st.columns(2)
    with a:
        with panel("Scenario sensitivity","Original precomputed alternatives plus the current live solve."):
            current=pd.DataFrame({"scenario":["Live custom"],"modeled_coverage_pct":[k["coverage"]],"uncovered_demand":[k["uncovered"]]})
            comp=pd.concat([s[["scenario","modeled_coverage_pct","uncovered_demand"]],current],ignore_index=True)
            chart(px.bar(comp,x="scenario",y="modeled_coverage_pct",color="scenario",color_discrete_sequence=COLORS),"Modeled coverage (%)")
    with b:
        with panel("Plan economics"):
            st.metric("Modeled capacity loading",fmt(k["loading"],1)+"%")
            st.metric("Hypothetical capacity",fmt(k["capacity"]))
            st.metric("Relative objective",fmt(k["objective"],2))
            st.caption("Objective minimizes relative dispatch and uncovered-demand penalties, not currency or realized costs.")
    with panel("Dispatch schedule"):
        st.dataframe(plan,width="stretch",hide_index=True)
        export(plan,"live_dispatch_plan","Download optimized schedule")

def quality(f):
    hero("Data quality & exceptions","Observation audit · robust anomaly flags · reproducible source checks")
    full=json_output("quality_and_kpis")
    metric_row([("Valid source records",fmt(full["valid_rows"])),("Invalid / duplicate records",fmt(full["invalid_rows"]+full["exact_duplicate_rows"])),("Unobserved dates",fmt((~f.observed).sum())),("Flagged selected days",fmt((~f.eligible).sum()))])
    with panel("Observed 15-minute intervals per day"):
        fig=go.Figure(go.Scatter(x=f.date,y=f.observed_buckets,mode="lines",line=dict(color=TEAL,width=1.25),name="Observed buckets"))
        fig.add_hline(y=24,line_dash="dash",line_color=GOLD,annotation_text="Sparse-day threshold")
        chart(fig,"Recorded buckets",height=300)
    a=csv("anomalies",True)
    subset=a[a.date.isin(f.date)].copy()
    with panel("Demand anomaly candidates","Absolute robust z above the original threshold of 4; review candidates rather than known errors."):
        limit=st.slider("Minimum absolute robust z",4.,15.,4.,.5)
        subset=subset[subset.robust_z.abs()>limit].sort_values("robust_z",key=abs,ascending=False)
        st.metric("Matching anomaly flags",fmt(len(subset)))
        fig=go.Figure(go.Scatter(x=f.date,y=f.redemptions,name="Recorded demand",line=dict(color=BLUE,width=1),opacity=.55))
        fig.add_scatter(x=subset.date,y=subset.redemptions,name="Flagged days",mode="markers",marker=dict(color=RED,size=7))
        chart(fig,"Daily redemptions",height=340)
        st.dataframe(subset,width="stretch",hide_index=True)
        export(subset,"anomaly_candidates","Download anomaly candidates")
    with panel("Coverage exceptions"):
        flags=f.loc[~f.eligible,["date","observed_buckets","sales","redemptions","observed","eligible"]]
        st.dataframe(flags,width="stretch",hide_index=True)
        export(flags,"coverage_flags","Download coverage flags")
    st.caption("Missing buckets are unknown, not zero; closed hours and reporting gaps cannot be distinguished. Boundary days and days with fewer than 24 observed buckets are excluded from eligible comparisons.")

def explorer(f):
    hero("Data explorer","Filter, inspect and export the source observations and analytical tables")
    choice=st.selectbox("Table",["Daily demand","Raw 15-minute observations","Annual","Monthly","Model metrics","Capacity scenarios","Cluster summary"])
    if choice=="Daily demand":df=f
    elif choice=="Raw 15-minute observations":df=match_intervals(raw_data(),f)
    else:
        names={"Annual":"annual","Monthly":"monthly","Model metrics":"model_metrics","Capacity scenarios":"capacity_scenarios","Cluster summary":"demand_cluster_summary"}
        df=csv(names[choice]);st.caption("This precomputed table reflects the original modeling or aggregation period; sidebar date filters apply to daily and raw tables only.")
    st.metric("Matching records",fmt(len(df)))
    n=st.selectbox("Rows to preview",[100,500,1000,5000],index=1)
    st.dataframe(df.head(n),width="stretch",hide_index=True,height=510)
    if choice=="Raw 15-minute observations" and len(df)>50000:
        st.info("For resource safety on the free host, narrow your filters to 50,000 observations or fewer to export raw intervals. The complete dataset is available in GitHub.")
    else:export(df,"explorer_table","Download selected data as CSV")
    st.markdown("[Complete source data and reproducible code](https://github.com/ejnaik/ProjectFiles/tree/main/Toronto_Ferry_Operations_Analytics)")

def about():
    hero("Methodology","Definitions, evaluation design and responsible interpretation")
    st.markdown("""
**Data:** City of Toronto, Toronto Island Ferry Ticket Counts, historical snapshot May 2015–December 2025.  
**Measurement:** ticket redemptions are terminal-level demand proxies, not actual boarded people or route-level occupancy. Sales and redemptions are separate flows.  
**EDA:** aggregates preserve missing dates, interval profiles normalize by observed buckets, and eligible-day statistics exclude sparse and boundary days.  
**Statistics:** Spearman correlation, within-week bootstrap uncertainty, prior-weekday rolling median/MAD anomaly candidates and K-means normalized intraday shape profiles.  
**Forecasts:** training June 2016–2023, validation 2024, test 2025; lagged/calendar features only. Forecast bands are heuristic; seven-day output is historical and recursive.  
**Optimization:** 24 independent hourly windows, integer dispatches, assumed seats, dispatch limits, resource budget and relative shortage penalty. No real journey schedules or actual service constraints were available.
""")
    st.markdown("[Detailed research methodology](https://github.com/ejnaik/ProjectFiles/blob/main/Toronto_Ferry_Operations_Analytics/docs/METHODOLOGY.md) · [Business findings](https://github.com/ejnaik/ProjectFiles/blob/main/Toronto_Ferry_Operations_Analytics/docs/BUSINESS_FINDINGS.md) · [Power BI kit](https://github.com/ejnaik/ProjectFiles/tree/main/Toronto_Ferry_Operations_Analytics/powerbi)")
    st.caption("Contains information licensed under the Open Government Licence – Toronto. Independent portfolio analysis; no official endorsement.")

st.sidebar.markdown("# FerryOps")
st.sidebar.caption("TORONTO · DEMAND INTELLIGENCE")
PAGES=["Overview","Demand diagnostics","Demand profiles","Forecast intelligence","Capacity planning","Data quality","Data explorer","Methodology"]
page=st.sidebar.radio("Navigate",PAGES,label_visibility="collapsed",key="page")
if page in ["Overview","Demand diagnostics","Demand profiles","Data quality","Data explorer"]:
    f=select_period(daily_data())
    {"Overview":overview,"Demand diagnostics":demand_lab,"Demand profiles":segmentation,"Data quality":quality,"Data explorer":explorer}[page](f)
else:
    {"Forecast intelligence":forecast,"Capacity planning":capacity,"Methodology":about}[page]()
st.sidebar.divider()
st.sidebar.markdown("[GitHub project](https://github.com/ejnaik/ProjectFiles/tree/main/Toronto_Ferry_Operations_Analytics)")
st.sidebar.caption("Historical snapshot · 2015–2025 · no live schedule feed")
