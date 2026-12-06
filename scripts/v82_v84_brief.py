"""V82–V84: observed coupon history and source-quality brief.
No new forecast, system optimization, or claim of complete observation coverage.
"""
from datetime import datetime,timezone,timedelta
from pathlib import Path
from collections import defaultdict,Counter
from scripts.v35_quality import read,timestamp
from scripts.publish import valid_snapshot
from scripts.v80_v81_round import comparable,aligned
from scripts.v41_cycle import index
from scripts.analyze import probabilities,create_analysis
from scripts.collect import write_json

SCHEMA82="v82-observation-history-v1"
SCHEMA83="v83-review-queue-v1"
SCHEMA84="v84-round-brief-v1"

def header(schema,snap,now):
    d={"schema":schema,"generated_at":now.isoformat(),"draw_number":None,"mode":"unavailable","model_effect":0}
    if valid_snapshot(snap,now):
        close=timestamp(snap["reg_close_time"])
        d.update(draw_number=snap["draw_number"],source_snapshot_sha256=snap["sha256"],
                 observed_at=snap["observed_at_utc"],reg_close_time=snap["reg_close_time"],
                 mode="closed" if now>=close else "current_preclose")
    return d

def history(data,snap,now):
    d=header(SCHEMA82,snap,now);d.update(state="no_snapshot",matches=[],observations=0)
    if d["draw_number"] is None:return d
    current=timestamp(snap["observed_at_utc"])
    groups=defaultdict(list)
    for f in (Path(data)/"snapshots"/str(d["draw_number"])).glob("*.json"):
        x=read(f)
        if comparable(x,snap,now):groups[timestamp(x["observed_at_utc"])].append(x)
    series=[];conflicts=0
    for t,docs in sorted(groups.items()):
        # Repeated identical data at one observation time are one observation;
        # ambiguous content at the same time is excluded, not arbitrarily selected.
        signatures={tuple((m["number"],tuple(m["odds"]),tuple(m["streck"])) for m in sorted(x["matches"],key=lambda m:m["number"])) for x in docs}
        if len(signatures)!=1:conflicts+=1;continue
        series.append(min(docs,key=lambda x:x["sha256"]))
    series.append(snap)
    ts=[timestamp(x["observed_at_utc"]) for x in series]
    intervals=[(b-a).total_seconds()/3600 for a,b in zip(ts,ts[1:])]
    d.update(state="comparable" if len(series)>1 else "single_observation",observations=len(series),
             first_observed_at=ts[0].isoformat(),last_observed_at=current.isoformat(),
             span_hours=(current-ts[0]).total_seconds()/3600,largest_gap_hours=max(intervals,default=None),
             observation_days=len({t.date() for t in ts}),ambiguous_times_excluded=conflicts,
             timeline=[{"observed_at":x["observed_at_utc"],"sha256":x["sha256"]} for x in series])
    indices=[index(x) for x in series]
    for m in sorted(snap["matches"],key=lambda x:x["number"]):
        n=m["number"];ps=[probabilities(x[n]["odds"]) for x in indices];cs=[x[n]["streck"] for x in indices]
        # With one observation, no change or range can be inferred.
        market=[round(100*(ps[-1][i]-ps[0][i]),3) for i in range(3)] if len(series)>1 else None
        crowd=[round(cs[-1][i]-cs[0][i],3) for i in range(3)] if len(series)>1 else None
        mr=[round(100*(max(v[i] for v in ps)-min(v[i] for v in ps)),3) for i in range(3)] if len(series)>1 else None
        cr=[round(max(v[i] for v in cs)-min(v[i] for v in cs),3) for i in range(3)] if len(series)>1 else None
        d["matches"].append({"number":n,"home":m["home"],"away":m["away"],
                             "market_delta_pp":market,"crowd_delta_pp":crowd,"market_range_pp":mr,"crowd_range_pp":cr})
    d["warning"]="Observed archive only, not continuous week coverage. Ranges are observed extrema, not bounds on unobserved values."
    return d

def same(doc,snap,now,schema,obs_required=True):
    t=timestamp(doc.get("generated_at"));obs=timestamp(snap.get("observed_at_utc"))
    return (doc.get("schema")==schema and doc.get("draw_number")==snap.get("draw_number") and
            doc.get("source_snapshot_sha256")==snap.get("sha256") and
            timestamp(doc.get("reg_close_time"))==timestamp(snap.get("reg_close_time")) and
            obs is not None and t is not None and obs<=t<=now and now-t<=timedelta(minutes=90) and
            (not obs_required or timestamp(doc.get("observed_at"))==obs))

def queue(snap,quality,report,now):
    d=header(SCHEMA83,snap,now);d.update(status="unavailable",matches=[],gap_counts={})
    if d["mode"]!="current_preclose":
        d["status"]=d["mode"];return d
    q=index(quality) if same(quality,snap,now,"v74-round-readiness-v1") else {}
    r=index(report) if aligned(report,snap,now,"v80-match-report-v1") else {}
    rows=[]
    for m in sorted(snap["matches"],key=lambda x:x["number"]):
        n=m["number"];a=q.get(n,{});b=r.get(n,{})
        if (a.get("home"),a.get("away"))!=(m["home"],m["away"]):a={}
        if (b.get("home"),b.get("away"))!=(m["home"],m["away"]):b={}
        gaps=list(a.get("gaps",[])) if a else ["quality_report_missing"]
        gaps+=list(b.get("gaps",[])) if b else ["match_report_missing"]
        if a and not (a.get("quality_aligned") and a.get("review_aligned")):gaps.append("source_alignment_incomplete")
        if a and not a.get("complete") and not gaps:gaps.append("quality_coverage_incomplete")
        gaps=list(dict.fromkeys(gaps))
        # Operational triage only: missing reports before other source gaps.
        priority="source_check" if not a or not b or "source_alignment_incomplete" in gaps else "data_gap" if gaps or not a.get("complete") else "reviewed"
        rows.append({"number":n,"home":m["home"],"away":m["away"],"priority":priority,
                     "gaps":gaps,"quality_matched":bool(a),"match_report_matched":bool(b)})
    ranks={"source_check":0,"data_gap":1,"reviewed":2}
    d.update(status="reviewed_with_gaps" if any(x["priority"]!="reviewed" for x in rows) else "reviewed",
             matches=sorted(rows,key=lambda x:(ranks[x["priority"]],-len(x["gaps"]),x["number"])),
             gap_counts=dict(Counter(g for x in rows for g in x["gaps"])),
             warning="Operational source-review priority, not an outcome-risk ranking. No missing value is interpreted as a negative sporting signal.")
    return d

def brief(snap,hist,q,quality,match,archive,now):
    d=header(SCHEMA84,snap,now);d.update(status="unavailable",phase="unavailable",archive_families={},matches=[])
    if d["draw_number"] is None:return d
    close=timestamp(snap["reg_close_time"]);obs=timestamp(snap["observed_at_utc"])
    if now>=close:
        d.update(status="closed",phase="closed");return d
    remain=(close-now).total_seconds()/60;age=(now-obs).total_seconds()/60
    stage="final_window" if remain<=120 else "preliminary"
    d.update(phase=stage,minutes_to_close=remain,observation_age_minutes=age)
    q_ok=same(q,snap,now,SCHEMA83) and len(index(q))==13 and q.get("mode")=="current_preclose"
    quality_ok=same(quality,snap,now,"v74-round-readiness-v1") and quality.get("status") in ("reviewed","reviewed_with_gaps") and quality.get("market_ready") is True
    hist_ok=same(hist,snap,now,SCHEMA82)
    match_ok=aligned(match,snap,now,"v80-match-report-v1") and len(index(match))==13
    ar_ok=same(archive,snap,now,"v73-archive-integrity-v1",False)
    d["archive_families"]=archive.get("families",{}) if ar_ok else {}
    d["archive_remote_check"]=archive.get("remote_check") if ar_ok else "not_verified"
    d["history"]={k:hist.get(k) for k in ("observations","span_hours","largest_gap_hours","first_observed_at","last_observed_at")} if hist_ok else None
    d["quality"]={k:quality.get(k) for k in ("status","market_ready","aligned_matches","complete_matches")} if same(quality,snap,now,"v74-round-readiness-v1") else None
    mi=index(match) if match_ok else {};qi=index(q) if q_ok else {}
    for m in sorted(snap["matches"],key=lambda x:x["number"]):
        a=qi.get(m["number"],{});b=mi.get(m["number"],{})
        if (a.get("home"),a.get("away"))!=(m["home"],m["away"]):a={}
        if (b.get("home"),b.get("away"))!=(m["home"],m["away"]):b={}
        d["matches"].append({"number":m["number"],"home":m["home"],"away":m["away"],
                             "review_priority":a.get("priority","source_check"),"gaps":a.get("gaps",["review_queue_missing"]),
                             "counter_evidence":b.get("counter_evidence",[]),"critical_source_matched":bool(b)})
    local_ok=ar_ok and all(archive.get("families",{}).get(k,{}).get("state") in ("valid","not_due","due") for k in ("v44","v51","v63"))
    def verified_receipt(k):
        row=archive.get("families",{}).get(k,{})
        t=timestamp(row.get("remote_checked_at"))
        return row.get("state")=="valid" and row.get("remote")=="verified_before_close" and t is not None and t<=now and t<close
    receipt=ar_ok and all(verified_receipt(k) for k in ("v44","v51","v63"))
    d["all_archive_receipts_before_close"]=bool(receipt)
    limit=120 if remain>1440 else 60
    d["status"]="blocked" if not quality_ok or not q_ok or not match_ok or not hist_ok or age>limit else "reviewed_with_gaps" if q.get("status")!="reviewed" or not local_ok or not receipt else "reviewed"
    d["warning"]="Current operational brief, not an immutable forecast. Remote receipts reflect only this check. No automatic model or system change."
    return d

def publish(data,public,now):
    p=Path(public);s=read(p/"latest.json")
    quality=read(p/"v74"/"latest.json");match=read(p/"v80"/"latest.json")
    h=history(data,s,now);q=queue(s,quality,match,now)
    b=brief(s,h,q,quality,match,read(p/"v73"/"latest.json"),now)
    for v,d in ((82,h),(83,q),(84,b)):write_json(p/f"v{v}"/"latest.json",d)
    return h,q,b

def refresh_brief(public,now):
    p=Path(public)
    d=brief(read(p/"latest.json"),read(p/"v82"/"latest.json"),read(p/"v83"/"latest.json"),
            read(p/"v74"/"latest.json"),read(p/"v80"/"latest.json"),read(p/"v73"/"latest.json"),now)
    write_json(p/"v84"/"latest.json",d)
    return d

if __name__=="__main__":
    refresh_brief(".site/data",datetime.now(timezone.utc))
