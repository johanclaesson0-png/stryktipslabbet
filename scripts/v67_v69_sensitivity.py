"""V67–V69: sensitivity and historical robustness research.
No live system recommendations, no change to the production optimizer.
"""
import math
from pathlib import Path
from scripts.analyze import optimize,selected_signs,evaluate_probability,correct_rows
from scripts.v19_evaluation import choose_report
from scripts.v40_learning import pick_source,audit_draw
from scripts.v35_quality import timestamp,read
from scripts.collect import write_json

BUDGETS=(100,1800)
RULES="v67-v69-fixed-2026-12-06"
STRATEGIES=("nominal","uniform_3pp","gap_scenario_5pp")
SIGNS="1X2"

def mass(p,mask):
    return sum(p[j] for j in range(3) if mask&(1<<j))

def worst_mass(p,mask,radius):
    # Independent per-match box intersected with probability simplex.
    if mask==7:return 1.
    lo=[max(0.,x-radius) for x in p];hi=[min(1.,x+radius) for x in p]
    return max(sum(lo[j] for j in range(3) if mask&(1<<j)),1-sum(hi[j] for j in range(3) if not mask&(1<<j)),0.)

def exact(rows,cost,radii=None,skip=None):
    """Best log coverage by exact row count; optional skipped match."""
    dp={1:(0.,())}
    for i,p in enumerate(rows):
        if i==skip:continue
        nxt={}
        for old,(s,ms) in dp.items():
            for mask in range(1,8):
                n=old*mask.bit_count()
                if n>cost or cost%n:continue
                v=mass(p,mask) if radii is None else worst_mass(p,mask,radii[i])
                if v<=0:continue
                score=s+math.log(v)
                if n not in nxt or score>nxt[n][0]+1e-12:nxt[n]=(score,ms+(mask,))
        dp=nxt
    return dp

def sensitivity(rows,cost,masks):
    """One match at a time; transfer 1..10 pp from one outcome to another.
    Test all six directed transfers, not only those that align with facit.
    Report first *strict* change, not an exact continuous threshold.
    """
    out=[]
    for i,p in enumerate(rows):
        others=exact(rows,cost,skip=i)
        def options(q):
            opts={}
            for mask in range(1,8):
                k=mask.bit_count()
                if cost%k or cost//k not in others:continue
                opts[mask]=others[cost//k][0]+math.log(mass(q,mask))
            return opts
        base=options(p);m=masks[i]
        runner=max((v for k,v in base.items() if k!=m),default=None)
        changes=[]
        for a in range(3):
            for z in range(3):
                if a==z:continue
                for step in range(1,11):
                    d=step/100
                    if p[a]-d<=0:break
                    q=p[:];q[a]-=d;q[z]+=d
                    opts=options(q)
                    best=max(opts,key=opts.get)
                    if opts[best]>opts[m]+1e-10:
                        changes.append({"from":SIGNS[a],"to":SIGNS[z],"first_grid_pp":step,
                                        "alternative_count":best.bit_count()})
                        break
        out.append({"number":i+1,"selected_count":m.bit_count(),
                    "relative_best_alternative":math.exp(runner-base[m]) if runner is not None else None,
                    "first_grid_pp":min((x["first_grid_pp"] for x in changes),default=None),
                    "tested_directions":len(changes)})
    return out

def scenarios(base,audit):
    p=[m["p"] for m in base["matches"]]
    # A wider stress range is an explicit assumption, NOT evidence that
    # a missing report makes any result more likely.
    by={r["number"]:r for r in audit["rows"]}
    radius=[.05 if by.get(i+1,{}).get("gaps") else .03 for i in range(13)]
    return p,{"nominal":[0.]*13,"uniform_3pp":[.03]*13,"gap_scenario_5pp":radius}

def compare(base,official,audit,include_sensitivity=False):
    p,radii=scenarios(base,audit);out={}
    outcome=official["outcome"]
    for budget in BUDGETS:
        cost,m=optimize(p,budget)
        report={}
        for name,rs in radii.items():
            masks=m if name=="nominal" else exact(p,cost,rs)[cost][1]
            # Preserve nominal tie if equivalent under the stress objective.
            baseline=math.prod(worst_mass(q,k,d) for q,k,d in zip(p,m,rs))
            worst=math.prod(worst_mass(q,k,d) for q,k,d in zip(p,masks,rs))
            if abs(worst-baseline)<=1e-12:masks=m;worst=baseline
            choices=[selected_signs(k) for k in masks]
            dist=correct_rows(choices,outcome)
            report[name]={"cost":cost,"nominal_p13":evaluate_probability(masks,p),
                          "stress_p13":worst,"nominal_system_stress_p13":baseline,
                          "changed_matches":sum(a!=b for a,b in zip(m,masks)),
                          "spikes":sum(k.bit_count()==1 for k in masks),
                          "halves":sum(k.bit_count()==2 for k in masks),
                          "full":sum(k.bit_count()==3 for k in masks),
                          "max_correct":max(i for i,v in enumerate(dist) if v),
                          "hypothetical_paid":sum(dist[i]*official["payouts"][str(i)] for i in (10,11,12,13))}
        out[str(budget)]={"cost":cost,"strategies":report}
        if include_sensitivity:out[str(budget)]["sensitivity"]=sensitivity(p,cost,m)
    return out

def build(data,now,verified):
    data=Path(data);rounds=[]
    for n in sorted(verified):
        candidate=choose_report(data,n,now)
        if not candidate:continue
        _,base,official=candidate
        try:
            i=pick_source(data,"match_insights",base,now,("source_observed_at_utc",))
            m=pick_source(data,"market_moves",base,now,("observed_at_utc",))
            audit=audit_draw(base,official,i,m,now)
            rounds.append({"draw":n,"observed_at":base["observed_at_utc"],
                           "budgets":compare(base,official,audit)})
        except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError,StopIteration):continue
    latest=None
    if rounds:
        n=rounds[-1]["draw"];_,base,official=choose_report(data,n,now)
        i=pick_source(data,"match_insights",base,now,("source_observed_at_utc",))
        m=pick_source(data,"market_moves",base,now,("observed_at_utc",))
        latest={"draw":n,"observed_at":base["observed_at_utc"],
                "matches":[{"number":r["number"],"home":r["home"],"away":r["away"]} for r in base["matches"]],
                "budgets":compare(base,official,audit_draw(base,official,i,m,now),True)}
    totals={}
    for b in BUDGETS:
        totals[str(b)]={}
        for k in STRATEGIES:
            rs=[r["budgets"][str(b)]["strategies"][k] for r in rounds]
            totals[str(b)][k]={"draws":len(rs),"cost":sum(r["cost"] for r in rs),
                             "hypothetical_paid":sum(r["hypothetical_paid"] for r in rs),
                             "mean_max_correct":sum(r["max_correct"] for r in rs)/len(rs) if rs else None,
                             "draws_with_changed_system":sum(r["changed_matches"]>0 for r in rs),
                             "mean_nominal_p13":sum(r["nominal_p13"] for r in rs)/len(rs) if rs else None}
    return latest,rounds,totals

def publish(data,public,now,verified):
    latest,rounds,totals=build(data,now,verified);public=Path(public)
    common={"generated_at":now.isoformat(),"rules":RULES,"mode":"retrospective_exploratory","model_effect":0}
    v67={**common,"schema":"v67-sensitivity-v1","latest":latest,
         "warning":"One-match transfers on a 1 pp grid up to 10 pp; null means no strict change found, not infinite stability."}
    v68={**common,"schema":"v68-stress-v1","latest":latest,
         "warning":"3/5 pp box ranges are assumed stress scenarios, not calibrated confidence intervals. Independent match model; no live advice."}
    v69={**common,"schema":"v69-allocation-history-v1","draws":len(rounds),"totals":totals,"rounds":rounds,
         "warning":"Rules chosen after 4982. Identical costs within each historical draw. Small sample, no independent validation or expected-return claim."}
    for v,d in ((67,v67),(68,v68),(69,v69)):write_json(public/f"v{v}"/"latest.json",d)
    return v67,v68,v69
