"""V108–112: operational view; separate cadence, source clocks, storage and actual run evidence."""
from datetime import datetime,timezone
from pathlib import Path
import os
from scripts.collect import write_json,collection_interval_minutes
from scripts.v35_quality import read,timestamp
from scripts.v106_collection_log import STATES,GAMES

# Storage paths are explicit; counts are not a license determination or secret scan.
STORAGE={
 "Svenska Spel":("raw/**/*.json","snapshots/**/*.json","raw_results/**/*.json","other_games/*/snapshots/**/*.json"),
 "OpenFootball / internationella resultat":("form/leagues/*/*.json","form/national_team_results.csv"),
 "Historiska odds / xG":("v46_v48/odds.json","v46_v48/xg.json","v46_v48/archive/**/*.json"),
 "Cup / alternativresultat":("v53/*.json","v55/*.json"),
 "API-Football / ForecastRecord":("player_feed/*.json","v35/experts/*.json"),
}

def cadence(snap,now):
    obs=timestamp(snap.get("observed_at_utc"));close=timestamp(snap.get("reg_close_time"))
    if not obs or not close or obs>now or obs>=close:return {"status":"unknown"}
    if now>=close:return {"status":"closed"}
    interval=collection_interval_minutes(close,now)
    age=(now-obs).total_seconds()/60
    quality_limit=120 if (close-now).total_seconds()>86400 else 60
    return {"status":"scheduled_pause" if age<interval else "collection_due",
            "age_minutes":round(age,1),"planned_interval_minutes":interval,
            "quality_limit_minutes":quality_limit,"quality_stale":age>quality_limit,
            "warning":"Intended cadence is not a successful run. Existing preclose quality gates unchanged."}

def logs(directory,now,run_id,attempt):
    out={}
    for game in sorted(GAMES):
        d=read(Path(directory)/f"{game}.json") if directory else {}
        start=timestamp(d.get("started_at"));end=timestamp(d.get("completed_at"))
        if not (run_id and attempt and d.get("schema")=="v106-collector-run-v1" and d.get("game")==game
                and d.get("run_id")==run_id and d.get("run_attempt")==attempt and d.get("status") in STATES
                and start and end and start<=end<=now):
            out[game]={"status":"not_reported"};continue
        counts=d.get("counts",{})
        out[game]={"status":d["status"],"started_at":start.isoformat(),"completed_at":end.isoformat(),
                   "counts":{k:v for k,v in counts.items() if k in ("saved","partial","throttled","rejected","listed","results_saved","results_unverified") and type(v) is int and v>=0} if isinstance(counts,dict) else {}}
    return out

def clocks(data,now):
    paths={"historical_odds":"v46_v48/odds.json","xg":"v46_v48/xg.json",
           "championship_schedule":"v46_v48/en.2-schedule.json","alternative_results":"v55/candidate.json"}
    rows=[]
    for name,p in paths.items():
        doc=read(data/p);t=timestamp(doc.get("fetched_at"))
        rows.append({"source":name,"recorded_fetch_time":t.isoformat() if t and t<=now else None,
                     "age_hours":round((now-t).total_seconds()/3600,1) if t and t<=now else None,
                     "clock_status":"recorded_not_independently_verified" if t and t<=now else "unknown"})
    return rows

def build(root,public,now,directory=None,run_id=None,attempt=None):
    root,public=Path(root),Path(public);data=root/"data"
    register=read(root/"docs/v92-source-register.json")
    receipt=read(public/"v103/latest.json");runs=read(public/"v91/latest.json")
    return {"schema":"v108-v112-operational-integrity-v1","generated_at":now.isoformat(),
            "run_id":run_id,"run_attempt":attempt,"collectors":logs(directory,now,run_id,attempt),
            "cadence":cadence(read(public/"latest.json"),now),"source_clocks":clocks(data,now),
            "storage":[{"source":name,"file_count":len({p for pattern in patterns for p in data.glob(pattern) if p.is_file()}),"rights_status":"review_required"} for name,patterns in STORAGE.items()],
            "source_register_present":bool(register.get("sources")),
            "archive_receipt_status":receipt.get("status","not_checked"),
            "actions_status":runs.get("status","not_checked"),
            "model_effect":0,"warning":"Selected storage paths only, no license or secret certification. Collection evidence is per run, not proof of all data availability."}

def publish(root,public,now,live=False):
    d=build(root,public,now,os.getenv("V106_LOG_DIR") if live else None,
            os.getenv("GITHUB_RUN_ID") if live else None,os.getenv("GITHUB_RUN_ATTEMPT") if live else None)
    write_json(Path(public)/"v112/latest.json",d)
    return d

if __name__=="__main__":
    publish(Path("."),Path(".site/data"),datetime.now(timezone.utc),live=True)
