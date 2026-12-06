"""V106: bounded per-run collection telemetry; only fixed states, no raw errors or secrets."""
from datetime import datetime,timezone
from pathlib import Path
import json,os

STATES={"saved","saved_without_complete_odds","throttled","no_open_draw","rejected","fetch_error","error","mixed","not_reported"}
GAMES={"stryktipset","europatipset","topptipset"}

def record(game,started,state,**counts):
    directory=os.getenv("V106_LOG_DIR")
    if not directory or game not in GAMES or state not in STATES:return
    try:
        p=Path(directory)/f"{game}.json";p.parent.mkdir(parents=True,exist_ok=True)
        d={"schema":"v106-collector-run-v1","game":game,"run_id":os.getenv("GITHUB_RUN_ID"),
           "run_attempt":os.getenv("GITHUB_RUN_ATTEMPT"),"started_at":started.isoformat(),
           "completed_at":datetime.now(timezone.utc).isoformat(),"status":state,
           "counts":{k:v for k,v in counts.items() if k in ("saved","partial","throttled","rejected","listed","results_saved","results_unverified") and type(v) is int and v>=0}}
        p.write_text(json.dumps(d,ensure_ascii=False)+"\n",encoding="utf-8")
    except OSError:
        print("V106 telemetry write unavailable")
