"""V61–V63: fixed outcome experiments and exact equal-cost comparison.
Research only. Freeze before close; never replace the production model."""
from datetime import datetime,timezone,timedelta
from pathlib import Path
import math
from scripts.v35_quality import timestamp,read
from scripts.v49_v51_experiment import prior_rows,bound
from scripts.v59_strength import build_strength,expected
from scripts.v46_v48_depth import team
from scripts.v44_experiment import digest
from scripts.analyze import create_analysis,optimize,selected_signs,correct_rows
from scripts.publish import valid_snapshot,valid_result
from scripts.v19_evaluation import valid_p,score
from scripts.v42_validation import binary,pair_metrics
from scripts.v45_evaluation import interval
from scripts.collect import write_json

SCHEMA="v61-v63-outcome-experiment-v1"
RULES="v61-v63-fixed-2026-12-06"
VARIANTS=("draw","direction","combined")
BUDGETS=(100,1800)
SIGNS="1X2"

def league_evidence(g,day):
    s=build_strength(g,day)
    due=[k for k in g["due"] if k[0]<day.isoformat()]
    usable={k:g["known"][k] for k in due if k in g["known"] and k not in g["conflicts"]}
    if not s["rating_eligible"]:return None
    n=len(usable);draws=sum(h==a for h,a in usable.values())
    def venue(name,side):
        ks=[k for k in due if k[side]==name]
        if len(ks)<5 or any(k not in usable for k in ks):return None
        return {"n":len(ks),"draws":sum(usable[k][0]==usable[k][1] for k in ks)}
    return {"league_n":n,"league_draws":draws,"teams":s["teams"],
            "home":{t:venue(t,1) for t in g["teams"]},"away":{t:venue(t,2) for t in g["teams"]}}

def draw_target(e):
    if not e:return None
    h,a=e.get("home_venue"),e.get("away_venue");n=e["league_n"];d=e["league_draws"]
    if not h or not a or n<40 or not 0<=d<=n:return None
    base=d/n
    rates=[]
    for v in (h,a):
        if v["n"]<5 or not 0<=v["draws"]<=v["n"]:return None
        rates.append((v["draws"]+10*base)/(v["n"]+10))
    return sum(rates)/2

def variants(p,e):
    target=draw_target(e)
    qd=p[:];qs=p[:]
    if target is not None:
        delta=max(-.025,min(.025,.15*(target-p[1])))
        new=p[1]+delta
        if delta:qd=[p[0]*(1-new)/(1-p[1]),new,p[2]*(1-new)/(1-p[1])]
    if e:
        h,a=e.get("home_strength"),e.get("away_strength")
        if h and a and h["rating"] is not None and a["rating"] is not None:
            # Elo expected score includes half a draw; NOT a home-win probability.
            target=expected(h["rating"],a["rating"])-p[1]/2
            hr,ar=h.get("recent_adjusted_form"),a.get("recent_adjusted_form")
            if hr is not None and ar is not None:target+=.10*(hr-ar)
            target=max(.001,min(1-p[1]-.001,target))
            shift=max(-.03,min(.03,.15*(target-p[0])))
            if shift and p[0]+shift>0 and p[2]-shift>0:qs=[p[0]+shift,p[1],p[2]-shift]
    qc=bound(p,[p[i]+(qd[i]-p[i])+(qs[i]-p[i]) for i in range(3)])
    # Exact baseline if neither factor contributes.
    if qd==p and qs==p:qc=p[:]
    if not valid_p(qc):qc=p[:]
    return {"draw":qd,"direction":qs,"combined":qc}

def exact_masks(ps,cost):
    dp={1:(0.,())}
    for p in ps:
        nxt={}
        for old,(s,ms) in dp.items():
            for mask in range(1,8):
                new=old*mask.bit_count()
                if new>cost or cost%new:continue
                v=s+math.log(sum(p[j] for j in range(3) if mask&(1<<j)))
                if new not in nxt or v>nxt[new][0]:nxt[new]=(v,ms+(mask,))
        dp=nxt
    return dp[cost][1]

def systems(rows):
    p=[m["market_p"] for m in rows];q=[m["predictions"]["combined"] for m in rows]
    out={}
    for budget in BUDGETS:
        cost,a=optimize(p,budget)
        b=a if p==q else exact_masks(q,cost)
        out[str(budget)]={"cost":cost,"market":[selected_signs(x) for x in a],"candidate":[selected_signs(x) for x in b],
                          "changed":a!=b}
    return out

def make(snap,groups,now):
    if not valid_snapshot(snap,now):raise ValueError("invalid snapshot")
    obs=timestamp(snap["observed_at_utc"]);close=timestamp(snap["reg_close_time"])
    if snap["draw_number"]<=4982 or not obs<=now or now-obs>timedelta(minutes=60) or not timedelta(minutes=30)<=close-now<=timedelta(hours=2):raise ValueError("outside window")
    base=create_analysis(snap)
    evidence={k:league_evidence(g,obs.date()) for k,g in groups.items()}
    rows=[]
    for m in base["matches"]:
        sm=next(x for x in snap["matches"] if x["number"]==m["number"])
        kick=timestamp(sm.get("match_start"));h,a=team(m["home"]),team(m["away"])
        matched=[k for k,g in groups.items() if kick and kick>=close and any(team(f["home"])==h and team(f["away"])==a and f["date"]==kick.date().isoformat() for f in g["fixtures"])]
        league=matched[0] if len(matched)==1 else None
        lg=evidence.get(league);e=None
        if lg:
            e={"league_n":lg["league_n"],"league_draws":lg["league_draws"],"home_venue":lg["home"].get(h),"away_venue":lg["away"].get(a),
               "home_strength":lg["teams"].get(h),"away_strength":lg["teams"].get(a)}
        rows.append({"number":m["number"],"home":m["home"],"away":m["away"],"league":league,"market_p":m["p"],"evidence":e,"predictions":variants(m["p"],e)})
    sources={k:{"schedule_hash":g["schedule_sha256"],"schedule_fetched":g["schedule_fetched_at"],
                "result_source":g.get("v55_result_source"),"alternative":g.get("alternative_source"),
                "official":g.get("official_evidence",[]),"date_corrections":g.get("date_reconciliation",[]),
                "input_hash":digest(sorted([list(k)+list(v) for k,v in g["known"].items() if k not in g["conflicts"]]))}
             for k,g in groups.items()}
    doc={"schema":SCHEMA,"rules":RULES,"mode":"prospective","draw_number":snap["draw_number"],"observed_at":obs.isoformat(),
         "reg_close_time":close.isoformat(),"generated_at":now.isoformat(),"source_snapshot_sha256":snap["sha256"],
         "sources":sources,"matches":rows,"systems":systems(rows),"model_effect":0}
    return {**doc,"report_sha256":digest(doc)}

def valid(doc,snap,now):
    try:
        if doc["schema"]!=SCHEMA or doc["rules"]!=RULES or doc["mode"]!="prospective" or doc["model_effect"]!=0:return False
        if digest({k:v for k,v in doc.items() if k!="report_sha256"})!=doc["report_sha256"] or not valid_snapshot(snap,now):return False
        obs=timestamp(doc["observed_at"]);close=timestamp(doc["reg_close_time"]);made=timestamp(doc["generated_at"])
        if not obs<=made<=now or made-obs>timedelta(minutes=60) or not timedelta(minutes=30)<=close-made<=timedelta(hours=2):return False
        if doc["draw_number"]<=4982 or doc["draw_number"]!=snap["draw_number"] or doc["source_snapshot_sha256"]!=snap["sha256"] or obs!=timestamp(snap["observed_at_utc"]) or close!=timestamp(snap["reg_close_time"]):return False
        for s in doc["sources"].values():
            if not timestamp(s["schedule_fetched"])<=obs:return False
            v=s.get("result_source") or {};a=s.get("alternative") or {}
            if v.get("fetched_at") and not timestamp(v["fetched_at"])<=obs:return False
            if a and not timestamp(a["fetched_at"])<=timestamp(a["checked_at"])<=obs:return False
            if any(not timestamp(x["observed_at"])<=obs for x in s["official"]):return False
            if any(not timestamp(x["openligadb_checked"])<=obs or not timestamp(x["candidate_fetched"])<=obs for x in s["date_corrections"]):return False
        base=create_analysis(snap)
        if len(doc["matches"])!=13:return False
        for r,m in zip(doc["matches"],base["matches"]):
            if any(r[k]!=m[k] for k in ("number","home","away")) or r["market_p"]!=m["p"]:return False
            if r["evidence"] and r["league"] not in doc["sources"]:return False
            if r["predictions"]!=variants(m["p"],r["evidence"]) or not all(valid_p(p) for p in r["predictions"].values()):return False
        return doc["systems"]==systems(doc["matches"])
    except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError):return False

def freeze(public,data,now,clock=None):
    data=Path(data);snap=read(Path(public)/"latest.json");n=snap.get("draw_number")
    obs=timestamp(snap.get("observed_at_utc"));close=timestamp(snap.get("reg_close_time"))
    if type(n) is not int or not obs or not close or not timedelta(minutes=30)<=close-now<=timedelta(hours=2):return False
    dest=data/"v63"/"archive"/f"{n}.json"
    if dest.exists():return False
    try:
        groups,_=prior_rows(data,obs)
        doc=make(snap,groups,now)
        end=clock() if clock else now
        if end<now or close-end<timedelta(minutes=30) or not valid(doc,snap,end):return False
        write_json(dest,doc);return True
    except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError):return False

def evaluate(data,now,verified):
    data=Path(data);rows={v:[] for v in VARIANTS};pending=rejected=settled=0
    totals={str(b):{"cost":0,"market_paid":0,"candidate_paid":0,"changed":0,"market_best_correct":0,"candidate_best_correct":0} for b in BUDGETS}
    for f in sorted((data/"v63"/"archive").glob("*.json")):
        d=read(f);n=d.get("draw_number")
        if type(n) is not int or f.stem!=str(n):rejected+=1;continue
        snap=next((s for p in (data/"snapshots"/str(n)).glob("*.json") if valid(d,s:=read(p),now)),None)
        if not snap:rejected+=1;continue
        if n not in verified:pending+=1;continue
        official=read(data/"results"/f"{n}.json")
        if official.get("draw_number")!=n or not valid_result(official,{n:timestamp(d["reg_close_time"])},now):rejected+=1;continue
        settled+=1;outcome=official["outcome"]
        for m in d["matches"]:
            y=outcome[m["number"]-1];p=m["market_p"];fav=max(range(3),key=lambda j:p[j])
            for v,q in m["predictions"].items():
                events={"draw":[binary(p,y,1),binary(q,y,1)]}
                if fav!=1:
                    j=2 if fav==0 else 0
                    events["opponent_win"]=[binary(p,y,j),binary(q,y,j)]
                    events["away_upset" if j==2 else "home_upset"]=events["opponent_win"]
                rows[v].append({"draw":n,"market":score(p,y),"candidate":score(q,y),"events":events,"changed":q!=p})
        for b,s in d["systems"].items():
            t=totals[b];t["cost"]+=s["cost"];t["changed"]+=int(s["changed"])
            for side in ("market","candidate"):
                dist=correct_rows(s[side],outcome)
                t[side+"_paid"]+=sum(dist[i]*official["payouts"][str(i)] for i in (10,11,12,13))
                t[side+"_best_correct"]+=max(i for i,v in enumerate(dist) if v)
    summary={}
    for v,rs in rows.items():
        active=[r for r in rs if r["changed"]];m=pair_metrics(rs)
        if m:
            home=[r["events"]["home_upset"] for r in rs if "home_upset" in r["events"]]
            m["home_upset"]={"n":len(home),"market_brier":sum(e[0][0] for e in home)/len(home) if home else None,"candidate_brier":sum(e[1][0] for e in home)/len(home) if home else None}
        summary[v]={"metrics":m,"adjusted_only":pair_metrics(active),"brier_gain_ci95":interval(rs),"model_effect":0}
    return {"settled":settled,"pending":pending,"rejected":rejected,"variants":summary,"equal_cost":totals}

def publish(data,public,now,verified,research=None):
    data=Path(data);public=Path(public);snap=read(public/"latest.json")
    groups,_=prior_rows(data,now) if research is None else research
    coverage={}
    for k,g in groups.items():
        e=league_evidence(g,now.date())
        coverage[k]={"rating_eligible":bool(e),"home_draw_teams":sum(x is not None for x in e["home"].values()) if e else 0,
                     "away_draw_teams":sum(x is not None for x in e["away"].values()) if e else 0}
    n=snap.get("draw_number");close=timestamp(snap.get("reg_close_time"))
    frozen=read(data/"v63"/"archive"/f"{n}.json") if type(n) is int else {}
    archived=bool(frozen and any(valid(frozen,read(f),now) for f in (data/"snapshots"/str(n)).glob("*.json")))
    report={"schema":SCHEMA,"rules":RULES,"generated_at":now.isoformat(),"draw_number":n,"coverage":coverage,
            "archive_status":"recorded" if archived else "unverified" if frozen else "closed_without_archive" if close and now>=close else "awaiting_window",
            "evaluation":evaluate(data,now,verified),"model_effect":0,
            "warning":"Fixed experimental factors, not validated recommendations. No new historical forecasts or automatic model activation."}
    write_json(public/"v63"/"latest.json",report)
    return report

if __name__=="__main__":
    freeze(".site/data","data",datetime.now(timezone.utc),clock=lambda:datetime.now(timezone.utc))
