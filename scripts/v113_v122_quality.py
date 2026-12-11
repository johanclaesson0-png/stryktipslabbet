"""V113–122: descriptive source and operational quality. No forecast changes."""
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta, date
from pathlib import Path
import math
from scripts.collect import write_json
from scripts.publish import valid_snapshot
from scripts.v35_quality import read,timestamp
from scripts.v46_v48_depth import cache,team
from scripts.v88_v90_audit import GAMES,valid_other
from scripts.v53_cup_load import observations,cup_load
from scripts.v55_results import SCHEMA as RESULT_SCHEMA,REFERENCE,LICENSE,lower_league_report
from scripts.v158_source_checklist import build as checklist

def collection_receipts(data,report,now):
    result={}
    for game in GAMES:
        r=report.get("collectors",{}).get(game,{})
        start,end=timestamp(r.get("started_at")),timestamp(r.get("completed_at"))
        out={"collector_status":r.get("status","not_reported"),"status":"unknown","matching_observations":None}
        if report.get("run_id") and report.get("run_attempt") and start and end and start<=end<=now:
            root=data/"snapshots" if game=="stryktipset" else data/"other_games"/game/"snapshots"
            seen=set()
            for p in root.glob("*/*.json"):
                d=read(p);t=timestamp(d.get("observed_at_utc"))
                if not t or not start<=t<=end or str(d.get("draw_number"))!=p.parent.name:continue
                if valid_snapshot(d,now) if game=="stryktipset" else valid_other(d,game,now,allow_partial=True):
                    seen.add((d["draw_number"],t))
            out.update(status="observations_match_run_window" if seen else "no_matching_observation",
                       matching_observations=len(seen))
        result[game]=out
    return result

def season_for(now):
    y=now.year if now.month>=7 else now.year-1
    return f"{y}-{str(y+1)[-2:]}",date(y,7,1),date(y+1,7,1)

def fixture_key(r,start,end):
    try:
        if not isinstance(r,dict) or not all(isinstance(r.get(k),str) and r[k].strip() for k in ("home","away")):return None
        day=date.fromisoformat(r["date"]);h,a=team(r["home"]),team(r["away"])
        return (day.isoformat(),h,a) if start<=day<end and h and a and h!=a else None
    except (ValueError,TypeError,KeyError,AttributeError):return None

def score(r):
    s=r.get("score",[r.get("home_goals"),r.get("away_goals")])
    return tuple(s) if isinstance(s,(list,tuple)) and len(s)==2 and all(type(x) is int and 0<=x<=30 for x in s) else None

def schedule_doc(data,league,now):
    season,_,_=season_for(now)
    d=read(data/"v46_v48"/(league+"-schedule.json"));t=timestamp(d.get("fetched_at"))
    if d.get("schema")!="v48-fixtures-v1" or d.get("league")!=league or d.get("season")!=season or not t or t>now or not isinstance(d.get("fixtures"),list):return {},None
    return d,t

def championship(data,now):
    season,start,end=season_for(now)
    d,t=schedule_doc(data,"en.2",now)
    rows=d.get("fixtures",[]);keys=[fixture_key(r,start,end) for r in rows]
    valid=[k for k in keys if k];pairs=Counter(k[1:] for k in valid)
    teams={n for k in valid for n in k[1:]}
    missing={(h,a) for h in teams for a in teams if h!=a}-set(pairs)
    structurally_complete=len(teams)==24 and len(rows)==552 and len(pairs)==552 and len(valid)==len(rows) and not missing
    due={k for k in valid if k[0]<now.date().isoformat()}
    scores=defaultdict(dict);duplicates=set()
    def add(source,rs):
        seen=set()
        for r in rs:
            k=fixture_key(r,start,end);v=score(r) if isinstance(r,dict) else None
            if not k or k[0]>=now.date().isoformat() or v is None:continue
            if k in seen:duplicates.add(k)
            seen.add(k);scores[k][source]=v
    add("schedule",rows)
    primary=read(data/"form"/"leagues"/season/"en.2.json")
    add("openfootball",primary.get("matches",[]) if isinstance(primary.get("matches"),list) else [])
    alt=read(data/"v55"/"candidate.json");at=timestamp(alt.get("fetched_at"))
    if alt.get("schema")==RESULT_SCHEMA and alt.get("source")==REFERENCE and alt.get("license")==LICENSE and at and at<=now and now-at<=timedelta(days=3):
        add("candidate",[r for r in alt.get("rows",[]) if isinstance(r,dict) and r.get("league")=="en.2"])
    xg=cache(data,"xg",now)
    add("xg_dataset",[r for r in xg.get("rows",[]) if isinstance(r,dict) and r.get("league")=="en.2"])
    conflicts={k for k,v in scores.items() if len(set(v.values()))>1}|duplicates
    def source_coverage(source):
        keys={k for k in due if source in scores.get(k,{})}
        clean=keys-conflicts
        latest={}
        for day,h,a in clean:
            for name in (h,a):latest[name]=max(day,latest.get(name,""))
        fresh={name for name,day in latest.items() if 0<(now.date()-date.fromisoformat(day)).days<=21}
        return {"due_with_score":len(keys) if t else None,
                "due_without_score":len(due-keys) if t else None,
                "due_conflicting":len(keys&conflicts) if t else None,
                "latest_uncontested_match":max(latest.values(),default=None),
                "teams_with_recent_result":len(fresh) if t else None,
                "status":"unknown" if not t or not keys else "conflict" if keys&conflicts else "stale" if not fresh else "partial" if len(fresh)<24 else "recent_for_all_teams",
                "note":"Resultat på passerade schemadatum; uppskjutna matcher kan sakna resultat."}
    primary_health=source_coverage("openfootball")
    candidate_health=source_coverage("candidate")
    candidate_health["production_eligible"]=False
    # Schedule and primary are the same source family, not independent corroboration.
    agreeing={k for k,v in scores.items() if len({"openfootball" if s=="schedule" else s for s in v})>=2 and k not in conflicts}
    return {"season":season,"status":"unknown" if not t else "stale" if now-t>timedelta(days=3) else "structurally_complete" if structurally_complete else "incomplete",
            "expected_teams":24,"expected_ordered_pairs":552,"teams":len(teams) if t else None,
            "unique_pairs":len(pairs) if t else None,"duplicate_pairs":sum(v-1 for v in pairs.values()),
            "invalid_rows":len(rows)-len(valid),"missing_pairs_within_observed_teams":len(missing) if t else None,
            "fetched_at":t.isoformat() if t else None,"due_fixtures":len(due) if t else None,
            "due_with_recorded_score":len(due&set(scores)) if t else None,
            "due_without_recorded_score":len(due-set(scores)) if t else None,
            "primary_archive":primary_health,"alternative_candidate":candidate_health,
            "cross_source_agreement":len(due&agreeing) if t else None,
            "conflicting_results":len(conflicts),"conflict_examples":[list(k) for k in sorted(conflicts)[:10]],
            "scores_outside_schedule":len(set(scores)-due) if t else None,
            "warning":"Agreement is not independence. Past scheduled dates without scores may be postponements; not evidence of missing completed results."}

def membership(data,now):
    season,start,end=season_for(now);names=defaultdict(set)
    for league in ("en.1","en.2"):
        d,t=schedule_doc(data,league,now)
        if not t or now-t>timedelta(days=3):continue
        keys=[fixture_key(r,start,end) for r in d["fixtures"]];expected=20 if league=="en.1" else 24
        pairs={k[1:] for k in keys if k};clubs={n for p in pairs for n in p}
        if len(keys)!=expected*(expected-1) or not all(keys) or len(pairs)!=len(keys) or len(clubs)!=expected:continue
        for n in clubs:names[n].add(league)
    return names

def identity(name,names):
    normalized=team(name);leagues=sorted(names.get(normalized,set()))
    return {"status":"matched_schedule_name" if len(leagues)==1 else "conflict" if leagues else "unknown",
            "normalized":normalized,"candidate_leagues":leagues,"official_id_verified":False}

def xg_evidence(doc,ident,now):
    if ident["status"]!="matched_schedule_name":return {"status":"unknown","reason":"identity_not_resolved"}
    name=ident["normalized"];league=ident["candidate_leagues"][0]
    t=timestamp(doc.get("fetched_at"));season,start,end=season_for(now)
    if not t or t>now:return {"status":"unknown","reason":"source_unavailable"}
    days=[]
    for r in doc.get("rows",[]):
        k=fixture_key(r,start,end)
        if not k or r.get("league")!=league or name not in k[1:] or k[0]>=now.date().isoformat():continue
        if all(type(r.get(a)) in (int,float) and math.isfinite(r[a]) and 0<=r[a]<=20 for a in ("xg_home","xg_away")):days.append(k[0])
    last=max(days,default=None);age=(now.date()-date.fromisoformat(last)).days if last else None
    return {"status":"unknown" if not last else "stale" if age>21 or now-t>timedelta(days=3) else "observed_unverified",
            "matches":len(days),"latest_match_date":last,"match_age_days":age,"fetched_at":t.isoformat(),
            "publication_time_known":False,"preclose_availability_verified":False}

def aligned_report(d,snap,now,schema):
    t=timestamp(d.get("generated_at"));obs=timestamp(snap.get("observed_at_utc"));close=timestamp(snap.get("reg_close_time"))
    return bool(d.get("schema")==schema and d.get("draw_number")==snap.get("draw_number") and d.get("source_snapshot_sha256")==snap.get("sha256") and obs and close and timestamp(d.get("observed_at"))==obs and timestamp(d.get("reg_close_time"))==close and t and obs<=t<=now and t<close and now-t<=timedelta(minutes=90))

def build(data,public,now):
    data,public=Path(data),Path(public)
    op=read(public/"v112/latest.json");snap=read(public/"latest.json")
    out={"schema":"v113-v122-source-quality-v1","generated_at":now.isoformat(),"run_id":op.get("run_id"),"run_attempt":op.get("run_attempt"),
         "model_effect":0,"collection_receipts":collection_receipts(data,op,now),"championship":championship(data,now),
         "lower_league_candidate":lower_league_report(data,now),
         "matches":[],"status":"unavailable","warning":"Research only. No absence, freshness, source agreement or identity proxy is a forecast adjustment."}
    if not valid_snapshot(snap,now) or not snap.get("sha256"):return out
    close=timestamp(snap["reg_close_time"]);obs=timestamp(snap["observed_at_utc"])
    out.update(draw_number=snap["draw_number"],source_snapshot_sha256=snap["sha256"],observed_at=obs.isoformat(),reg_close_time=close.isoformat(),status="closed" if now>=close else "preclose")
    if now>=close:return out
    names=membership(data,now);xg=cache(data,"xg",now);cups,cov=observations(data,now)
    out["cup_coverage"]=cov
    squad=read(public/"v96/latest.json")
    sm={(r.get("number"),r.get("team")):r for r in squad.get("teams",[]) if isinstance(r,dict)} if aligned_report(squad,snap,now,"v96-squad-evidence-v1") else {}
    for m in snap["matches"]:
        sides=[]
        for side in ("home","away"):
            name=m[side];ident=identity(name,names);s=sm.get((m["number"],name),{})
            x=xg_evidence(xg,ident,now)
            # Cup source is positive observations only. Do not equate name matching to official identity.
            load=cup_load(cups,ident["normalized"],now.date()) if ident["status"]=="matched_schedule_name" else {}
            lineup=s.get("lineup","unknown");absence=s.get("absence_reports")
            pstate="conflict" if lineup=="conflict" or s.get("absence_conflicts",0)>0 else "observed_unverified" if lineup in ("confirmed","provider_listed") or absence else "unknown"
            sides.append({"side":side,"team":name,"identity":ident,"xg":x,
                          "cup":{"status":"observed_unverified" if load.get("observed_cup_14d") else "unknown","observed_7d":load.get("observed_cup_7d"),"observed_14d":load.get("observed_cup_14d"),"complete":False},
                          "players":{"status":pstate,"lineup":lineup,"absence_reports":absence,"absence_conflicts":s.get("absence_conflicts"),"normal_lineup_window_after_close":s.get("normal_lineup_window_after_close")}})
        out["matches"].append({"number":m["number"],"home":m["home"],"away":m["away"],"sides":sides})
    out["source_checklist"]=checklist(data,public,snap,out,op,now)
    return out

def publish(data,public,now):
    d=build(Path(data),Path(public),now)
    write_json(Path(public)/"v122/latest.json",d)
    return d

if __name__=="__main__":
    publish(Path("data"),Path(".site/data"),datetime.now(timezone.utc))
