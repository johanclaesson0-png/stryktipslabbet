"""V91: read actual Actions run metadata; never infer collector success from CI alone."""
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
import json
import os
from scripts.collect import write_json
from scripts.v35_quality import timestamp

URL="https://api.github.com/repos/johanclaesson0-png/stryktipslabbet/actions/workflows/stryktipslabbet.yml/runs?per_page=50"

def summarize(payload, now):
    rows=[]
    for run in payload.get("workflow_runs", []):
        if not isinstance(run,dict) or type(run.get("id")) is not int:
            continue
        created=timestamp(run.get("created_at"))
        started=timestamp(run.get("run_started_at"))
        if not created or created>now:
            continue
        rows.append({"id":run["id"],"event":run.get("event"),"status":run.get("status"),
                     "conclusion":run.get("conclusion"),"created_at":created.isoformat(),
                     "started_at":started.isoformat() if started and created<=started<=now else None})
    rows=list({r["id"]:r for r in rows}.values())
    rows.sort(key=lambda r:r["created_at"],reverse=True)
    scheduled=sorted(timestamp(r["created_at"]) for r in rows if r["event"]=="schedule")
    gaps=[round((b-a).total_seconds()/60,1) for a,b in zip(scheduled,scheduled[1:])]
    latest=scheduled[-1] if scheduled else None
    success=next((r for r in rows if r["event"]=="schedule" and r["status"]=="completed" and r["conclusion"]=="success"),None)
    age=(now-latest).total_seconds()/60 if latest else None
    return {"schema":"v91-actions-evidence-v1","generated_at":now.isoformat(),
            "status":"observed","runs":rows,"scheduled_runs":len(scheduled),
            "max_observed_schedule_gap_minutes":max(gaps,default=None),
            "latest_scheduled_created_at":latest.isoformat() if latest else None,
            "latest_scheduled_age_minutes":round(age,1) if age is not None else None,
            "latest_successful_scheduled_created_at":success["created_at"] if success else None,
            "schedule_evidence_state":"unknown" if age is None else "no_recent_scheduled_run" if age>90 else "recent_creation_observed",
            "warning":"Creation times of returned runs, not planned cron slots. No proof of missing runs outside this sample or of collector success.","model_effect":0}

def read_runs(url, headers):
    with urlopen(Request(url,headers=headers),timeout=15) as res:
        raw=res.read(2_000_001)
        if len(raw)>2_000_000:raise ValueError("oversized")
    payload=json.loads(raw)
    if not isinstance(payload.get("workflow_runs"),list):raise ValueError("missing runs")
    return payload["workflow_runs"]

def collect_evidence(headers, reader=read_runs, clock=lambda:datetime.now(timezone.utc)):
    # A busy period of manual pushes can entirely crowd scheduled runs
    # out of the latest 50 results. Query the actual event separately.
    recent=reader(URL,headers)
    try:
        scheduled=reader(URL+"&event=schedule",headers)
        if any(not isinstance(r,dict) or r.get("event")!="schedule" for r in scheduled):
            raise ValueError("unexpected event")
    except (OSError,ValueError,TypeError,AttributeError):
        report=summarize({"workflow_runs":recent},clock())
        report["scheduled_query_status"]="unavailable"
        # Preserve positive evidence from the mixed sample but do not
        # infer a complete schedule history from a crowded sample.
        report["warning"]+=" Separate scheduled-event query unavailable."
        return report
    report=summarize({"workflow_runs":recent+scheduled},clock())
    report["scheduled_query_status"]="observed"
    report["warning"]+=" Includes a separate sample of up to 50 scheduled runs; not a cron delivery guarantee."
    return report

def publish(public, now, fetch=False):
    report={"schema":"v91-actions-evidence-v1","generated_at":now.isoformat(),"status":"not_checked","runs":[],"model_effect":0}
    if fetch:
        try:
            headers={"Accept":"application/vnd.github+json","User-Agent":"Stryktipslabbet"}
            token=os.getenv("V91_ACTIONS_TOKEN")
            if token:headers["Authorization"]="Bearer "+token
            report=collect_evidence(headers)
        except (OSError,ValueError,TypeError,AttributeError):
            report["status"]="unavailable"
    write_json(Path(public)/"v91"/"latest.json",report)

if __name__=="__main__":
    publish(Path(".site/data"),datetime.now(timezone.utc),fetch=True)
