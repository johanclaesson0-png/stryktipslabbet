"""V42: exploratory walk-forward probability calibration, no production effect.
Only earlier settled draws may train a later forecast. No tuning on test outcomes.
Historical rules were chosen after draw 4982, so retrospective tests are not
independent validation. Prospective results are separately reported.
"""
from collections import defaultdict
from datetime import datetime,timezone
from pathlib import Path
import math
from scripts.v19_evaluation import choose_report, score, valid_p
from scripts.v40_learning import pick_source
from scripts.v38_v39_review import review, aligned
from scripts.match_insights import validate as validate_insights
from scripts.analyze import optimize,selected_signs,correct_rows
from scripts.v35_quality import timestamp
from scripts.collect import write_json

SCHEMA="v42-validation-v1"
RULES="v42-fixed-2026-12-06"
SIGNS="1X2"
# Fixed design; no threshold search or automatic promotion.
MIN_TRAIN_DRAWS=5
MIN_GROUP=15
SHRINK=40
MAX_SHIFT=.05
DESIGN_END=4982

def fresh_adjusted(facts,cutoff):
    try:
        games=facts["last10_matches"][:5]
        if len(games)!=5:return None
        dates=[datetime.fromisoformat(g["date"]).date() for g in games]
        if dates!=sorted(dates,reverse=True) or not all(d<cutoff for d in dates):return None
        if not 0<(cutoff-dates[0]).days<=21 or len({(g["date"],g["opponent"]) for g in games})!=5:return None
        eligible=[g for g in games if type(g.get("opponent_pre_form_ppg")) in (float,int)
                  and 0<=g["opponent_pre_form_ppg"]<=3 and g.get("points") in (0,1,3)]
        if len(eligible)<3:return None
        # Exploratory: result points plus half of opponent prior PPG above 1.5.
        # Not a learned strength rating; only compare within the same competition.
        return sum(g["points"]+.5*(g["opponent_pre_form_ppg"]-1.5) for g in eligible)/len(eligible)
    except (KeyError,TypeError,ValueError,AttributeError):return None

def features(base,insights,moves,now):
    obs=timestamp(base["observed_at_utc"]);close=timestamp(base["reg_close_time"])
    if not validate_insights(insights,base) or not aligned(insights,base,obs,close,now,("source_observed_at_utc",)):insights={}
    rr=review(base,{},insights,moves,{},{},now)
    ix={m["number"]:m for m in insights.get("matches",[])}
    by={m["number"]:m for m in rr["matches"]}
    obs=timestamp(base["observed_at_utc"])
    rows=[]
    for m in base["matches"]:
        n=m["number"];p=m["p"];r=by[n];i=ix.get(n,{})
        flags={f["code"] for f in r["flags"]}
        group=None
        if r["favorite"]!="X":
            group="combined" if "crowd_market_divergence" in flags and "h2h_nonwins" in flags else "movement" if "crowd_market_divergence" in flags else "h2h" if "h2h_nonwins" in flags else "other"
        h=i.get("home_facts",{});a=i.get("away_facts",{})
        hp=fresh_adjusted(h,obs.date());ap=fresh_adjusted(a,obs.date())
        hl=h.get("inferred_league_table") or {};al=a.get("inferred_league_table") or {}
        same_league=bool(hl.get("league") and hl.get("season") and (hl.get("league"),hl.get("season"))==(al.get("league"),al.get("season")))
        same_league=same_league and all(g.get("league")==hl["league"] for side in (h,a) for g in side.get("last10_matches",[])[:5])
        form=None
        if hp is not None and ap is not None and same_league:
            gap=hp-ap
            form="home" if gap>=.5 else "away" if gap<=-.5 else "even"
        rows.append({"number":n,"p":p,"favorite":r["favorite"],
                     "group":group,"form":form,"flags":sorted(flags)})
    return rows

def records(base,official,insights,moves,now):
    obs=timestamp(base["observed_at_utc"]);close=timestamp(base["reg_close_time"]);seen=timestamp(official["observed_at_utc"])
    if not obs or not close or not seen or not obs<close<=seen<=now or official["draw_number"]!=base["draw_number"]:raise ValueError("invalid result timing")
    outcome=official["outcome"]
    if len(outcome)!=13 or any(x not in SIGNS for x in outcome):raise ValueError("invalid outcome")
    rows=[{**m,"actual":outcome[m["number"]-1]} for m in features(base,insights,moves,now)]
    return {"draw":base["draw_number"],"observed":obs.isoformat(),"close":close.isoformat(),
            "result_seen":seen.isoformat(),"rows":rows,"payouts":official["payouts"]}

def category(row,variant):
    if variant=="form":return row["form"]
    if row["group"] in ("movement","h2h","combined"):return row["favorite"]+":"+row["group"]
    return None

def fit(previous,variant):
    buckets=defaultdict(list)
    for d in previous:
        for r in d["rows"]:
            k=category(r,variant)
            if k:buckets[k].append(r)
    out={}
    for k,rs in buckets.items():
        if len(rs)<MIN_GROUP:continue
        residual=[sum(int(r["actual"]==s)-r["p"][j] for r in rs)/(len(rs)+SHRINK) for j,s in enumerate(SIGNS)]
        scale=min(1,MAX_SHIFT/max(max(abs(v) for v in residual),1e-12))
        out[k]=[v*scale for v in residual]
    return out

def predict(p,delta):
    if delta is None:return p[:]
    q=[max(.001,v+d) for v,d in zip(p,delta)]
    return [v/sum(q) for v in q]

def binary(p,actual,j):
    y=int(actual==SIGNS[j]);v=min(1-1e-12,max(1e-12,p[j]))
    return [(v-y)**2,-math.log(v if y else 1-v)]

def pair_metrics(rows):
    if not rows:return None
    n=len(rows)
    def avg(which,key):return sum(r[which][key] for r in rows)/n
    out={"matches":n,"draws":len({r["draw"] for r in rows}),"adjusted_matches":sum(r["changed"] for r in rows)}
    for k in ("brier","logloss","top1"):
        out["market_"+k]=round(avg("market",k),8);out["candidate_"+k]=round(avg("candidate",k),8)
    for name in ("draw","opponent_win","away_upset"):
        eligible=[r for r in rows if name in r["events"]]
        out[name]={"n":len(eligible),"market_brier":sum(r["events"][name][0][0] for r in eligible)/len(eligible) if eligible else None,
                   "candidate_brier":sum(r["events"][name][1][0] for r in eligible)/len(eligible) if eligible else None,
                   "market_logloss":sum(r["events"][name][0][1] for r in eligible)/len(eligible) if eligible else None,
                   "candidate_logloss":sum(r["events"][name][1][1] for r in eligible)/len(eligible) if eligible else None}
    return out

def compare_systems(p,q,outcome,payouts,budget=1800):
    # Compare identical actual row counts, not merely identical ceilings.
    cost,masks=optimize(p,budget)
    # The optimizer can prefer fewer rows. Use exact-cost DP instead.
    dp={1:(0,())}
    for v in q:
        nxt={}
        for old,(s,ms) in dp.items():
            for mask in range(1,8):
                new=old*mask.bit_count()
                if new>cost or cost%new:continue
                value=s+math.log(sum(v[j] for j in range(3) if mask&(1<<j)))
                if new not in nxt or value>nxt[new][0]:nxt[new]=(value,ms+(mask,))
        dp=nxt
    qm=masks if p==q else dp[cost][1]
    a=[selected_signs(m) for m in masks];b=[selected_signs(m) for m in qm]
    assert math.prod(map(len,a))==math.prod(map(len,b))==cost
    def settle(choices):
        dist=correct_rows(choices,outcome)
        return {"max_correct":max(i for i,v in enumerate(dist) if v),
                "paid":sum(dist[i]*payouts[str(i)] for i in (10,11,12,13))}
    return {"cost":cost,"market":settle(a),"candidate":settle(b),"changed":a!=b}

def walk_forward(rounds,variant):
    if len({d["draw"] for d in rounds})!=len(rounds):raise ValueError("duplicate draw")
    rounds=sorted(rounds,key=lambda d:(timestamp(d["observed"]),d["draw"]))
    scored=[];systems=[];skipped=0
    for d in rounds:
        obs=timestamp(d["observed"])
        previous=[r for r in rounds if r["draw"]!=d["draw"] and timestamp(r["result_seen"])<obs]
        if len(previous)<MIN_TRAIN_DRAWS:skipped+=1;continue
        weights=fit(previous,variant)
        ps=[];qs=[]
        for r in d["rows"]:
            p=r["p"];q=predict(p,weights.get(category(r,variant)))
            ps.append(p);qs.append(q)
            y=r["actual"];events={"draw":[binary(p,y,1),binary(q,y,1)]}
            if r["favorite"] in "12":
                j=2 if r["favorite"]=="1" else 0
                events["opponent_win"]=[binary(p,y,j),binary(q,y,j)]
                if j==2:events["away_upset"]=events["opponent_win"]
            scored.append({"draw":d["draw"],"market":score(p,y),"candidate":score(q,y),"events":events,"changed":p!=q})
        s=compare_systems(ps,qs,"".join(r["actual"] for r in d["rows"]),d["payouts"])
        systems.append({"draw":d["draw"],**s})
    return {"metrics":pair_metrics(scored),"warmup_draws":skipped,"system_draws":len(systems),
            "systems_changed":sum(s["changed"] for s in systems),
            "equal_cost_total":sum(s["cost"] for s in systems),
            "market_paid":sum(s["market"]["paid"] for s in systems),
            "candidate_paid":sum(s["candidate"]["paid"] for s in systems),
            "adjusted_only_metrics":pair_metrics([r for r in scored if r["changed"]]),
            "post_design_replay_metrics":pair_metrics([r for r in scored if r["draw"]>DESIGN_END]),
            "model_effect":0}

def build(data,now,verified_draws):
    rounds=[];skipped=0
    for n in sorted(verified_draws):
        v=choose_report(Path(data),n,now)
        if not v:skipped+=1;continue
        _,base,official=v
        try:
            i=pick_source(Path(data),"match_insights",base,now,("source_observed_at_utc",))
            m=pick_source(Path(data),"market_moves",base,now,("observed_at_utc",))
            rounds.append(records(base,official,i,m,now))
        except (ValueError,KeyError,TypeError,AttributeError,ArithmeticError):skipped+=1
    rows=[r for d in rounds for r in d["rows"]]
    return {"schema":SCHEMA,"rules":RULES,"generated_at":now.isoformat(),
            "draws":len(rounds),"matches":len(rows),"skipped_draws":skipped,
            "coverage":{"adjusted_form_matches":sum(r["form"] is not None for r in rows),
                        "movement_or_h2h_matches":sum(category(r,"indicators") is not None for r in rows)},
            "variants":{v:walk_forward(rounds,v) for v in ("indicators","form")},
            "min_training_draws":MIN_TRAIN_DRAWS,"min_group_matches":MIN_GROUP,"model_effect":0,
            "warning":"Utforskande walk-forward. Regler valda efter 4982; inga oberoende historiska bevis eller automatiska ändringar. Framtida replay är inte samma sak som arkiverad förhandsprognos."}

def publish(data,public_data,now,verified_draws):
    d=build(data,now,verified_draws)
    write_json(Path(public_data)/"v42"/"latest.json",d)
    return d
