"""V97–V99: prospective data-availability audit, no prediction or model changes."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
from scripts.collect import write_json
from scripts.publish import valid_snapshot, valid_result
from scripts.v35_quality import read, timestamp

SCHEMA="v97-availability-v1"
RULES="v97-fixed-2026-12-06"

def build(public,now):
    public=Path(public)
    snap=read(public/"latest.json")
    out={"schema":SCHEMA,"rules":RULES,"generated_at":now.isoformat(),
         "status":"unavailable","matches":[],"model_effect":0}
    if not valid_snapshot(snap,now) or not snap.get("sha256"):return out
    n=snap["draw_number"];obs=timestamp(snap["observed_at_utc"]);close=timestamp(snap["reg_close_time"])
    out.update(draw_number=n,source_snapshot_sha256=snap["sha256"],observed_at=obs.isoformat(),
               reg_close_time=close.isoformat(),status="closed" if now>=close else "preclose",
               observation_age_minutes=round((now-obs).total_seconds()/60,1))
    if now>=close:return out
    q=read(public/"v74"/"latest.json");qt=timestamp(q.get("generated_at"))
    aligned=(q.get("schema")=="v74-round-readiness-v1" and q.get("draw_number")==n
             and q.get("source_snapshot_sha256")==snap["sha256"] and timestamp(q.get("observed_at"))==obs
             and timestamp(q.get("reg_close_time"))==close and qt and obs<=qt<=now and now-qt<=timedelta(minutes=90))
    qm={m.get("number"):m for m in q.get("matches",[]) if isinstance(m,dict)} if aligned else {}
    s=read(public/"v96"/"latest.json");st=timestamp(s.get("generated_at"))
    aligned_s=(s.get("schema")=="v96-squad-evidence-v1" and s.get("status")=="aligned_preclose"
               and s.get("draw_number")==n and s.get("source_snapshot_sha256")==snap["sha256"]
               and timestamp(s.get("observed_at"))==obs and timestamp(s.get("reg_close_time"))==close and st and obs<=st<=now and now-st<=timedelta(minutes=90))
    sm={(m.get("number"),m.get("team")):m for m in s.get("teams",[]) if isinstance(m,dict)} if aligned_s else {}
    for m in snap["matches"]:
        i=m["number"];r=qm.get(i,{})
        if (r.get("home"),r.get("away"))!=(m["home"],m["away"]):r={}
        sides=[]
        for side in ("home","away"):
            v=sm.get((i,m[side]),{})
            sides.append({"side":side,"team":m[side],"lineup":v.get("lineup","unknown"),
                          "absence_report_available":bool(v.get("absence_reports")) if v else None,
                          "normal_lineup_window_after_close":v.get("normal_lineup_window_after_close")})
        out["matches"].append({"number":i,"home":m["home"],"away":m["away"],
                               "quality_reviewed":bool(r.get("quality_aligned") and r.get("review_aligned")),
                               "complete":bool(r.get("complete")),
                               "gaps":r.get("gaps",[]) if r else ["Aligned match review unavailable"],
                               "sides":sides})
    out["reviewed_matches"]=sum(m["quality_reviewed"] for m in out["matches"])
    out["complete_matches"]=sum(m["complete"] for m in out["matches"])
    out["warning"]="Missing information is not a prediction. Research coverage only."
    return out

def valid_archive(d,snap,now):
    if not valid_snapshot(snap,now):return False
    t=timestamp(d.get("generated_at"));obs=timestamp(d.get("observed_at"));close=timestamp(d.get("reg_close_time"))
    frozen=timestamp(d.get("frozen_at"))
    if not (d.get("schema")==SCHEMA and d.get("rules")==RULES and d.get("status")=="preclose"
            and d.get("model_effect")==0 and d.get("draw_number")==snap["draw_number"]
            and d.get("source_snapshot_sha256")==snap.get("sha256") and snap.get("sha256")
            and obs==timestamp(snap["observed_at_utc"]) and close==timestamp(snap["reg_close_time"])
            and t and frozen and obs and close and obs<=t<=frozen<=now and timedelta(minutes=30)<=close-frozen<=timedelta(hours=2)
            and frozen-t<=timedelta(minutes=15) and frozen-obs<=timedelta(minutes=60)):return False
    rows=d.get("matches")
    if not isinstance(rows,list) or len(rows)!=13:return False
    for a,b in zip(rows,snap["matches"]):
        if not isinstance(a,dict) or any(a.get(k)!=b.get(k) for k in ("number","home","away")):return False
        sides=a.get("sides")
        if not isinstance(sides,list) or len(sides)!=2:return False
        for side,v in zip(("home","away"),sides):
            if not isinstance(v,dict) or v.get("side")!=side or v.get("team")!=b[side] or v.get("lineup") not in ("unknown","confirmed","provider_listed","conflict"):return False
            if any(v.get(k) is not None and type(v[k]) is not bool for k in ("absence_report_available","normal_lineup_window_after_close")):return False
        if type(a.get("quality_reviewed")) is not bool or type(a.get("complete")) is not bool or not isinstance(a.get("gaps"),list) or not all(isinstance(g,str) for g in a["gaps"]):return False
    return True

def freeze(data,public,now):
    data,public=Path(data),Path(public)
    d=read(public/"v97"/"latest.json")
    d["frozen_at"]=now.isoformat()
    n=d.get("draw_number")
    if type(n) is not int:return False
    for p in (data/"snapshots"/str(n)).glob("*.json"):
        if not valid_archive(d,read(p),now):continue
        target=data/"v98"/"archive"/f"{n}.json"
        if target.exists():return False
        write_json(target,d)
        return True
    return False

def evaluate(data,now):
    data=Path(data);rows=[];pending=0;rejected=0
    for p in sorted((data/"v98"/"archive").glob("*.json")):
        d=read(p);n=d.get("draw_number")
        if type(n) is not int or p.stem!=str(n) or not any(valid_archive(d,read(s),now) for s in (data/"snapshots"/str(n)).glob("*.json")):
            rejected+=1;continue
        close=timestamp(d["reg_close_time"])
        result=read(data/"results"/p.name)
        if not result:pending+=1;continue
        if result.get("draw_number")!=n or not valid_result(result,{n:close},now):
            rejected+=1;continue
        rows.append({"draw_number":n,"frozen_at":d["frozen_at"],
                     "matches":[{"number":m["number"],"home":m["home"],"away":m["away"],
                                 "quality_reviewed":m["quality_reviewed"],"complete":m["complete"],
                                 "gaps":m["gaps"],"sides":m["sides"],"official_outcome":result["outcome"][m["number"]-1]} for m in d["matches"]]})
    return {"schema":"v99-availability-evaluation-v1","generated_at":now.isoformat(),
            "settled_draws":len(rows),"pending":pending,"rejected":rejected,"draws":rows,
            "model_effect":0,"warning":"Local timestamped archives only; no independent publication proof or causal inference. No retrospective fill."}

def publish(data,public,now):
    public=Path(public)
    write_json(public/"v97"/"latest.json",build(public,now))
    write_json(public/"v99"/"latest.json",evaluate(data,now))

if __name__=="__main__":
    data,public=Path("data"),Path(".site/data")
    now=datetime.now(timezone.utc)
    freeze(data,public,now)
    write_json(public/"v99"/"latest.json",evaluate(data,now))
