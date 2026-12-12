"""V178: attributed aggregate measurements of the existing public expert archive.
No individual choices, names, quotations or raw provider documents are stored.
No change to the legacy publication gate or prediction model.
"""
import argparse
from datetime import datetime,timezone,timedelta
from pathlib import Path
from urllib.error import HTTPError
from scripts.v35_expert_refresh import validate
from scripts.v25_forecastrecord_api import Client,discover,ENGLAND_CATALOG
from scripts.v25_forecastrecord import BASE,URL,extract
from scripts.v25_history import read,instant
from scripts.collect import write_json

SCHEMA="v178-expert-measurement-v1"
SOURCE="https://forecastrecord.com/api/"
MONTHLY_RESERVED_LIMIT=840
PER_ATTEMPT=14

def phase_for(close,now):
    minutes=(close-now).total_seconds()/60
    if not 5<=minutes<=30*60:return None
    if minutes>18*60:return "early"
    if minutes>10*60:return "eve"
    if minutes>5*60:return "morning"
    if minutes>2*60:return "midday"
    return "late"

def summarize_fixture(rows,spec,at):
    # The existing strict extractor already deduplicates identity and rejects
    # after-cutoff, conflicting, corrected and withdrawn records.
    ids=set();counts={"1":0,"X":0,"2":0};groups=set();human=0
    for row in rows:
        identity=row["external_id"]
        if identity in ids or row["sign"] not in counts:raise ValueError("ambiguous claim")
        ids.add(identity);counts[row["sign"]]+=1
        groups.add(row["publisher"].strip().casefold())
        human+=row["kind"]=="human"
    if not URL.fullmatch(spec["url"]):raise ValueError("source URL")
    return {"number":spec["number"],"source_url":spec["url"],"checked_at":at.isoformat(),
            "observations":len(ids),"human_observations":human,"publisher_groups":len(groups),
            "counts":counts}

def collect(base,snap,client,clock):
    close,starts=validate(base,snap,clock())
    catalog=client.get(BASE+ENGLAND_CATALOG)
    at=clock()
    stamp=instant(catalog["data_date"])
    if stamp>at or at-stamp>timedelta(days=2):raise ValueError("stale regional catalog")
    specs,missing=discover(catalog,base,ENGLAND_CATALOG)
    observations=[];errors=[];blocked=False
    for spec in specs:
        n=spec["number"]
        if clock()>=min(close,starts[n]):break
        try:
            doc=client.get(spec["url"]);at=clock()
            if instant(doc["event"]["starts_at"])!=starts[n]:raise ValueError("kickoff")
            stamp=instant(doc["data_date"])
            if stamp>at or at-stamp>timedelta(days=2):raise ValueError("stale event export")
            rows,_=extract(doc,spec,base,None,at)
            observations.append(summarize_fixture(rows,spec,at))
        except HTTPError as exc:
            errors.append({"number":n,"reason":"HTTP "+str(exc.code)})
            if exc.code in (401,403,429):
                blocked=True;break
        except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):
            errors.append({"number":n,"reason":"unverified fixture or request"})
    return observations,errors,[m["number"] for m in missing],blocked

def month_reserved(folder,now):
    count=0
    for p in folder.glob("*.json"):
        doc=read(p) or {}
        if doc.get("schema")!=SCHEMA:continue
        for a in doc.get("attempts",[]):
            ts=instant(a["started_at"])
            if (ts.year,ts.month)==(now.year,now.month):count+=PER_ATTEMPT
    return count

def due(old,phase,now):
    attempts=old.get("attempts",[])
    if attempts:
        last=attempts[-1]
        if last.get("status") in ("access_blocked","catalog_retired"):return False
        if now-instant(last["started_at"])<timedelta(minutes=60):return False
    current=[a for a in attempts if a["phase"]==phase]
    if not current:return True
    # One extra attempt after an hour only when previous coverage was not full.
    return len(current)<2 and (current[-1].get("status")!="reviewed_all" or current[-1].get("positive_positions",0)<13 or current[-1].get("observations",0)<200)

def run(data,clock=lambda:datetime.now(timezone.utc),client_factory=lambda:Client(PER_ATTEMPT)):
    now=clock()
    snap=read(data/"latest.json")
    if not snap:return None
    n=snap["draw_number"];base=read(data/"analysis"/f"{n}.json")
    try:close,_=validate(base,snap,now)
    except (ValueError,KeyError,TypeError,AttributeError):return None
    phase=phase_for(close,now)
    if not phase:return None
    folder=data/"v178"/"experts";path=folder/f"{n}.json";old=read(path) or {}
    if old and (old.get("schema")!=SCHEMA or old.get("draw_number")!=n or instant(old["reg_close_time"])!=close):raise ValueError("prior mismatch")
    previous=old.get("attempts",[])
    # One migration attempt only for the retired global catalog (HTTP 410),
    # never on auth/forbidden/quota refusal, never re-request the retired URL.
    migrated=bool(previous and not previous[-1].get("catalog") and old.get("errors")==[{"reason":"HTTP 410"}])
    if (not migrated and not due(old,phase,now)) or month_reserved(folder,now)+PER_ATTEMPT>MONTHLY_RESERVED_LIMIT:return None
    attempts=list(old.get("attempts",[]));attempt={"phase":phase,"started_at":now.isoformat(),"status":"attempt_started","requests_reserved":PER_ATTEMPT,"catalog":BASE+ENGLAND_CATALOG}
    attempts.append(attempt)
    state={"schema":SCHEMA,"draw_number":n,"reg_close_time":close.isoformat(),"source":"Forecast Record",
           "source_terms":SOURCE,"attempts":attempts,"latest_attempt_at":now.isoformat(),
           "status":"attempt_started","matches":old.get("matches",[]),"last_success_at":old.get("last_success_at"),
           "model_effect":0,"warning":"Aggregate archived 1X2 claims; not independent original-source review. No individual material or quotes. Not a forecast."}
    write_json(path,state)
    client=client_factory()
    try:
        rows,errors,missing,blocked=collect(base,snap,client,clock)
        # Keep older observations for failed positions, with their original clocks.
        # Successful empty pages replace old counts rather than inventing support.
        merged={r["number"]:r for r in state["matches"]}
        merged.update({r["number"]:r for r in rows})
        state["matches"]=[merged[k] for k in sorted(merged)]
        if rows:state["last_success_at"]=max(r["checked_at"] for r in rows)
        state.update(errors=errors,missing_positions=missing,
                     status="access_blocked" if blocked else "reviewed_all" if len(rows)==13 else "partial" if rows else "no_current_coverage")
    except HTTPError as exc:
        state["status"]="access_blocked" if exc.code in (401,403,429) else "catalog_retired" if exc.code==410 else "provider_error"
        state["errors"]=[{"reason":"HTTP "+str(exc.code)}]
    except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):
        state["status"]="provider_error"
        state["errors"]=[{"reason":"unverified catalog or request"}]
    attempt.update(status=state["status"],completed_at=clock().isoformat(),requests=client.calls,
                   positive_positions=sum(r["observations"]>0 for r in state["matches"]),
                   observations=sum(r["observations"] for r in state["matches"]))
    state["latest_attempt_finished_at"]=attempt["completed_at"]
    write_json(path,state)
    return state

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--outdir",default="data");args=parser.parse_args()
    state=run(Path(args.outdir))
    if state:
        rows=state["matches"];print("V178",state["draw_number"],state["status"],"measured positions",len(rows),"observations",sum(r["observations"] for r in rows),"requests",state["attempts"][-1]["requests"])
    else:print("V178: no due eligible aggregate check")
if __name__=="__main__":main()
