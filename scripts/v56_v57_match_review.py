"""V56/V57: source-gated player summaries and match-specific research cards."""
from datetime import timedelta
from pathlib import Path
from scripts.v35_quality import timestamp,read
from scripts.v46_v48_depth import team
from scripts.v49_v51_experiment import prior_rows
from scripts.v52_v54_profiles import profile
from scripts.v53_cup_load import observations
from scripts.collect import write_json
from scripts.publish import valid_snapshot
from scripts.analyze import create_analysis

def index(d):
    rows=d.get("matches",[])
    if not isinstance(rows,list) or len(rows)!=13 or any(not isinstance(m,dict) or type(m.get("number")) is not int for m in rows):return {}
    by={m["number"]:m for m in rows}
    return by if set(by)==set(range(1,14)) else {}

def player_report(base,impact,news,now):
    obs=timestamp(base["observed_at_utc"]);close=timestamp(base["reg_close_time"])
    n=base["draw_number"]
    def aligned(d,schema,time_key,obs_key,hash_required=False):
        t=timestamp(d.get(time_key))
        return (d.get("schema")==schema and d.get("draw_number")==n and
                timestamp(d.get("reg_close_time"))==close and timestamp(d.get(obs_key))==obs and
                t is not None and obs<=t<=now and t<close and now-t<=timedelta(hours=36) and
                (not hash_required or d.get("source_snapshot_sha256")==base["source_snapshot_sha256"]))
    pi=index(impact) if aligned(impact,"stryktipslabbet-player-impact-v17","created_at_utc","source_observed_at_utc",True) else {}
    ni=index(news) if aligned(news,"v34-team-news-public-v1","generated_at","market_observed_at") else {}
    rows=[]
    for m in base["matches"]:
        p=pi.get(m["number"],{});t=ni.get(m["number"],{})
        if (p.get("home"),p.get("away"),p.get("market_p"))!=(m["home"],m["away"],m["p"]):p={}
        if (t.get("home"),t.get("away"))!=(m["home"],m["away"]):t={}
        sides={}
        for side in ("home","away"):
            st=t.get("sides",{}).get(side,{})
            if st.get("team")!=m[side]:st={}
            players=p.get("top_players_"+side,[])
            # These are already validated and licence-approved by the publisher.
            lineup=st.get("lineup") if not st.get("lineup_conflict") else None
            absences=st.get("absences",[])
            ranked=[{k:x[k] for k in ("name","position","minutes","starts","appearances","goals","assists","importance") if k in x} for x in players]
            sides[side]={"team":m[side],"key_players":ranked,"lineup":lineup,
                         "reported_absences":absences,"lineup_conflict":bool(st.get("lineup_conflict")),
                         "absence_conflicts":st.get("absence_conflicts",[]),
                         "ranked_coverage":"source_ranked" if ranked else "unknown",
                         "availability":"reports_found" if absences else "unknown",
                         "squad_strength":None,
                         "warning":"Within-team heuristic rank only; absence of reports does not establish health."}
        rows.append({"number":m["number"],"home":m["home"],"away":m["away"],"sides":sides})
    return rows

def compare_window(h,a):
    if not h or not a:return {"status":"unavailable","differences":None}
    if not all(w.get("complete") and w.get("fresh_21d") for w in (h,a)):
        return {"status":"incomplete","differences":None,"confirmed":[h.get("confirmed",0),a.get("confirmed",0)]}
    keys=("points_per_match","goals_for","goals_against","draws","clean_sheets","xg","xga","trend")
    diff={k:round(h[k]-a[k],3) for k in keys if h.get(k) is not None and a.get(k) is not None}
    return {"status":"descriptive","differences":diff,"confirmed":[5,5]}

def cards(snap,base,groups,cups,players,now):
    by={m["number"]:m for m in players};out=[]
    for m in base["matches"]:
        s=next(x for x in snap["matches"] if x["number"]==m["number"])
        kick=timestamp(s.get("match_start"));h,a=team(m["home"]),team(m["away"])
        matches=[(k,g) for k,g in groups.items() if kick and any(team(f["home"])==h and team(f["away"])==a and f["date"]==kick.date().isoformat() for f in g["fixtures"])]
        league,g=matches[0] if len(matches)==1 else (None,None)
        ph=profile(g,h,now.date(),cups) if g else None;pa=profile(g,a,now.date(),cups) if g else None
        home=ph["windows"] if ph else {};away=pa["windows"] if pa else {}
        form=compare_window(home.get("overall"),away.get("overall"))
        venue=compare_window(home.get("home"),away.get("away"))
        missing=[]
        if not g:missing.append("exact_league_fixture_missing")
        if form["status"]!="descriptive":missing.append("recent_form_incomplete")
        if venue["status"]!="descriptive":missing.append("venue_form_incomplete")
        if not ph or not pa or not ph["verified_recent_xg"] or not pa["verified_recent_xg"]:missing.append("xg_incomplete")
        if not ph or not pa or not ph["league_load"] or not pa["league_load"]:missing.append("league_load_incomplete")
        side=by.get(m["number"],{}).get("sides",{})
        if not all(side.get(s,{}).get("key_players") for s in ("home","away")):missing.append("player_stats_missing")
        if not all(side.get(s,{}).get("lineup") for s in ("home","away")):missing.append("lineups_missing")
        out.append({"number":m["number"],"home":m["home"],"away":m["away"],"league":league,
                    "market_p":m["p"],"home_profile":ph,"away_profile":pa,"overall_comparison":form,
                    "venue_comparison":venue,"players":side,"gaps":missing})
    return out

def publish(data,public,now,research=None):
    data=Path(data);public=Path(public);snap=read(public/"latest.json")
    coverage=read(public/"v52"/"latest.json")
    sources=[{"league":r["league"],**r.get("v55_result_source",{})} for r in coverage.get("leagues",[])]
    from scripts.v55_results import REFERENCE,CREDIT,LICENSE
    v55={"schema":"v55-results-review-v1","generated_at":now.isoformat(),"source":REFERENCE,"credit":CREDIT,"license":LICENSE,
         "status":read(data/"v55"/"status.json"),"leagues":sources,"model_effect":0,
         "warning":"Candidate result facts; source overlap is not independent verification. Not a complete league certification."}
    v56={"schema":"v56-player-review-v1","generated_at":now.isoformat(),"draw_number":None,"matches":[],"model_effect":0}
    v57={"schema":"v57-match-comparison-v1","generated_at":now.isoformat(),"draw_number":None,"matches":[],"model_effect":0}
    if valid_snapshot(snap,now):
        base=create_analysis(snap);n=base["draw_number"];close=timestamp(base["reg_close_time"])
        # Closed coupon: current form is NOT a historical prediction. Do not mix it with preclose market probabilities as advice.
        live=now<close
        pr=player_report(base,read(public/"player_impact"/"latest.json"),read(public/"v34"/"latest.json"),now) if live else []
        groups,_=prior_rows(data,now) if research is None else research;cups,_=observations(data,now)
        # Compare actual upcoming matches only. Current team stats remain available separately in V54.
        ms=cards(snap,base,groups,cups,pr,now) if live else []
        v56.update(draw_number=n,mode="current_preclose" if live else "closed",matches=pr,
                   ranked_teams=sum(bool(s["key_players"]) for m in pr for s in m["sides"].values()),
                   lineup_teams=sum(bool(s["lineup"]) for m in pr for s in m["sides"].values()),
                   warning="Only existing licence-approved V17 and validated V34 reports. No new player source activated.")
        v57.update(draw_number=n,mode="current_preclose" if live else "closed",matches=ms,
                   source_snapshot_sha256=base["source_snapshot_sha256"],observed_at=base["observed_at_utc"],reg_close_time=base["reg_close_time"],
                   exact_fixture_matches=sum(m["league"] is not None for m in ms),
                   comparable_form_matches=sum(m["overall_comparison"]["status"]=="descriptive" for m in ms),
                   warning="Current comparison, not a frozen forecast. No automatic changes to odds. Closed coupons are not reconstructed.")
    for v,d in ((55,v55),(56,v56),(57,v57)):write_json(public/f"v{v}"/"latest.json",d)
    return v55,v56,v57
