"""V49–V51: separate, fixed-weight research experiments.
No change to the production market model. No retrospective experiment freeze.
"""
from datetime import datetime,timezone,timedelta,date
from pathlib import Path
import math
from scripts.v46_v48_depth import cache,team
from scripts.v35_quality import read,timestamp
from scripts.v44_experiment import digest
from scripts.v42_validation import features,category,fit,predict,MIN_TRAIN_DRAWS,binary,pair_metrics
from scripts.v43_inventory import settled_records
from scripts.v19_evaluation import score,valid_p
from scripts.v45_evaluation import interval
from scripts.analyze import create_analysis
from scripts.publish import valid_snapshot,valid_result
from scripts.collect import write_json

SCHEMA="v49-v51-experiment-v1"
RULES="v49-v51-fixed-2026-12-06-v1"
VARIANTS=("xg","workload","combined")
DESIGN_END=4982
SIGNS="1X2"

def prior_rows(data,obs):
    """Use only actually fetched research cache and schedule before observation.
    Match result cross-check is not independent verification of xG values.
    """
    data=Path(data)
    doc=cache(data,"xg",obs);t=timestamp(doc.get("fetched_at"))
    if not t or obs-t>timedelta(days=3):doc={};t=None
    y=obs.year if obs.month>=7 else obs.year-1;season=f"{y}-{str(y+1)[-2:]}"
    cutoff=obs.date().isoformat()
    from scripts.v52_official_scores import official_scores
    official=official_scores(data,obs)
    out={}
    for league,nt in (("en.1",20),("en.2",24)):
        sch=read(data/"v46_v48"/(league+"-schedule.json"))
        st=timestamp(sch.get("fetched_at"))
        fixtures=sch.get("fixtures",[])
        if sch.get("schema")!="v48-fixtures-v1" or sch.get("season")!=season or not st or st>obs or obs-st>timedelta(days=3) or len(fixtures)!=nt*(nt-1):continue
        pairs={(team(f["home"]),team(f["away"])) for f in fixtures}
        if len(pairs)!=len(fixtures) or len({x for p in pairs for x in p})!=nt:continue
        old=read(data/"form"/"leagues"/season/(league+".json"))
        ot=timestamp(old.get("fetched_at_utc"))
        from scripts.v58_dates import correct_dates
        fixtures,date_audit=correct_dates(data,obs,season,league,fixtures,old.get("matches",[]) if ot and ot<=obs else [],official)
        due={(f["date"],team(f["home"]),team(f["away"])):f for f in fixtures if f["date"]<cutoff}
        known={(f["date"],team(f["home"]),team(f["away"])):tuple(f["score"]) for f in due.values() if f.get("score") is not None}
        conflicts=set()
        if ot and ot<=obs:
            for m in old.get("matches",[]):
                k=(m["date"],team(m["home"]),team(m["away"]))
                if k not in due:continue
                v=(m["home_goals"],m["away_goals"])
                if k in known and known[k]!=v:conflicts.add(k)
                else:known[k]=v
        # V52: the V37 alternative was selected for league form, but not
        # read here. Reuse its exact coverage/overlap gate, never its raw rows.
        from scripts.v37_alternative import choose,cache_path
        primary=old.get("matches",[]) if ot and ot<=obs else []
        selected,decision=choose(data,primary,season,league,cutoff,obs)
        alt=read(cache_path(data,season,league))
        checked=timestamp(alt.get("checked_at_utc"))
        qualification_cutoff=cutoff
        # A previous complete source day may still supply individually
        # matched results even when yesterday's new fixtures are not updated.
        # This is NOT a current-day whole-league replacement.
        if not decision.get("eligible") and checked and checked<=obs and checked.date().isoformat()<cutoff:
            qualification_cutoff=checked.date().isoformat()
            selected,decision=choose(data,primary,season,league,qualification_cutoff,obs)
        added=0
        if not decision.get("eligible"):alt={}
        for m in selected if decision.get("eligible") else []:
            k=(m["date"],team(m["home"]),team(m["away"]))
            if k not in due:continue
            v=(m["home_goals"],m["away_goals"])
            if k in known and known[k]!=v:conflicts.add(k)
            elif k not in known:known[k]=v;added+=1
        official_added=0;official_evidence=[]
        for m in official:
            k=(m["date"],m["home"],m["away"])
            if k not in due:continue
            v=m["score"]
            if k in known and known[k]!=v:conflicts.add(k)
            elif k not in known:known[k]=v;official_added+=1
            official_evidence.append(m)
        from scripts.v55_results import reconcile
        additional=reconcile(data,obs,league,due,known,conflicts)
        rows={}
        for m in doc.get("rows",[]):
            if m["league"]!=league or not f"{y}-07-01"<=m["date"]<cutoff:continue
            k=(m["date"],m["home"],m["away"])
            if k in due and k in known and k not in conflicts and known[k]==(m["home_goals"],m["away_goals"]):
                rows[k]=m
        # The complete dated fixture list is a coverage denominator, not proof
        # that every scheduled match actually took place.
        out[league]={"fixtures":fixtures,"due":due,"verified":rows,"known":known,"conflicts":conflicts,
                     "teams":{x for p in pairs for x in p},"schedule_sha256":sch.get("sha256"),
                     "schedule_fetched_at":st.isoformat(),"alternative_added":added,"official_added":official_added,"official_evidence":official_evidence,"v55_result_source":additional,"date_reconciliation":date_audit,
                     "alternative_source":({"source":"OpenLigaDB","license":"ODbL-1.0",
                       "url":alt.get("source_url"),"fetched_at":alt.get("fetched_at_utc"),"checked_at":alt.get("checked_at_utc"),
                       "qualified_before_date":qualification_cutoff} if alt else None)}
    return out,({"raw_sha256":doc.get("raw_sha256"),"fetched_at":t.isoformat()} if t else None)

def team_form(group,name,day):
    scheduled=sorted([k for k in group["due"] if name in k[1:]],reverse=True)
    games=scheduled[:5]
    if len(games)!=5 or any(k not in group["verified"] for k in games):return None
    age=(day-date.fromisoformat(games[0][0])).days
    if not 0<age<=21:return None
    pairs=[]
    for k in games:
        m=group["verified"][k];x,y=m["xg_home"],m["xg_away"]
        if x is None or y is None or not all(type(v) in (float,int) and math.isfinite(v) and 0<=v<=20 for v in (x,y)):return None
        pairs.append((x,y) if m["home"]==name else (y,x))
    avg=lambda xs:sum(xs)/len(xs)
    x=avg([p[0] for p in pairs]);a=avg([p[1] for p in pairs])
    return {"xg":x,"xga":a,"trend":avg([p[0]-p[1] for p in pairs[:2]])-avg([p[0]-p[1] for p in pairs[2:]]),
            "latest":games[0][0],"ids":[group["verified"][k]["id"] for k in games]}

def league_load(group,name,day):
    dates=sorted([k for k in group["due"] if name in k[1:]],reverse=True)
    recent=[k for k in dates if (day-date.fromisoformat(k[0])).days<=14]
    if not recent or any(k not in group["known"] or k in group["conflicts"] for k in recent):return None
    ages=[(day-date.fromisoformat(k[0])).days for k in recent]
    if not all(0<a<=14 for a in ages):return None
    return {"league_days_since_last":min(ages),"league_matches_7d":sum(a<=7 for a in ages),"league_matches_14d":len(ages),
            "scope":"league_only","all_competitions_rest":None}

def poisson(h,a):
    def probs(lam):
        p=[math.exp(-lam)]
        for k in range(1,21):p.append(p[-1]*lam/k)
        return p
    ph,pa=probs(h),probs(a)
    out=[0.,0.,0.]
    for i,x in enumerate(ph):
        for j,y in enumerate(pa):out[0 if i>j else 1 if i==j else 2]+=x*y
    return [v/sum(out) for v in out]

def bound(p,q,limit=.03):
    delta=[b-a for a,b in zip(p,q)]
    scale=min(1.,limit/max(max(abs(d) for d in delta),1e-12))
    return [a+scale*d for a,d in zip(p,delta)]

def predictions(p,xh,xa,lh,la,learned):
    # Fixed heuristic only; no parameter tuning on known outcomes.
    raw=None
    if xh and xa:
        h=max(.2,min(4.,(xh["xg"]+xa["xga"])/2*1.08))
        a=max(.2,min(4.,(xa["xg"]+xh["xga"])/2))
        raw=poisson(h,a)
    x=bound(p,[.85*v+.15*w for v,w in zip(p,raw)]) if raw else p[:]
    # League-only workload is not true fatigue. Compare fixture counts,
    # never assume no cup/international match means rest.
    shift=0.
    if lh and la:
        gap=la["league_matches_7d"]-lh["league_matches_7d"]
        shift=max(-.01,min(.01,.005*gap))
    load=bound(p,[p[0]+shift,p[1],p[2]-shift],.01) if shift and min(p[0]+shift,p[2]-shift)>0 else p[:]
    parts=[q for q in (x,load,*learned) if q!=p]
    combined=bound(p,[p[j]+sum(q[j]-p[j] for q in parts)/len(parts) for j in range(3)]) if parts else p[:]
    return {"xg":x,"workload":load,"combined":combined}

def make(snap,groups,provenance,insights,moves,previous,now,diagnostic=False):
    if not valid_snapshot(snap,now):raise ValueError("invalid snapshot")
    obs=timestamp(snap["observed_at_utc"]);close=timestamp(snap["reg_close_time"])
    if not diagnostic and (snap["draw_number"]<=DESIGN_END or not timedelta(minutes=30)<=close-now<=timedelta(hours=2) or now-obs>timedelta(minutes=60)):
        raise ValueError("outside fixed window")
    base=create_analysis(snap)
    prior=[d for d in previous if d["draw"]!=snap["draw_number"] and timestamp(d["observed"])<timestamp(d["close"])<=timestamp(d["result_seen"])<obs]
    if len({d["draw"] for d in prior})!=len(prior):raise ValueError("duplicate training draw")
    weights={v:fit(prior,v) if len(prior)>=MIN_TRAIN_DRAWS else {} for v in ("form","indicators")}
    ff={r["number"]:r for r in features(base,insights,moves,now)}
    rows=[]
    for m in base["matches"]:
        p=m["p"];h,a=team(m["home"]),team(m["away"])
        # Exact scheduled fixture on the announced kickoff date; no inference
        # from a club's presence in a league alone.
        sm=next(s for s in snap["matches"] if s["number"]==m["number"])
        kick=timestamp(sm.get("match_start"))
        eligible=[(k,g) for k,g in groups.items() if kick and kick>=close and any(team(f["home"])==h and team(f["away"])==a and f["date"]==kick.date().isoformat() for f in g["fixtures"])]
        league,g=eligible[0] if len(eligible)==1 else (None,None)
        xh=team_form(g,h,obs.date()) if g else None;xa=team_form(g,a,obs.date()) if g else None
        lh=league_load(g,h,obs.date()) if g else None;la=league_load(g,a,obs.date()) if g else None
        f=ff[m["number"]]
        learned=[predict(p,weights[v].get(category(f,v))) for v in ("form","indicators")]
        q=predictions(p,xh,xa,lh,la,learned)
        rows.append({"number":m["number"],"home":m["home"],"away":m["away"],"league":league,"market_p":p,
                     "xg_home":xh,"xg_away":xa,"load_home":lh,"load_away":la,"learned":learned,"predictions":q})
    doc={"schema":SCHEMA,"rules":RULES,"mode":"retrospective_diagnostic" if diagnostic else "prospective",
         "draw_number":snap["draw_number"],"observed_at":obs.isoformat(),"reg_close_time":close.isoformat(),"generated_at":now.isoformat(),
         "source_snapshot_sha256":snap["sha256"],"xg_source":provenance,
         "schedules":{k:{"sha256":v["schedule_sha256"],"fetched_at":v["schedule_fetched_at"],"alternative_source":v.get("alternative_source"),"official_evidence":v.get("official_evidence",[]),"v55_result_source":v.get("v55_result_source"),"date_reconciliation":v.get("date_reconciliation",[])} for k,v in groups.items()},
         "training":[{"draw":d["draw"],"result_seen":d["result_seen"],"sha256":digest(d)} for d in prior],
         "matches":rows,"model_effect":0,"warning":"Research only. Fixed heuristic, league-only workload, no actual rest inference or verified xG methodology."}
    return {**doc,"report_sha256":digest(doc)}

def valid(doc,snap,now):
    try:
        if doc["schema"]!=SCHEMA or doc["rules"]!=RULES or doc["mode"]!="prospective" or doc["model_effect"]!=0:return False
        if doc["report_sha256"]!=digest({k:v for k,v in doc.items() if k!="report_sha256"}) or not valid_snapshot(snap,now):return False
        obs=timestamp(doc["observed_at"]);close=timestamp(doc["reg_close_time"]);made=timestamp(doc["generated_at"])
        if not obs<=made<=now or not timedelta(minutes=30)<=close-made<=timedelta(hours=2) or made-obs>timedelta(minutes=60):return False
        if doc["draw_number"]<=DESIGN_END or doc["draw_number"]!=snap["draw_number"] or doc["source_snapshot_sha256"]!=snap["sha256"] or obs!=timestamp(snap["observed_at_utc"]) or close!=timestamp(snap["reg_close_time"]):return False
        if doc["xg_source"] and not timestamp(doc["xg_source"]["fetched_at"])<=obs:return False
        if any(not timestamp(s["fetched_at"])<=obs for s in doc["schedules"].values()):return False
        if any(s.get("alternative_source") and (not timestamp(s["alternative_source"]["fetched_at"])<=timestamp(s["alternative_source"]["checked_at"])<=obs) for s in doc["schedules"].values()):return False
        if any(not timestamp(e["scheduled_kickoff"])<timestamp(e["observed_at"])<=obs for s in doc["schedules"].values() for e in s.get("official_evidence",[])):return False
        if any(not timestamp(e["openligadb_checked"])<=obs or not timestamp(e["candidate_fetched"])<=obs for s in doc["schedules"].values() for e in s.get("date_reconciliation",[])):return False
        if any(s.get("v55_result_source") and s["v55_result_source"].get("fetched_at") and not timestamp(s["v55_result_source"]["fetched_at"])<=obs for s in doc["schedules"].values()):return False
        if len({t["draw"] for t in doc["training"]})!=len(doc["training"]) or any(t["draw"]==doc["draw_number"] or not timestamp(t["result_seen"])<obs for t in doc["training"]):return False
        base=create_analysis(snap)
        if len(doc["matches"])!=13:return False
        for r,m in zip(doc["matches"],base["matches"]):
            if any(r[k]!=m[k] for k in ("number","home","away")) or r["market_p"]!=m["p"]:return False
            if len(r["learned"])!=2 or not all(valid_p(q) for q in r["learned"]):return False
            if len(doc["training"])<MIN_TRAIN_DRAWS and any(q!=m["p"] for q in r["learned"]):return False
            if (r["xg_home"] or r["xg_away"]) and not doc["xg_source"]:return False
            if (r["xg_home"] or r["xg_away"] or r["load_home"] or r["load_away"]) and r["league"] not in doc["schedules"]:return False
            if r["predictions"]!=predictions(m["p"],r["xg_home"],r["xg_away"],r["load_home"],r["load_away"],r["learned"]):return False
            if not all(valid_p(q) for q in r["predictions"].values()):return False
        return True
    except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError):return False

def freeze(public,data,now,clock=None):
    p=Path(public);data=Path(data);snap=read(p/"latest.json")
    n=snap.get("draw_number");obs=timestamp(snap.get("observed_at_utc"));close=timestamp(snap.get("reg_close_time"))
    if type(n) is not int or not obs or not close or not timedelta(minutes=30)<=close-now<=timedelta(hours=2):return False
    target=data/"v51"/"archive"/f"{n}.json"
    if target.exists():return False
    draws={int(f.stem) for f in (data/"results").glob("*.json") if f.stem.isdigit()}
    try:
        groups,prov=prior_rows(data,obs)
        prior=settled_records(data,obs,draws)
        doc=make(snap,groups,prov,read(p/"match_insights"/f"{n}.json"),read(p/"market_moves"/f"{n}.json"),prior,now)
        completed=clock() if clock else now
        if completed<now or close-completed<timedelta(minutes=30) or not valid(doc,snap,completed):return False
        write_json(target,doc)
        return True
    except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError):return False

def evaluate(data,now,verified):
    data=Path(data);rows={v:[] for v in VARIANTS};pending=rejected=settled=0
    for f in sorted((data/"v51"/"archive").glob("*.json")):
        d=read(f);n=d.get("draw_number")
        if type(n) is not int or f.stem!=str(n):rejected+=1;continue
        snap=next((s for p in (data/"snapshots"/str(n)).glob("*.json") if valid(d,s:=read(p),now)),None)
        if not snap:rejected+=1;continue
        if n not in verified:pending+=1;continue
        official=read(data/"results"/f"{n}.json")
        if official.get("draw_number")!=n or not valid_result(official,{n:timestamp(d["reg_close_time"])},now):rejected+=1;continue
        settled+=1
        for m in d["matches"]:
            y=official["outcome"][m["number"]-1];p=m["market_p"]
            for v,q in m["predictions"].items():
                events={"draw":[binary(p,y,1),binary(q,y,1)]}
                fav=max(range(3),key=lambda j:p[j])
                if fav!=1:
                    j=2 if fav==0 else 0
                    events["opponent_win"]=[binary(p,y,j),binary(q,y,j)]
                    if j==2:events["away_upset"]=events["opponent_win"]
                rows[v].append({"draw":n,"market":score(p,y),"candidate":score(q,y),"events":events,"changed":p!=q})
    return {"settled":settled,"pending":pending,"rejected":rejected,
            "variants":{v:{"metrics":pair_metrics(rs),"adjusted_only":pair_metrics([r for r in rs if r["changed"]]),
                            "brier_gain_ci95":interval(rs),"model_effect":0} for v,rs in rows.items()}}

def publish(data,public,now,verified,research=None):
    data=Path(data);p=Path(public);snap=read(p/"latest.json")
    n=snap.get("draw_number");obs=timestamp(snap.get("observed_at_utc"));close=timestamp(snap.get("reg_close_time"))
    # Diagnostics on current research cache, never label them as past forecasts.
    groups,prov=prior_rows(data,now) if research is None else research
    coverage=[]
    for league,g in groups.items():
        coverage.append({"league":league,"verified_results":len(g["verified"]),
                         "teams_xg":sum(team_form(g,t,now.date()) is not None for t in g["teams"]),
                         "teams_load":sum(league_load(g,t,now.date()) is not None for t in g["teams"])})
    frozen=read(data/"v51"/"archive"/f"{n}.json") if type(n) is int else {}
    archived=bool(frozen and any(valid(frozen,read(f),now) for f in (data/"snapshots"/str(n)).glob("*.json")))
    report={"schema":SCHEMA,"rules":RULES,"generated_at":now.isoformat(),"draw_number":n,"source":prov,
            "research_coverage":coverage,"archive_status":"recorded" if archived else "closed_without_archive" if close and now>=close else "awaiting_window",
            "frozen_matches":frozen["matches"] if archived else [],"evaluation":evaluate(data,now,verified),"model_effect":0,
            "warning":"Experiment only; no automatic activation. xG source and league workload are not complete all-competition data."}
    write_json(p/"v51"/"latest.json",report)
    return report

if __name__=="__main__":
    freeze(".site/data","data",datetime.now(timezone.utc),clock=lambda:datetime.now(timezone.utc))
