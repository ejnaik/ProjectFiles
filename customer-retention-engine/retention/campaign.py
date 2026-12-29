"""ROI-aware allocation of internal review capacity, not learned causal uplift.

Historical RFM measures are observable by the cutoff. Future baskets, cost and
incremental effects are explicit scenario assumptions, NOT Olist estimates.
Service and safety obligations are never rationed by the discretionary budget.
"""
from collections import Counter
from statistics import NormalDist
import math
import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint
from scipy.sparse import coo_matrix

SCENARIOS={"pessimistic":0.5,"base":1.0,"optimistic":1.5}
ACTIONS={"standard_review":{"cost":2.0,"increment":.02},
         "specialist_review":{"cost":6.0,"increment":.055}}

def value_proxy(total,frequency,recency,window=30):
    """Assumed conditional contribution-generating spend, not lifetime value.
    Normalize baskets by frequency, reward observed repeat activity modestly,
    discount less recent purchases and cap the resulting spend at BRL 1,000.
    """
    frequency=max(1,int(frequency))
    aov=max(0,float(total or 0))/frequency
    recency=min(window,max(0,float(recency))) if math.isfinite(recency) else window
    baskets=1+.5*min(frequency-1,4)  # scenario: 1–3 future baskets conditional on reactivation
    recency_factor=1-.25*recency/window  # scenario: more recent purchasers have higher value proxy
    return min(1000,aov*baskets*recency_factor)

def candidates(cohort,agent,scenario,margin_rate):
    """Policy-eligible evidence only; never condition on observed future labels."""
    result=[];policies={}
    eligible=[]
    for c in cohort.evidence_cases():
        routed=agent._route({"case":c})
        if routed["route"]!="Service review":continue
        issue=routed["issue"]
        if issue not in policies:policies[issue]=agent._retrieve(routed)["policy"]["id"]
        policy=policies[issue]
        if policy not in {"P01","P02","P03","P04"}:continue
        proxy=value_proxy(c["total_payment"],c["orders"],c["recency_days"],c.get("lookback_days",30))
        eligible.append((c,policy,proxy))
    # Relative RFM value segments are descriptive, not learned treatment effects.
    if not eligible:return result
    q1,q2=np.quantile([v for _,_,v in eligible],[1/3,2/3])
    for c,policy,proxy in eligible:
        segment="high" if proxy>=q2 else "medium" if proxy>=q1 else "low"
        for name,a in ACTIONS.items():
            effect=min(c.get("inactivity_probability",1),a["increment"]*SCENARIOS[scenario])
            net=effect*proxy*margin_rate-a["cost"]
            result.append({"id":c["id"],"policy":policy,"action":name,"cost_brl":a["cost"],
                           "assumed_incremental_repeat":effect,"net_brl":net,
                           "risk":c.get("inactivity_probability",-c["recency_days"]),"value_proxy_brl":proxy,
                           "value_segment":segment,"frequency":c["orders"],"recency_days":c["recency_days"],"recent":c["recency_days"]<=c.get("recent_threshold_days",15)})
    return result

def summarize(chosen):
    spend=sum(o["cost_brl"] for o in chosen);net=sum(o["net_brl"] for o in chosen)
    return {"customers":len(chosen),"spend_brl":round(spend,2),
            "simulated_net_brl":round(net,2),"simulated_roi":round(net/spend,6) if spend else None,
            "simulated_incremental_repeats":round(sum(o["assumed_incremental_repeat"] for o in chosen),3),
            "action_counts":dict(Counter(o["action"] for o in chosen)),
            "policy_counts":dict(Counter(o["policy"] for o in chosen)),
            "value_segments":dict(Counter(o.get("value_segment","unknown") for o in chosen)),
            "frequent_customers":sum(o.get("frequency",1)>=2 for o in chosen),
            "recent_customers":sum(o.get("recent",o.get("recency_days",30)<=15) for o in chosen)}

def risk_baseline(options,budget):
    """Naive comparison: fixed standard review, highest risk first, no ROI screen.
    Identical evidence eligibility and budget, but no specialist or value decisions.
    """
    chosen=[];remaining=budget
    for o in sorted((x for x in options if x["action"]=="standard_review"),key=lambda x:(-x.get("risk",0),x["id"])):
        if o["cost_brl"]<=remaining:
            chosen.append(o);remaining-=o["cost_brl"]
    return summarize(chosen)

def solve(options,budget,specialist_limit,time_limit=5,min_roi=0.2):
    """Maximize simulated incremental net contribution with minimum action ROI.

    ROI = (incremental gross margin - review cost)/review cost. The floor is
    enforced for every selected action, so portfolio ROI also meets the floor.
    Maximizing raw ratio alone could select one tiny action and waste capacity.
    """
    risk_only=risk_baseline(options,budget)
    before=len({o["id"] for o in options})
    options=[o for o in options if o["net_brl"]>0 and o["net_brl"]>=min_roi*o["cost_brl"]]
    viable=len({o["id"] for o in options})
    used=set();greedy=[];remaining=budget; specialists=0
    for o in sorted(options,key=lambda x:(-x["net_brl"]/x["cost_brl"],x["id"],x["action"])):
        special=o["action"]=="specialist_review"
        if o["id"] in used or o["cost_brl"]>remaining or (special and specialists>=specialist_limit):continue
        greedy.append(o);used.add(o["id"]);remaining-=o["cost_brl"];specialists+=special
    common={"roi_eligible_customers":viable,"below_roi_floor_customers":before-viable,"min_roi":min_roi,
            "risk_only":risk_only,"greedy":summarize(greedy)}
    if not options or budget==0:
        return {**common,"solver_status":"No ROI-qualified feasible actions","mip_gap":None,"optimized":summarize([]),"selected":[]}
    groups={id:i+2 for i,id in enumerate(sorted({o["id"] for o in options}))}
    n=len(options);rows=[];cols=[];vals=[]
    for j,o in enumerate(options):
        rows.extend([0,1,groups[o["id"]]]);cols.extend([j]*3);vals.extend([o["cost_brl"],int(o["action"]=="specialist_review"),1])
    a=coo_matrix((vals,(rows,cols)),shape=(len(groups)+2,n)).tocsc()
    constraints=LinearConstraint(a,np.zeros(len(groups)+2),np.array([budget,specialist_limit]+[1]*len(groups)))
    res=milp(-np.array([o["net_brl"] for o in options]),integrality=np.ones(n),bounds=Bounds(0,1),
             constraints=constraints,options={"time_limit":time_limit,"mip_rel_gap":.001})
    chosen=[] if res.x is None else [o for o,x in zip(options,res.x) if x>.5]
    def feasible(seq):
        return len({o["id"] for o in seq})==len(seq) and sum(o["cost_brl"] for o in seq)<=budget+1e-8 and sum(o["action"]=="specialist_review" for o in seq)<=specialist_limit and all(o["net_brl"]+1e-9>=min_roi*o["cost_brl"] for o in seq)
    if not feasible(chosen) or sum(o["net_brl"] for o in chosen)+1e-8<sum(o["net_brl"] for o in greedy):
        chosen=greedy;status="Greedy fallback (no better feasible solver incumbent)";gap=None
    else:
        status="Optimal / within solver tolerance" if res.status==0 else "Feasible incumbent (solver did not certify optimality)"
        g=getattr(res,"mip_gap",None);gap=float(g) if g is not None and math.isfinite(g) else None
    return {**common,"solver_status":status,"mip_gap":gap,"optimized":summarize(chosen),
            "selected":[{"customer_id":o["id"],"policy":o["policy"],"action":o["action"],"cost_brl":o["cost_brl"],
                         "value_segment":o.get("value_segment"),"simulated_roi":o["net_brl"]/o["cost_brl"]} for o in chosen[:50]]}

def experiment_design(base_rate,absolute_effect=.01):
    """Prospective two-sided 5% alpha, 80% power, equal-allocation approximation."""
    p1=base_rate;p2=min(.999,p1+absolute_effect);pbar=(p1+p2)/2
    z=NormalDist().inv_cdf(.975);power=NormalDist().inv_cdf(.8)
    n=math.ceil((z*math.sqrt(2*pbar*(1-pbar))+power*math.sqrt(p1*(1-p1)+p2*(1-p2)))**2/(p2-p1)**2)
    return {"baseline_repeat_rate":p1,"assumed_treatment_rate":p2,"absolute_effect":p2-p1,"per_arm":n,"total":2*n,
            "alpha":.05,"power":.8,"allocation":"1:1 customer-level randomization; intention-to-treat",
            "warning":"Planning approximation only; re-estimate baseline in eligible consenting population. No actual experiment or uplift estimate."}

def optimize(cohort,agent,budget,specialist_limit,scenario,margin_rate,base_rate,min_roi=.2,focus="all"):
    all_options=candidates(cohort,agent,scenario,margin_rate)
    options=[o for o in all_options if focus=="all" or (focus=="active_or_frequent" and (o["recent"] or o["frequency"]>=2)) or (focus=="active_and_frequent" and o["recent"] and o["frequency"]>=2)]
    result=solve(options,budget,specialist_limit,min_roi=min_roi)
    # Expose the same unrestricted rank-only comparison for all focus settings.
    result["risk_only"]=risk_baseline(all_options,budget)
    return {"simulation_only":True,"contact_authorized":False,"cohort_scope":cohort.scope,"population":cohort.count,
            "eligible_customers":len({o["id"] for o in all_options}),"priority_eligible_customers":len({o["id"] for o in options}),"focus":focus,"budget_brl":budget,"specialist_limit":specialist_limit,
            "scenario":scenario,"margin_rate":margin_rate,"baseline_label":"Recency-only standard review" if cohort.scope=="rfm_180day" else "Risk-only standard review",
            "assumptions":{"costs_and_uplift":ACTIONS,"scenario_multiplier":SCENARIOS[scenario],"conditional_spend_cap_brl":1000,
                           "rfm_value":"average payment per order × (1 + 0.5 × min(frequency − 1, 4)) × (1 − 0.25 × recency/lookback_days), capped at BRL 1,000"},
            **result,
            "experiment_design":experiment_design(base_rate),
            "warning":"Illustrative discretionary internal-review allocation; costs, margins, RFM future-value proxy and incremental repeat effects are assumptions. Not actual ROI or causal estimates. Normal support remains available regardless of value. No offers, outreach or refunds executed."}
