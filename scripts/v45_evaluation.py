"""V45: score only V44 frozen experimental forecasts, not hindsight replays."""
from pathlib import Path
from collections import defaultdict
import random
from scripts.v44_experiment import valid,VARIANTS
from scripts.v42_validation import binary,pair_metrics,compare_systems
from scripts.v19_evaluation import score
from scripts.publish import valid_result
from scripts.v35_quality import timestamp,read
from scripts.collect import write_json

SCHEMA="v45-prospective-evaluation-v1"

def match_snapshot(source,doc,now):
    n=doc.get("draw_number")
    if type(n) is not int:return None
    for p in (Path(source)/"snapshots"/str(n)).glob("*.json"):
        snap=read(p)
        if snap.get("sha256")==doc.get("source_snapshot_sha256") and timestamp(snap.get("observed_at_utc"))==timestamp(doc.get("observed_at")) and valid(doc,snap,now):
            return snap
    return None

def assess(doc,snap,official,now):
    if not valid(doc,snap,now):raise ValueError("invalid frozen report")
    n=doc["draw_number"];close=timestamp(doc["reg_close_time"])
    if not valid_result(official,{n:close},now) or official["draw_number"]!=n:raise ValueError("invalid official result")
    outcomes=official["outcome"]
    out={}
    for v in VARIANTS:
        rows=[];ps=[];qs=[]
        for m in doc["matches"]:
            y=outcomes[m["number"]-1];p=m["market_p"];q=m["predictions"][v]
            ps.append(p);qs.append(q)
            events={"draw":[binary(p,y,1),binary(q,y,1)]}
            fav=max(range(3),key=lambda j:p[j])
            if fav!=1:
                j=2 if fav==0 else 0
                events["opponent_win"]=[binary(p,y,j),binary(q,y,j)]
                if j==2:events["away_upset"]=events["opponent_win"]
            rows.append({"draw":n,"market":score(p,y),"candidate":score(q,y),"events":events,"changed":p!=q})
        out[v]={"rows":rows,"system":compare_systems(ps,qs,outcomes,official["payouts"])}
    return out

def interval(rows):
    by=defaultdict(list)
    for r in rows:by[r["draw"]].append(r["market"]["brier"]-r["candidate"]["brier"])
    keys=sorted(by)
    if len(keys)<5:return None
    rng=random.Random(45006)
    samples=[]
    for _ in range(1000):
        batch=[v for _ in keys for v in by[rng.choice(keys)]]
        samples.append(sum(batch)/len(batch))
    samples.sort()
    return [samples[25],samples[974]]

def build(source,now,verified_draws):
    source=Path(source);accepted=[];pending=0;rejected=0;seen=set()
    for path in sorted((source/"v44"/"archive").glob("*.json")):
        d=read(path);n=d.get("draw_number")
        if type(n) is not int or path.stem!=str(n) or n in seen:rejected+=1;continue
        snap=match_snapshot(source,d,now)
        if not snap:rejected+=1;continue
        if n not in verified_draws:pending+=1;continue
        try:report=assess(d,snap,read(source/"results"/f"{n}.json"),now)
        except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError):rejected+=1;continue
        seen.add(n);accepted.append({"draw":n,"generated_at":d["generated_at"],"variants":report})
    variants={}
    for v in VARIANTS:
        rows=[r for d in accepted for r in d["variants"][v]["rows"]]
        active=[r for r in rows if r["changed"]]
        systems=[d["variants"][v]["system"] for d in accepted]
        variants[v]={"metrics":pair_metrics(rows),"adjusted_only":pair_metrics(active),
                     "brier_gain_ci95":interval(rows),"adjusted_gain_ci95":interval(active),
                     "status":"insufficient_evidence" if len({r["draw"] for r in active})<30 or len(active)<300 else "manual_review_only",
                     "equal_cost_total":sum(s["cost"] for s in systems),
                     "market_paid":sum(s["market"]["paid"] for s in systems),
                     "candidate_paid":sum(s["candidate"]["paid"] for s in systems),
                     "changed_systems":sum(s["changed"] for s in systems)}
    return {"schema":SCHEMA,"generated_at":now.isoformat(),"settled_draws":len(accepted),"pending_draws":pending,
            "rejected_reports":rejected,"variants":variants,"model_effect":0,
            "warning":"Endast V44:s sparade förhandsrapporter. Lokal tidsstämpel och kontrollsumma är inte oberoende bevis på publiceringstid. Baslinje utan justering är ingen förbättring. Ingen automatisk modellaktivering."}

def publish(source,public_data,now,verified_draws):
    d=build(source,now,verified_draws)
    p=Path(public_data)
    write_json(p/"v45"/"latest.json",d)
    current=read(p/"latest.json")
    n=current.get("draw_number")
    frozen=read(Path(source)/"v44"/"archive"/f"{n}.json") if type(n) is int else {}
    archive=match_snapshot(source,frozen,now) if frozen else None
    status={"schema":"v44-archive-status-v1","draw_number":n,"generated_at":now.isoformat(),
            "status":"recorded" if archive else "awaiting_window" if not frozen else "unverified",
            "frozen_at":frozen.get("generated_at") if archive else None,
            "training_draws":len(frozen["training"]) if archive else None,
            "variant_status":frozen.get("status") if archive else None,"model_effect":0}
    close=timestamp(current.get("reg_close_time"))
    if not archive and not frozen and close and now>=close:status["status"]="closed_without_archive"
    write_json(p/"v44"/"latest.json",status)
    return d
