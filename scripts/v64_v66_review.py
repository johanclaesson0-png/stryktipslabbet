"""V64–V66: spike audit, exploratory factor combinations and model register.
Retrospective replay is explicitly distinct from genuinely frozen experiments.
"""
from pathlib import Path
from collections import defaultdict
from scripts.v35_quality import read,timestamp
from scripts.v19_evaluation import choose_report,score
from scripts.v40_learning import pick_source,audit_draw,summarize
from scripts.v38_v39_review import review
from scripts.v49_v51_experiment import prior_rows
from scripts.v61_v63_outcomes import league_evidence,variants,systems
from scripts.v46_v48_depth import team
from scripts.analyze import create_analysis,correct_rows
from scripts.publish import valid_snapshot
from scripts.collect import write_json

SIGNS="1X2"
RULES="v64-v66-2026-12-06"
COMBOS={
    "crowd_over_and_divergence":("crowd_over_5","crowd_market_divergence"),
    "market_risk_and_divergence":("favorite_miss_ge40","crowd_market_divergence"),
    "h2h_and_divergence":("h2h_nonwins","crowd_market_divergence")
}

def spike_review(base,rr):
    by={m["number"]:m for m in rr["matches"]}
    system=next(s for s in base["systems"] if s["key"]=="balanserad")
    out=[]
    for m in base["matches"]:
        n=m["number"];choice=system["choices"][n-1]
        if len(choice)!=1:continue
        row=by[n];p=m["p"];j=SIGNS.index(choice)
        codes=[f["code"] for f in row["flags"]]
        gaps=row["gaps"]
        # Data gaps are a review blocker, NOT a probability penalty.
        counter=[f for f in row["flags"] if f["code"] in ("h2h_nonwins","recent_draws_home","recent_draws_away")]
        market=[f for f in row["flags"] if f not in counter]
        out.append({"number":n,"home":m["home"],"away":m["away"],"selected":choice,
                    "miss_probability":1-p[j],"alternatives":{s:p[k] for k,s in enumerate(SIGNS) if s!=choice},
                    "market_indicators":market,"sporting_counter_indicators":counter,"gaps":gaps,
                    "review_required":bool(codes or gaps),"model_effect":0})
    return out

def replay(snap,base,official,groups):
    """Later-fetched results, restricted to dates before the original observation.
    Not evidence that these exact records were available pre-close.
    """
    day=timestamp(base["observed_at_utc"]).date();close=timestamp(base["reg_close_time"])
    evid={k:league_evidence(g,day) for k,g in groups.items()}
    rows=[]
    for m in base["matches"]:
        sm=next(x for x in snap["matches"] if x["number"]==m["number"])
        kick=timestamp(sm.get("match_start"));h,a=team(m["home"]),team(m["away"])
        matches=[k for k,g in groups.items() if kick and kick>=close and any(team(f["home"])==h and team(f["away"])==a and f["date"]==kick.date().isoformat() for f in g["fixtures"])]
        league=matches[0] if len(matches)==1 else None
        lg=evid.get(league);e=None
        if lg:
            e={"league_n":lg["league_n"],"league_draws":lg["league_draws"],
               "home_venue":lg["home"].get(h),"away_venue":lg["away"].get(a),
               "home_strength":lg["teams"].get(h),"away_strength":lg["teams"].get(a)}
        rows.append({"number":m["number"],"home":m["home"],"away":m["away"],"league":league,
                     "market_p":m["p"],"evidence":e,"predictions":variants(m["p"],e)})
    # No outcome is used by the feature or system calculations above.
    ss=systems(rows);outcome=official["outcome"]
    for row in rows:row["actual"]=outcome[row["number"]-1]
    metrics={}
    for v in ("draw","direction","combined"):
        metrics[v]={"adjusted":sum(r["predictions"][v]!=r["market_p"] for r in rows),
                    "market_brier":sum(score(r["market_p"],r["actual"])["brier"] for r in rows)/13,
                    "candidate_brier":sum(score(r["predictions"][v],r["actual"])["brier"] for r in rows)/13}
    for s in ss.values():
        for side in ("market","candidate"):
            dist=correct_rows(s[side],outcome)
            s[side+"_correct"]=max(i for i,v in enumerate(dist) if v)
            s[side+"_paid"]=sum(dist[i]*official["payouts"][str(i)] for i in (10,11,12,13))
    return {"mode":"retrospective_later_sources","matches":rows,"metrics":metrics,"systems":ss,
            "warning":"Later-fetched source data and rules designed after the result. Date cutoff excludes matchday, but historical source availability is not established. Not a prospective test."}

def combinations(rounds):
    rows=[r for d in rounds for r in d["rows"] if r["favorite"]!="X"]
    out={}
    for name,codes in COMBOS.items():
        yes=[r for r in rows if all(c in r["flags"] for c in codes)]
        # Missing source is never treated as a measured negative. H2H
        # qualification count is not stored in V40, so positive-only audit.
        eligible=[r for r in rows if "Verifierad oddsrörelse saknas" not in r["gaps"]]
        other=[r for r in eligible if not all(c in r["flags"] for c in codes)] if "h2h_nonwins" not in codes else None
        out[name]={"codes":list(codes),"positive":summarize(yes),
                   "other_with_source":summarize(other) if other is not None else None,
                   "coverage_note":"positive only; H2H eligible sample unknown" if other is None else "comparison restricted to rows with matched market movement report",
                   "model_effect":0}
    return out

def register(public):
    entries=[]
    specs=[("V45","v45",None,"prospective"),("V51","v51","evaluation","prospective"),
           ("V63","v63","evaluation","prospective"),("V42","v42",None,"retrospective")]
    for version,folder,key,mode in specs:
        doc=read(public/folder/"latest.json")
        x=doc.get(key,{}) if key else doc
        for name,v in x.get("variants",{}).items():
            m=v.get("metrics");active=v.get("adjusted_only") or v.get("adjusted_only_metrics")
            n=(m or {}).get("matches",0);changed=(m or {}).get("adjusted_matches",0)
            entries.append({"version":version,"name":name,"mode":mode,"matches":n,"adjusted_matches":changed,
                            "draws":(m or {}).get("draws",0),"adjusted_draws":(active or {}).get("draws",0),
                            "market_brier":(m or {}).get("market_brier"),"candidate_brier":(m or {}).get("candidate_brier"),
                            "market_logloss":(m or {}).get("market_logloss"),"candidate_logloss":(m or {}).get("candidate_logloss"),
                            "state":"no_test_data" if not n else "baseline_only" if not changed else "manual_review_only" if mode=="prospective" and changed>=300 and (active or {}).get("draws",0)>=30 else "insufficient_evidence"})
    return entries

def publish(data,public,now,verified,research=None):
    data=Path(data);public=Path(public)
    hist=read(public/"v40"/"latest.json");rounds=hist.get("rounds",[]) if hist.get("schema")=="v40-learning-v1" else []
    latest=None
    for n in sorted(verified,reverse=True):
        candidate=choose_report(data,n,now)
        if not candidate:continue
        snap,base,official=candidate
        try:
            i=pick_source(data,"match_insights",base,now,("source_observed_at_utc",))
            m=pick_source(data,"market_moves",base,now,("observed_at_utc",))
            rr=review(base,{},i,m,{},{},now)
            audit=audit_draw(base,official,i,m,now)
            groups,_=prior_rows(data,now) if research is None else research
            latest={"draw":n,"observed_at":base["observed_at_utc"],"outcome":official["outcome"],
                    "balanced":audit["balanced"],"spikes":spike_review(base,rr),
                    "replay":replay(snap,base,official,groups)}
            for row in latest["spikes"]:row["actual"]=official["outcome"][row["number"]-1];row["covered"]=row["actual"]==row["selected"]
            break
        except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError,StopIteration):continue
    live=[];snap=read(public/"latest.json")
    if valid_snapshot(snap,now) and now<timestamp(snap["reg_close_time"]):
        base=create_analysis(snap);n=base["draw_number"]
        rr=review(base,read(public/"v36"/"latest.json"),read(public/"match_insights"/f"{n}.json"),
                  read(public/"market_moves"/f"{n}.json"),read(public/"v33"/"latest.json"),read(public/"v34"/"latest.json"),now)
        live=spike_review(base,rr)
    v64={"schema":"v64-spike-review-v1","generated_at":now.isoformat(),"live_draw":snap.get("draw_number"),
         "live_spikes":live,"latest_settled":latest,"model_effect":0,
         "warning":"Review priority only, no automatic change to systems. Retrospective replay uses later data, never claims real pre-close performance."}
    v65={"schema":"v65-combination-audit-v1","generated_at":now.isoformat(),"rules":RULES,
         "mode":"retrospective_exploratory","draws":len(rounds),"combinations":combinations(rounds),"model_effect":0,
         "warning":"Rules chosen after 4982. V40 retained rounds only (up to 30). Overlapping groups and small sample; no causal or validated prediction claim."}
    v66={"schema":"v66-model-register-v1","generated_at":now.isoformat(),"models":register(public),
         "quality":{"v58":[{k:v for k,v in x.items() if k in ("league","due","known_results","crosschecked_xg")} for x in read(public/"v58"/"latest.json").get("leagues",[])],
                    "v63":read(public/"v63"/"latest.json").get("coverage",{})},
         "model_effect":0,"warning":"Separate cohorts and time windows: not a leaderboard. No scores if no test data; baseline-only is not improvement. No automatic promotion."}
    for v,d in ((64,v64),(65,v65),(66,v66)):write_json(public/f"v{v}"/"latest.json",d)
    return v64,v65,v66
