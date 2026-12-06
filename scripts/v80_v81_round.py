"""V80/V81: compact match evidence and same-coupon observation comparison."""
from pathlib import Path
from datetime import timedelta
from scripts.v35_quality import read,timestamp
from scripts.publish import valid_snapshot
from scripts.analyze import create_analysis,probabilities
from scripts.v56_v57_match_review import index
from scripts.collect import write_json

SCHEMA80="v80-match-report-v1"
SCHEMA81="v81-round-change-v1"

def aligned(doc,snap,now,schema):
    t=timestamp(doc.get("generated_at"))
    obs=timestamp(snap["observed_at_utc"]);close=timestamp(snap["reg_close_time"])
    return (doc.get("schema")==schema and doc.get("mode")=="current_preclose" and
            doc.get("draw_number")==snap["draw_number"] and doc.get("source_snapshot_sha256")==snap["sha256"] and
            timestamp(doc.get("observed_at"))==obs and timestamp(doc.get("reg_close_time"))==close and
            t is not None and obs<=t<=now<close and now-t<=timedelta(minutes=90))

def matched(by,m):
    r=by.get(m["number"],{})
    return r if (r.get("home"),r.get("away"),r.get("market_p"))==(m["home"],m["away"],m["p"]) else {}

def team_summary(profile,strength):
    w=(profile or {}).get("windows",{}).get("overall",{})
    fresh=bool(w.get("complete") and w.get("fresh_21d"))
    xg=fresh and w.get("xg_matches")==5 and w.get("xg") is not None and w.get("xga") is not None
    load=(profile or {}).get("league_load") or {}
    s=strength or {}
    return {"form":{k:w.get(k) for k in ("wins","draws","losses","goals_for","goals_against","points_per_match","latest")} if fresh else None,
            "form_confirmed":w.get("confirmed"),"xg":{k:w[k] for k in ("xg","xga","trend")} if xg else None,
            "elo":s.get("rating"),"adjusted_form":s.get("recent_adjusted_form"),
            "league_matches_7d":load.get("league_matches_7d"),"league_matches_14d":load.get("league_matches_14d")}

def report(snap,comparison,critical,now):
    d={"schema":SCHEMA80,"generated_at":now.isoformat(),"draw_number":None,"mode":"unavailable","matches":[],"model_effect":0}
    if not valid_snapshot(snap,now):return d
    obs=timestamp(snap["observed_at_utc"]);close=timestamp(snap["reg_close_time"])
    d.update(draw_number=snap["draw_number"],source_snapshot_sha256=snap["sha256"],
             observed_at=obs.isoformat(),reg_close_time=close.isoformat(),mode="closed" if now>=close else "current_preclose")
    if now>=close:return d
    base=create_analysis(snap)
    a=index(comparison) if aligned(comparison,snap,now,"v57-match-comparison-v1") else {}
    b=index(critical) if aligned(critical,snap,now,"v60-consolidated-v1") else {}
    rows=[]
    for m in base["matches"]:
        p=matched(a,m);q=matched(b,m)
        gaps=list(p.get("gaps",[])) if p else ["match_comparison_missing"]
        gaps+=list(q.get("gaps",[])) if q else ["critical_review_missing"]
        # V60 strength is tied to V57's exact fixture; require both.
        st=q.get("strength",{}) if p and p.get("league") else {}
        rows.append({"number":m["number"],"home":m["home"],"away":m["away"],"market_p":m["p"],
                     "league":p.get("league"),"home_summary":team_summary(p.get("home_profile"),st.get("home")),
                     "away_summary":team_summary(p.get("away_profile"),st.get("away")),
                     "support":q.get("support",[]),"counter_evidence":q.get("counter_evidence",[]),
                     "gaps":list(dict.fromkeys(gaps)),"sources":{"form":"V57" if p else None,"critical":"V60" if q else None}})
    d["matches"]=rows;d["warning"]="Current descriptive evidence, not a frozen prediction. xG source values are not independently validated; league load excludes cups."
    return d

def identity(s):
    return [(m["number"],m["home"],m["away"],timestamp(m.get("match_start"))) for m in sorted(s["matches"],key=lambda x:x["number"])]

def comparable(old,new,now):
    return (valid_snapshot(old,now) and old.get("draw_number")==new["draw_number"] and
            timestamp(old["reg_close_time"])==timestamp(new["reg_close_time"]) and
            timestamp(old["observed_at_utc"])<timestamp(new["observed_at_utc"]) and
            identity(old)==identity(new) and old.get("sha256") and old.get("sha256")!=new.get("sha256"))

def changes(data,snap,now):
    d={"schema":SCHEMA81,"generated_at":now.isoformat(),"draw_number":None,"mode":"unavailable",
       "state":"no_snapshot","matches":[],"model_effect":0}
    if not valid_snapshot(snap,now):return d
    obs=timestamp(snap["observed_at_utc"]);close=timestamp(snap["reg_close_time"]);n=snap["draw_number"]
    d.update(draw_number=n,source_snapshot_sha256=snap["sha256"],observed_at=obs.isoformat(),reg_close_time=close.isoformat(),
             mode="closed" if now>=close else "current_preclose",state="no_comparable_previous")
    prior=[x for f in (Path(data)/"snapshots"/str(n)).glob("*.json") if comparable(x:=read(f),snap,now)]
    if not prior:return d
    old=max(prior,key=lambda x:(timestamp(x["observed_at_utc"]),x["sha256"]))
    before={m["number"]:m for m in old["matches"]};rows=[]
    for m in sorted(snap["matches"],key=lambda x:x["number"]):
        a=before[m["number"]];p=probabilities(a["odds"]);q=probabilities(m["odds"])
        md=[round(100*(y-x),3) for x,y in zip(p,q)]
        cd=[round(y-x,3) for x,y in zip(a["streck"],m["streck"])]
        rows.append({"number":m["number"],"home":m["home"],"away":m["away"],"market_delta_pp":md,"crowd_delta_pp":cd,
                     "largest_market_pp":max(map(abs,md)),"largest_crowd_pp":max(map(abs,cd))})
    d.update(state="comparable",previous_observed_at=old["observed_at_utc"],previous_snapshot_sha256=old["sha256"],
             elapsed_minutes=(obs-timestamp(old["observed_at_utc"])).total_seconds()/60,
             matches=rows,market_moves_ge3=sum(x["largest_market_pp"]>=3 for x in rows),
             crowd_moves_ge5=sum(x["largest_crowd_pp"]>=5 for x in rows),
             warning="Same coupon, previous distinct archived observation, not previous calendar week. Rounded percentage-point differences; no causal explanation.")
    return d

def publish(data,public,now):
    p=Path(public);s=read(p/"latest.json")
    a=report(s,read(p/"v57"/"latest.json"),read(p/"v60"/"latest.json"),now)
    b=changes(data,s,now)
    write_json(p/"v80"/"latest.json",a);write_json(p/"v81"/"latest.json",b)
    return a,b
