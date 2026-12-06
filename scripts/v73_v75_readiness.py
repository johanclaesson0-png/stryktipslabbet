"""V73–V75: archive integrity, preclose readiness and weekly paired evaluation.
The remote observation is an operational receipt, not cryptographic timestamping.
"""
from datetime import datetime,timezone,timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
import subprocess,hashlib,os,json
from scripts.v35_quality import read,timestamp
from scripts.publish import valid_snapshot,valid_result
from scripts.v44_experiment import valid as valid44
from scripts.v49_v51_experiment import valid as valid51
from scripts.v61_v63_outcomes import valid as valid63
from scripts.v19_evaluation import score
from scripts.v42_validation import binary,pair_metrics
from scripts.v41_cycle import aligned,index
from scripts.collect import write_json

FAMILIES={"v44":(valid44,("indicators","form")),"v51":(valid51,("xg","workload","combined")),
          "v63":(valid63,("draw","direction","combined"))}
LOCAL=ZoneInfo("Europe/Stockholm")

def locate(data,n,family,now):
    path=Path(data)/family/"archive"/f"{n}.json"
    doc=read(path)
    if not path.exists():return "missing",{},None,None
    if doc.get("draw_number")!=n:return "invalid",doc,None,None
    for p in (Path(data)/"snapshots"/str(n)).glob("*.json"):
        snap=read(p)
        if FAMILIES[family][0](doc,snap,now):return "valid",doc,path,p
    return "invalid",doc,None,None

def phase(close,now):
    remaining=close-now
    if remaining>timedelta(hours=2):return "before_window"
    if remaining>=timedelta(minutes=30):return "in_window"
    if remaining>timedelta(0):return "window_ended"
    return "closed"

def archive_status(data,snap,now):
    n=snap.get("draw_number")
    base={"schema":"v73-archive-integrity-v1","generated_at":now.isoformat(),"draw_number":None,
          "phase":"unavailable","families":{},"remote_check":"not_performed","model_effect":0}
    if not valid_snapshot(snap,now):return base
    close=timestamp(snap["reg_close_time"]);stage=phase(close,now)
    base.update(draw_number=n,phase=stage,reg_close_time=close.isoformat(),source_snapshot_sha256=snap["sha256"])
    for family,(_,variants) in FAMILIES.items():
        state,d,p,s=locate(data,n,family,now)
        if n<=4982 and state=="missing":state="not_applicable"
        if state=="missing":
            state={"before_window":"not_due","in_window":"due","window_ended":"missed_window","closed":"missed_window"}[stage]
        base["families"][family]={"state":state,"frozen_at":d.get("generated_at") if p else None,
                                 "snapshot_sha256":d.get("source_snapshot_sha256") if p else None,
                                 "adjusted":{v:sum(m["predictions"][v]!=m["market_p"] for m in d["matches"]) for v in variants} if p else {},
                                 "remote":"not_checked"}
    return base

def remote_blob(root,commit,path):
    rel=path.relative_to(root).as_posix()
    return subprocess.check_output(["git","show",f"{commit}:{rel}"],cwd=root,stderr=subprocess.DEVNULL,timeout=10)

def verify_remote(root,public,now=None,clock=None,reader=None,commit=None):
    """Call after data push. Fetch actual main and compare exact archive + snapshot bytes."""
    root=Path(root).resolve();public=Path(public);data=root/"data"
    clock=clock or (lambda:datetime.now(timezone.utc));now=now or clock()
    snap=read(public/"latest.json");d=archive_status(data,snap,now)
    d["run_id"]=os.getenv("GITHUB_RUN_ID")
    if not d["families"] or all(x["state"]!="valid" for x in d["families"].values()):
        write_json(public/"v73"/"latest.json",d);return d
    try:
        if commit is None:
            subprocess.run(["git","fetch","--no-tags","origin","main"],cwd=root,check=True,timeout=30,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            commit=subprocess.check_output(["git","rev-parse","FETCH_HEAD"],cwd=root,text=True,timeout=10).strip()
        if not isinstance(commit,str) or len(commit)!=40 or any(c not in "0123456789abcdef" for c in commit):raise ValueError("invalid commit")
        d["remote_commit"]=commit;d["remote_check"]="completed"
        for family,row in d["families"].items():
            if row["state"]!="valid":continue
            state,doc,p,s=locate(data,d["draw_number"],family,now)
            if state!="valid":continue
            try:
                fetch=reader or (lambda f:remote_blob(root,commit,f))
                a,b=fetch(p),fetch(s)
                same=a==p.read_bytes() and b==s.read_bytes()
                at=clock()
                row.update(remote="verified_before_close" if same and at<timestamp(d["reg_close_time"]) else "verified_after_close" if same else "mismatch",
                           remote_checked_at=at.isoformat(),archive_file_sha256=hashlib.sha256(a).hexdigest() if same else None)
            except (OSError,ValueError,subprocess.SubprocessError):row["remote"]="not_found_or_unavailable"
    except (OSError,ValueError,subprocess.SubprocessError):d["remote_check"]="failed"
    d["remote_observed_at"]=clock().isoformat()
    write_json(public/"v73"/"latest.json",d)
    return d

def readiness(snap,quality,review,health,now):
    base={"schema":"v74-round-readiness-v1","generated_at":now.isoformat(),"draw_number":None,"status":"blocked",
          "matches":[],"model_effect":0}
    if not valid_snapshot(snap,now):return base
    n=snap["draw_number"];obs=timestamp(snap["observed_at_utc"]);close=timestamp(snap["reg_close_time"])
    base.update(draw_number=n,source_snapshot_sha256=snap["sha256"],observed_at=obs.isoformat(),reg_close_time=close.isoformat())
    if now>=close:
        base["status"]="closed";return base
    age=(now-obs).total_seconds()/60;limit=120 if close-now>timedelta(days=1) else 60
    q=index(quality) if aligned(quality,snap,now,"v36-v37-match-quality-v1") else {}
    r=index(review) if aligned(review,snap,now,"v38-v39-review-v1") else {}
    for m in snap["matches"]:
        i=m["number"];a=q.get(i,{});b=r.get(i,{})
        if (a.get("home",{}).get("team"),a.get("away",{}).get("team"))!=(m["home"],m["away"]):a={}
        if (b.get("home"),b.get("away"))!=(m["home"],m["away"]):b={}
        issues=list(a.get("issues",[])) if a else ["V36 missing or misaligned"]
        issues+=list(b.get("gaps",[])) if b else ["V38 missing or misaligned"]
        complete=bool(a and b and a.get("state")=="complete" and len(b.get("roles",[]))==9 and not issues)
        base["matches"].append({"number":i,"home":m["home"],"away":m["away"],"quality_aligned":bool(a),
                                "review_aligned":bool(b),"complete":complete,"gaps":list(dict.fromkeys(issues))})
    ht=timestamp(health.get("generated_at"))
    h_ok=health.get("schema")=="v35-data-quality-v1" and health.get("draw_number")==n and timestamp(health.get("observed_at"))==obs and timestamp(health.get("reg_close_time"))==close and ht is not None and obs<=ht<=now and now-ht<=timedelta(minutes=90)
    core={"Grunddata","Grundanalys"}
    hr={x.get("name"):x.get("state") for x in health.get("rows",[]) if isinstance(x,dict)} if h_ok else {}
    market_ready=age<=limit and all(hr.get(k)=="ok" for k in core)
    checked=sum(m["quality_aligned"] and m["review_aligned"] for m in base["matches"])
    full=sum(m["complete"] for m in base["matches"])
    base.update(age_minutes=age,limit_minutes=limit,market_ready=market_ready,aligned_matches=checked,complete_matches=full,
                source_checks=hr,status="blocked" if not market_ready or checked!=13 else "reviewed_with_gaps" if full<13 else "reviewed")
    return base

def week(close):
    y,w,_=close.astimezone(LOCAL).isocalendar()
    return f"{y}-W{w:02d}"

def weekly(data,now,verified):
    data=Path(data);groups={};rejected=0;pending=0
    for family,(_,variants) in FAMILIES.items():
        for f in (data/family/"archive").glob("*.json"):
            if not f.stem.isdigit():rejected+=1;continue
            n=int(f.stem);state,d,p,s=locate(data,n,family,now)
            if state!="valid":rejected+=1;continue
            close=timestamp(d["reg_close_time"])
            if n not in verified:pending+=1;continue
            official=read(data/"results"/f"{n}.json")
            if official.get("draw_number")!=n or not valid_result(official,{n:close},now):rejected+=1;continue
            w=week(close);g=groups.setdefault(w,{"draws":set(),"families":{},"cohorts":{}})
            g["draws"].add(n);g["cohorts"].setdefault((n,d["source_snapshot_sha256"],d["observed_at"]),set()).add(family)
            for v in variants:
                rs=g["families"].setdefault(f"{family}:{v}",[])
                for m in d["matches"]:
                    y=official["outcome"][m["number"]-1];p=m["market_p"];q=m["predictions"][v]
                    events={"draw":[binary(p,y,1),binary(q,y,1)]}
                    fav=max(range(3),key=lambda j:p[j])
                    if fav!=1:
                        j=2 if fav==0 else 0
                        events["opponent_win"]=[binary(p,y,j),binary(q,y,j)]
                        if j==2:events["away_upset"]=events["opponent_win"]
                    rs.append({"draw":n,"market":score(p,y),"candidate":score(q,y),"events":events,"changed":p!=q})
    weeks=[]
    for w,g in sorted(groups.items(),reverse=True):
        metrics={k:{"all":pair_metrics(rs),"adjusted_only":pair_metrics([r for r in rs if r["changed"]])} for k,rs in g["families"].items()}
        same=sum(fs==set(FAMILIES) for fs in g["cohorts"].values())
        weeks.append({"week":w,"settled_draws":len(g["draws"]),"shared_snapshot_draws":same,"metrics":metrics})
    return {"schema":"v75-weekly-evaluation-v1","generated_at":now.isoformat(),"current_week":week(now),
            "weeks":weeks,"pending_family_archives":pending,"rejected_family_archives":rejected,"model_effect":0,
            "warning":"Validated local preclose archive timestamps, not independent proof of publication. Different snapshot cohorts are not a leaderboard."}

def publish(data,public,now,verified):
    p=Path(public);snap=read(p/"latest.json")
    a=archive_status(data,snap,now)
    b=readiness(snap,read(p/"v36"/"latest.json"),read(p/"v38"/"latest.json"),read(p/"v35"/"latest.json"),now)
    c=weekly(data,now,verified)
    for v,d in ((73,a),(74,b),(75,c)):write_json(p/f"v{v}"/"latest.json",d)
    return a,b,c

if __name__=="__main__":
    d=verify_remote(".",".site/data")
    print("V73 remote audit",json.dumps(d,ensure_ascii=False),flush=True)
