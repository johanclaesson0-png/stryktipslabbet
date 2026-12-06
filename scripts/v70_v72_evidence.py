"""V70–V72: descriptive coverage, information gaps and error diagnostics."""
import math
from collections import defaultdict
from pathlib import Path
from scripts.analyze import optimize,selected_signs,correct_rows
from scripts.v19_evaluation import choose_report
from scripts.v40_learning import pick_source,audit_draw
from scripts.v67_v69_sensitivity import sensitivity
from scripts.v35_quality import read
from scripts.collect import write_json

SIGNS="1X2"
BUDGETS=(100,1800)
RULES="v70-v72-fixed-2026-12-06"

def convolve(d,a,b):
    out=[0.]*(len(d)+1)
    for i,x in enumerate(d):out[i]+=a*x;out[i+1]+=b*x
    return out

def distribution(p,choices):
    """Distribution of best row, and expected number of rows by exact correct count."""
    if len(p)!=13 or len(choices)!=13:raise ValueError("13 matches required")
    best=[1.];expected=[1.]
    for q,s in zip(p,choices):
        if not s or len(set(s))!=len(s) or any(t not in SIGNS for t in s) or len(q)!=3 or any(not math.isfinite(x) or x<0 for x in q) or abs(sum(q)-1)>1e-6:raise ValueError("invalid input")
        m=sum(q[SIGNS.index(t)] for t in s)/sum(q)
        best=convolve(best,1-m,m)
        expected=convolve(expected,len(s)-m,m)
    cost=math.prod(map(len,choices))
    if abs(sum(best)-1)>1e-8 or abs(sum(expected)-cost)>1e-6:raise ArithmeticError("distribution mass")
    return {"cost":cost,"best_exact":best,"best_at_least":{str(k):sum(best[k:]) for k in (10,11,12,13)},
            "expected_rows_exact":expected}

def coverage(base,official):
    p=[m["p"] for m in base["matches"]]
    result={}
    for budget in BUDGETS:
        cost,masks=optimize(p,budget)
        choices=[selected_signs(m) for m in masks]
        d=distribution(p,choices)
        actual=correct_rows(choices,official["outcome"])
        d.update(actual_rows=actual,actual_best=max(i for i,v in enumerate(actual) if v))
        result[str(budget)]=d
    return result

def gap_codes(gaps):
    out=set()
    for s in gaps:
        if s.endswith(": fryst form saknas eller är för gammal"):out.add("form")
        elif s=="Verifierad oddsrörelse saknas":out.add("movement")
        elif s=="Expertunderlag otillräckligt":out.add("experts")
        elif s=="Truppuppgifter och startelvor ej verifierade":out.add("team_news")
        elif s=="Inbördes möten ej verifierade eller inga hittade":out.add("h2h")
        elif s=="Ingen tidsfryst V36-innehållsgranskning":out.add("quality_review")
        else:out.add("other")
    return sorted(out)

def information(base,audit):
    p=[m["p"] for m in base["matches"]]
    cost,masks=optimize(p,1800)
    ss=sensitivity(p,cost,masks)
    out=[]
    for r,s in zip(audit["rows"],ss):
        if r["number"]!=s["number"]:raise ValueError("position mismatch")
        t=s["first_grid_pp"];codes=gap_codes(r["gaps"])
        # Sensitivity is not the expected value of a missing source.
        out.append({"number":r["number"],"home":r["home"],"away":r["away"],"gap_categories":codes,
                    "gaps":r["gaps"],"first_grid_pp":t,"spike":r["spike"],"covered":r["covered"],
                    "market_miss_probability":r["market_miss_probability"],"actual":r["actual"],
                    "review_priority":"near_boundary_with_gap" if codes and t is not None and t<=3 else "gap_other" if codes else "no_reported_gap"})
    return out

def gap_summary(rows):
    out={}
    for key in ("form","movement","experts","team_news","h2h","quality_review","other"):
        yes=[r for r in rows if key in r["gap_categories"]]
        no=[r for r in rows if key not in r["gap_categories"]]
        def stat(rs):
            return {"matches":len(rs),"uncovered":sum(not r["covered"] for r in rs),
                    "spikes":sum(r["spike"] for r in rs),"failed_spikes":sum(r["spike"] and not r["covered"] for r in rs),
                    "near_boundary":sum(r["first_grid_pp"] is not None and r["first_grid_pp"]<=3 for r in rs)}
        out[key]={"reported_gap":stat(yes),"not_reported":stat(no),
                  "comparison_note":"Not reported does not establish source availability; descriptive only."}
    return out

def error_patterns(rows):
    out={}
    for j,s in enumerate(SIGNS):
        predicted=sum(r["market_p"][j] for r in rows)
        actual=sum(r["actual"]==s for r in rows)
        out[s]={"n":len(rows),"expected":predicted,"actual":actual,
                "observed_minus_expected":actual-predicted,
                "binary_brier":sum((r["market_p"][j]-int(r["actual"]==s))**2 for r in rows)/len(rows) if rows else None}
    favorites={}
    for s in SIGNS:
        rs=[r for r in rows if r["favorite"]==s]
        favorites[s]={"n":len(rs),"misses":sum(r["favorite_missed"] for r in rs),
                      "expected_misses":sum(r["market_miss_probability"] for r in rs),
                      "outcomes":{t:sum(r["actual"]==t for r in rs) for t in SIGNS}}
    return {"outcomes":out,"favorites":favorites,
            "spikes":{"total":sum(r["spike"] for r in rows),"failed":sum(r["spike"] and not r["covered"] for r in rows)}}

def model_status(public):
    d=read(Path(public)/"v66"/"latest.json")
    if d.get("schema")!="v66-model-register-v1":return []
    out=[]
    for m in d.get("models",[]):
        a,b=m.get("market_brier"),m.get("candidate_brier")
        out.append({**m,"brier_gain":a-b if a is not None and b is not None else None,
                    "next_step":"collect_frozen_adjusted_forecasts" if m["mode"]=="prospective" and m["state"]!="manual_review_only" else "manual_review" if m["mode"]=="prospective" else "keep_separate_replay"})
    return out

def publish(data,public,now,verified):
    data=Path(data);public=Path(public)
    rounds=[];info=[];errors=[];skipped=0
    for n in sorted(verified):
        candidate=choose_report(data,n,now)
        if not candidate:skipped+=1;continue
        _,base,official=candidate
        try:
            i=pick_source(data,"match_insights",base,now,("source_observed_at_utc",))
            m=pick_source(data,"market_moves",base,now,("observed_at_utc",))
            audit=audit_draw(base,official,i,m,now)
            cov=coverage(base,official);rows=information(base,audit)
            rounds.append({"draw":n,"observed_at":base["observed_at_utc"],"budgets":cov})
            info.append({"draw":n,"observed_at":base["observed_at_utc"],"matches":rows})
            errors.extend(audit["rows"])
        except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError,StopIteration):skipped+=1
    common={"generated_at":now.isoformat(),"rules":RULES,"draws":len(rounds),"skipped_draws":skipped,"mode":"retrospective_exploratory","model_effect":0}
    totals={}
    for b in BUDGETS:
        ds=[r["budgets"][str(b)] for r in rounds]
        totals[str(b)]={"draws":len(ds),"mean_best_at_least":{str(k):sum(d["best_at_least"][str(k)] for d in ds)/len(ds) if ds else None for k in (10,11,12,13)},
                        "observed_best_at_least":{str(k):sum(d["actual_best"]>=k for d in ds) for k in (10,11,12,13)}}
    v70={**common,"schema":"v70-coverage-distribution-v1","latest":rounds[-1] if rounds else None,"totals":totals,
         "warning":"Independent-match market model. Chance of at least one row with k correct differs from expected number of rows. Not payout or return."}
    v71={**common,"schema":"v71-information-gaps-v1","latest":info[-1] if info else None,
         "groups":gap_summary([m for d in info for m in d["matches"]]),
         "warning":"Sensitivity is a hypothetical grid threshold, not the value of information. No causal inference or directional adjustment."}
    models=model_status(public)
    v72={**common,"schema":"v72-error-priorities-v1","matches":len(errors),"errors":error_patterns(errors),"models":models,
         "priorities":["verify_actual_preclose_archives","measure_adjusted_coverage","fill_verified_source_gaps","review_paired_outcome_errors"],
         "warning":"Historical market errors are descriptive; model cohorts differ. No model promotion, no new production weights."}
    for v,d in ((70,v70),(71,v71),(72,v72)):write_json(public/f"v{v}"/"latest.json",d)
    return v70,v71,v72
