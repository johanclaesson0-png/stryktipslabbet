"""V35.1: bounded current-coupon review for the experimental V33 view.
Only machine-validated archive claims; not independent original-source review.
No change to production probabilities, no raw provider response persisted.
"""
import argparse
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.error import HTTPError

from scripts.v25_history import read, instant
from scripts.v25_forecastrecord_api import Client, discover
from scripts.v25_forecastrecord import BASE, extract
from scripts.collect import write_json

SCHEMA = "v35-current-expert-review-v1"

def phase_for(close, now):
    remaining = close - now
    if timedelta(hours=18) <= remaining <= timedelta(hours=30):
        return "early"
    if timedelta(hours=2) <= remaining <= timedelta(hours=8):
        return "matchday"
    return None

def validate(base, snap, now):
    if not base or not snap or base["draw_number"] != snap["draw_number"]:
        raise ValueError("Coupon mismatch")
    close = instant(base["reg_close_time"])
    if (instant(snap["reg_close_time"]) != close or
        instant(base["observed_at_utc"]) != instant(snap["observed_at_utc"]) or
        base["source_snapshot_sha256"] != snap["sha256"] or
        not instant(base["observed_at_utc"]) <= now < close):
        raise ValueError("Snapshot mismatch or closed")
    if len(base["matches"]) != 13 or len(snap["matches"]) != 13:
        raise ValueError("Incomplete coupon")
    result = {}
    for a,b in zip(base["matches"],snap["matches"]):
        if any(a[k]!=b[k] for k in ("number","home","away")):
            raise ValueError("Fixture mismatch")
        start=instant(b["match_start"])
        if start<=now:
            raise ValueError("Fixture started")
        result[a["number"]] = start
    if set(result)!=set(range(1,14)):
        raise ValueError("Invalid positions")
    return close, result

def review(base, snap, client, clock):
    close, starts = validate(base, snap, clock())
    specs, missing = discover(client.get(BASE+"/football/matches/"),base)
    rows=[]; covered=[]; errors=[]
    for spec in specs:
        n=spec["number"]
        if clock()>=min(close,starts[n]):
            break
        try:
            doc=client.get(spec["url"])
            observed=clock()
            if instant(doc["event"]["starts_at"])!=starts[n]:
                raise ValueError("Exact kickoff mismatch")
            accepted,_=extract(doc,spec,base,None,observed)
            for row in accepted:
                row.update(draw_number=base["draw_number"],
                           kickoff=starts[n].isoformat(),
                           reg_close_time=close.isoformat(),
                           cutoff_status="prospective_review")
            rows.extend(accepted)
            covered.append(n)
        except HTTPError as exc:
            errors.append({"number":n,"reason":"HTTP "+str(exc.code)})
            if exc.code in (401,403,429):
                break
        except (ValueError,TypeError,KeyError,OSError,AttributeError):
            errors.append({"number":n,"reason":"unverified fixture or request"})
    return {"rows":rows,"covered_positions":covered,
            "missing_positions":[m["number"] for m in missing],
            "errors":errors,"requests":client.calls}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--outdir",default="data")
    args=parser.parse_args()
    data=Path(args.outdir)
    clock=lambda:datetime.now(timezone.utc)
    snap=read(data/"latest.json")
    if not snap:
        return
    n=snap["draw_number"]
    base=read(data/"analysis"/f"{n}.json")
    try:
        close,_=validate(base,snap,clock())
    except (ValueError,KeyError,TypeError):
        print("V35.1: no validated current coupon");return
    phase=phase_for(close,clock())
    if not phase:
        return
    path=data/"v35"/"experts"/f"{n}.json"
    old=read(path) or {}
    attempts=old.get("attempted_phases",[])
    if phase in attempts:
        return
    # Persist a marker before calling the provider to bound repeat attempts.
    state={"schema":SCHEMA,"draw_number":n,"reg_close_time":close.isoformat(),
           "attempted_phases":attempts+[phase],"status":"attempt_started",
           "rows":old.get("rows",[]),"covered_positions":old.get("covered_positions",[])}
    path.parent.mkdir(parents=True,exist_ok=True)
    write_json(path,state)
    try:
        result=review(base,snap,Client(14),clock)
        # Keep the older frozen review only if no fixture could be reviewed.
        # Successful new review replaces it, so removed claims do not linger.
        if result["covered_positions"]:
            state.update(result)
        else:
            state.update(errors=result["errors"],requests=result["requests"],
                         missing_positions=result["missing_positions"])
        state["status"]="reviewed" if result["covered_positions"] else "no_current_coverage"
        if result["errors"]:
            state["status"]="partial_or_failed"
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        state["status"]="provider_or_catalog_error"
    state["attempt_finished_at"]=clock().isoformat()
    write_json(path,state)
    print("V35.1",n,phase,state["status"],"claims",len(state["rows"]))

def select_review(data, base, legacy):
    """Use only the current draw, not the historical V31 review."""
    path=Path(data)/"v35"/"experts"/f'{base["draw_number"]}.json'
    doc=read(path)
    if (doc and doc.get("schema")==SCHEMA and
        doc.get("draw_number")==base["draw_number"] and
        doc.get("reg_close_time")==base["reg_close_time"] and
        doc.get("covered_positions") and isinstance(doc.get("rows"),list)):
        return doc
    return legacy

if __name__=="__main__":
    main()
