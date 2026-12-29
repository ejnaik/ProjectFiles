"""Constrained allocation of internal review capacity, NOT treatment optimization
from observed data. Costs and uplift are scenario assumptions, not Olist estimates.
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

def candidates(cohort,agent,scenario,margin_rate):
    """Filter strictly by policy and documented issue; don't condition on future labels."""
    result=[]; policies={}
    for c in cohort.evidence_cases():
        routed=agent._route({"case":c})
        if routed["route"]!="Service review":continue
        issue=routed["issue"]
        if issue not in policies:policies[issue]=agent._retrieve(routed)["policy"]["id"]
        policy=policies[issue]
        if policy not in {"P01","P02","P03","P04"}:continue
        # Historical spend proxies a repeat basket, not observed future CLV.
        margin=min(1000,max(0,c["total_payment"] or 0))*margin_rate
        for name,a in ACTIONS.items():
            effect=min(c["inactivity_probability"],a["increment"]*SCENARIOS[scenario])
            result.append({"id":c["id"],"policy":policy,"action":name,"cost_brl":a["cost"],
                           "assumed_incremental_repeat":effect,"net_brl":effect*margin-a["cost"]})
    return result

def solve(options,budget,specialist_limit,time_limit=5):
    """Binary MILP: maximize expected scenario contribution net of review cost.
    One review per customer; budget and specialist workforce constraints.
    Compare a feasible contribution/cost greedy heuristic on identical candidates.
    """
    options=[o for o in options if o["net_brl"]>0]
    def summarize(chosen):
        return {"customers":len(chosen),"spend_brl":round(sum(o["cost_brl"] for o in chosen),2),
                "simulated_net_brl":round(sum(o["net_brl"] for o in chosen),2),
                "simulated_incremental_repeats":round(sum(o["assumed_incremental_repeat"] for o in chosen),3),
                "action_counts":dict(Counter(o["action"] for o in chosen)),
                "policy_counts":dict(Counter(o["policy"] for o in chosen))}
    used=set();greedy=[];remaining=budget; specialists=0
    for o in sorted(options,key=lambda x:(-x["net_brl"]/x["cost_brl"],x["id"],x["action"])):
        special=o["action"]=="specialist_review"
        if o["id"] in used or o["cost_brl"]>remaining or (special and specialists>=specialist_limit):continue
        greedy.append(o);used.add(o["id"]);remaining-=o["cost_brl"];specialists+=special
    if not options or budget==0:
        return {"solver_status":"No positive-net feasible actions","mip_gap":None,"optimized":summarize([]),"greedy":summarize(greedy),"selected":[]}
    groups={id:i+2 for i,id in enumerate(sorted({o["id"] for o in options}))}
    n=len(options); rows=[];cols=[];vals=[]
    for j,o in enumerate(options):
        rows.extend([0,1,groups[o["id"]]]);cols.extend([j]*3);vals.extend([o["cost_brl"],int(o["action"]=="specialist_review"),1])
    a=coo_matrix((vals,(rows,cols)),shape=(len(groups)+2,n)).tocsc()
    constraints=LinearConstraint(a,np.zeros(len(groups)+2),np.array([budget,specialist_limit]+[1]*len(groups)))
    res=milp(-np.array([o["net_brl"] for o in options]),integrality=np.ones(n),bounds=Bounds(0,1),
             constraints=constraints,options={"time_limit":time_limit,"mip_rel_gap":.001})
    chosen=[] if res.x is None else [o for o,x in zip(options,res.x) if x>.5]
    # Verify independently: solver timeout and fractional solutions cannot silently produce bad plans.
    def feasible(seq):
        return len({o["id"] for o in seq})==len(seq) and sum(o["cost_brl"] for o in seq)<=budget+1e-8 and sum(o["action"]=="specialist_review" for o in seq)<=specialist_limit
    if not feasible(chosen) or sum(o["net_brl"] for o in chosen)+1e-8<sum(o["net_brl"] for o in greedy):
        chosen=greedy; status="Greedy fallback (no better feasible solver incumbent)";gap=None
    else:
        status="Optimal / within solver tolerance" if res.status==0 else "Feasible incumbent (solver did not certify optimality)"
        g=getattr(res,"mip_gap",None);gap=float(g) if g is not None and math.isfinite(g) else None
    return {"solver_status":status,"mip_gap":gap,"optimized":summarize(chosen),"greedy":summarize(greedy),
            "selected":[{"customer_id":o["id"],"policy":o["policy"],"action":o["action"],"cost_brl":o["cost_brl"]} for o in chosen[:50]]}

def experiment_design(base_rate,absolute_effect=.01):
    """Two-sided 5% alpha, 80% power, equal-allocation normal approximation.
    No realized treatment observations; recruitment and consent are prerequisites.
    """
    p1=base_rate;p2=min(.999,p1+absolute_effect);pbar=(p1+p2)/2
    z=NormalDist().inv_cdf(.975);power=NormalDist().inv_cdf(.8)
    n=math.ceil((z*math.sqrt(2*pbar*(1-pbar))+power*math.sqrt(p1*(1-p1)+p2*(1-p2)))**2/(p2-p1)**2)
    return {"baseline_repeat_rate":p1,"assumed_treatment_rate":p2,"absolute_effect":p2-p1,"per_arm":n,"total":2*n,
            "alpha":.05,"power":.8,"allocation":"1:1 customer-level randomization; intention-to-treat",
            "warning":"Planning approximation only; re-estimate baseline in eligible consenting population. No actual experiment or uplift estimate."}

def optimize(cohort,agent,budget,specialist_limit,scenario,margin_rate,base_rate):
    options=candidates(cohort,agent,scenario,margin_rate)
    return {"simulation_only":True,"contact_authorized":False,"cohort_scope":cohort.scope,"population":cohort.count,"eligible_customers":len({o["id"] for o in options}),
            "budget_brl":budget,"specialist_limit":specialist_limit,"scenario":scenario,"margin_rate":margin_rate,
            "assumptions":{"costs_and_uplift":ACTIONS,"scenario_multiplier":SCENARIOS[scenario],"basket_proxy_cap_brl":1000},
            **solve(options,budget,specialist_limit),
            "experiment_design":experiment_design(base_rate),
            "warning":"Illustrative internal-review allocation; costs, margins and incremental repeat effects are assumptions, not causal estimates. No offers, outreach or refunds executed."}
