"""V161–162: bounded recovery gate, reading only our own public Pages reports.

The existing V41 heartbeat is the trigger, not a new polling loop.
No API keys, betting actions, new providers, or changes to collection cadence.
"""
import json
import os
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.request import Request, urlopen
from scripts.collect import should_collect
from scripts.publish import valid_snapshot
from scripts.v35_quality import timestamp
from scripts.v41_cycle import publication_problems

BASE="https://johanclaesson0-png.github.io/stryktipslabbet/data/"

def eligible(event,repo,now):
    if not isinstance(event,dict) or not isinstance(repo,str) or not repo:return False
    r=event.get("workflow_run")
    if not isinstance(r,dict):return False
    head=r.get("head_repository")
    started=timestamp(r.get("run_started_at"))
    updated=timestamp(r.get("updated_at"))
    return (r.get("name")=="V41 – oberoende driftkontroll" and r.get("event")=="schedule"
            and r.get("conclusion")=="failure" and r.get("head_branch")=="main"
            and isinstance(head,dict) and head.get("full_name")==repo
            and type(r.get("run_attempt")) is int and r["run_attempt"]==1
            and started is not None and updated is not None and started<=updated<=now
            and now-updated<=timedelta(minutes=90))

def decision(snap,report,now):
    if not valid_snapshot(snap,now) or not isinstance(snap.get("sha256"),str) or not snap["sha256"]:
        return False,"invalid_snapshot"
    close=timestamp(snap["reg_close_time"])
    if close<=now:return False,"round_closed"
    # A trusted failed scheduled heartbeat may repair a missing or invalid
    # publication report if an independently validated open snapshot is due.
    # Never use an unavailable report to bypass the existing source throttle.
    if not isinstance(report,dict):
        return (True,"scheduled_observation_due_report_unavailable") if should_collect(snap,now) else (False,"report_unavailable")
    problems=publication_problems(report,snap,now)
    if not problems:return False,"already_healthy"
    if should_collect(snap,now):return True,"scheduled_observation_due"
    made=timestamp(report.get("generated_at"))
    if not made or made>now:return False,"report_clock_unknown"
    if now-made>timedelta(minutes=90):return True,"publication_overdue"
    return False,"existing_cadence_not_due"

def fetch(path):
    if path not in ("latest.json","v41/latest.json"):raise ValueError("unexpected path")
    url=BASE+path+"?recovery="+str(time.time_ns())
    req=Request(url,headers={"Cache-Control":"no-cache","User-Agent":"Stryktipslabbet-V161-recovery"})
    with urlopen(req,timeout=15) as res:
        if res.geturl()!=url:raise ValueError("redirect")
        raw=res.read(2_000_001)
        if len(raw)>2_000_000:raise ValueError("oversized")
        data=json.loads(raw)
        if not isinstance(data,dict):raise ValueError("invalid report")
        return data

def run(event,repo,now,reader=fetch):
    if not eligible(event,repo,now):return False,"ineligible_heartbeat"
    try:
        snap=reader("latest.json")
        try:report=reader("v41/latest.json")
        except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):report=None
        return decision(snap,report,now)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):
        return False,"public_evidence_unavailable"

if __name__=="__main__":
    now=datetime.now(timezone.utc)
    try:
        event=json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
        allowed,reason=run(event,os.environ.get("GITHUB_REPOSITORY"),now)
    except (OSError,ValueError,KeyError):
        allowed,reason=False,"event_unavailable"
    print("V161 recovery:",reason,"run",allowed,flush=True)
    with open(os.environ["GITHUB_OUTPUT"],"a",encoding="utf-8") as f:
        f.write("run="+str(allowed).lower()+"\n")
        f.write("reason="+reason+"\n")
