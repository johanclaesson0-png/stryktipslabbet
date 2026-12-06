"""V44: freeze experimental probabilities from an actual pre-close run."""
from datetime import datetime,timezone,timedelta
from pathlib import Path
from hashlib import sha256
import json,math
from scripts.v42_validation import features,fit,predict,category,MIN_TRAIN_DRAWS,RULES as V42_RULES,DESIGN_END
from scripts.v43_inventory import settled_records
from scripts.v19_evaluation import valid_p
from scripts.analyze import create_analysis
from scripts.publish import valid_snapshot
from scripts.v35_quality import timestamp,read
from scripts.collect import write_json

SCHEMA="v44-experiment-v1"
RULES="v44-first-30-to-120m-v1"
VARIANTS=("indicators","form")
def digest(doc):
    return sha256(json.dumps(doc,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()).hexdigest()

def make(snap,insights,moves,previous,now):
    if not valid_snapshot(snap,now):raise ValueError("invalid source")
    obs=timestamp(snap["observed_at_utc"]);close=timestamp(snap["reg_close_time"]);n=snap["draw_number"]
    if n<=DESIGN_END or not timedelta(minutes=30)<=close-now<=timedelta(hours=2) or not obs<=now or now-obs>timedelta(minutes=60):
        raise ValueError("outside fixed window or stale")
    base=create_analysis(snap)
    prior=[d for d in previous if d["draw"]!=n and timestamp(d["observed"])<obs and timestamp(d["close"])<=timestamp(d["result_seen"])<obs]
    if len({d["draw"] for d in prior})!=len(prior):raise ValueError("duplicate training draw")
    prior.sort(key=lambda d:d["draw"])
    weights={v:fit(prior,v) if len(prior)>=MIN_TRAIN_DRAWS else {} for v in VARIANTS}
    rows=[]
    for f,m in zip(features(base,insights,moves,now),base["matches"]):
        if f["number"]!=m["number"]:raise ValueError("position mismatch")
        rows.append({"number":m["number"],"home":m["home"],"away":m["away"],"market_p":m["p"],
                     "categories":{v:category(f,v) for v in VARIANTS},
                     "predictions":{v:predict(m["p"],weights[v].get(category(f,v))) for v in VARIANTS}})
    doc={"schema":SCHEMA,"rules":RULES,"model_rules":V42_RULES,"mode":"prospective",
         "draw_number":n,"observed_at":obs.isoformat(),"reg_close_time":close.isoformat(),
         "generated_at":now.isoformat(),"source_snapshot_sha256":snap["sha256"],
         "training":[{"draw":d["draw"],"result_seen":d["result_seen"],"record_sha256":digest(d)} for d in prior],
         "weights":weights,"matches":rows,"model_effect":0,
         "status":"experimental" if any(r["predictions"][v]!=r["market_p"] for r in rows for v in VARIANTS) else "baseline_only",
         "warning":"Experiment; inte ordinarie tipsmodell. Första verifierade körning inom 30–120 min före stopp."}
    return {**doc,"report_sha256":digest(doc)}

def valid(doc,snap,now):
    try:
        if doc.get("schema")!=SCHEMA or doc.get("rules")!=RULES or doc.get("model_rules")!=V42_RULES or doc.get("mode")!="prospective":return False
        if digest({k:v for k,v in doc.items() if k!="report_sha256"})!=doc.get("report_sha256"):return False
        if not valid_snapshot(snap,now):return False
        obs=timestamp(doc["observed_at"]);close=timestamp(doc["reg_close_time"]);made=timestamp(doc["generated_at"])
        if not obs<=made<=now or not timedelta(minutes=30)<=close-made<=timedelta(hours=2) or made-obs>timedelta(minutes=60):return False
        if doc["draw_number"]!=snap["draw_number"] or doc["draw_number"]<=DESIGN_END or doc["source_snapshot_sha256"]!=snap["sha256"] or obs!=timestamp(snap["observed_at_utc"]) or close!=timestamp(snap["reg_close_time"]):return False
        tr=doc["training"]
        if len({t["draw"] for t in tr})!=len(tr) or any(t["draw"]==doc["draw_number"] or not timestamp(t["result_seen"])<obs for t in tr):return False
        if set(doc["weights"])!=set(VARIANTS) or (len(tr)<MIN_TRAIN_DRAWS and any(doc["weights"].values())):return False
        for w in doc["weights"].values():
            if any(len(d)!=3 or any(not math.isfinite(x) or abs(x)>.050000001 for x in d) for d in w.values()):return False
        base=create_analysis(snap)
        if len(doc["matches"])!=13:return False
        for r,m in zip(doc["matches"],base["matches"]):
            if any(r[k]!=m[k] for k in ("number","home","away")) or r["market_p"]!=m["p"]:return False
            if set(r["predictions"])!=set(VARIANTS) or set(r["categories"])!=set(VARIANTS):return False
            for v in VARIANTS:
                q=r["predictions"][v]
                if not valid_p(q) or q!=predict(m["p"],doc["weights"][v].get(r["categories"][v])):return False
        return doc["model_effect"]==0
    except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError):return False

def freeze(public_data,source_data,now,verified_draws=None,clock=None):
    p=Path(public_data);source=Path(source_data)
    snap=read(p/"latest.json")
    n=snap.get("draw_number");close=timestamp(snap.get("reg_close_time"));obs=timestamp(snap.get("observed_at_utc"))
    if type(n) is not int or not close or not obs or not timedelta(minutes=30)<=close-now<=timedelta(hours=2):return False
    target=source/"v44"/"archive"/f"{n}.json"
    if target.exists():return False
    # Result availability is checked as of the source observation, not build time.
    draws=verified_draws if verified_draws is not None else {int(f.stem) for f in (source/"results").glob("*.json") if f.stem.isdigit()}
    previous=settled_records(source,obs,draws)
    try:
        doc=make(snap,read(p/"match_insights"/f"{n}.json"),read(p/"market_moves"/f"{n}.json"),previous,now)
        completed=clock() if clock is not None else now
        # No writes if the job ran beyond the predeclared window.
        if completed<now or close-completed<timedelta(minutes=30) or not valid(doc,snap,completed):return False
    except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError):return False
    write_json(target,doc)
    return True

if __name__=="__main__":
    # Freeze in the actual scheduled job, never in historical page replay.
    freeze(".site/data","data",datetime.now(timezone.utc),clock=lambda:datetime.now(timezone.utc))
