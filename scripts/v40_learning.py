"""V39.1/V40: retrospective indicator audit and mistake register.
Replays historical market snapshots, not new forecasts. Never promotes a rule.
"""
from collections import defaultdict
import random
from pathlib import Path
from scripts.v19_evaluation import choose_report, archived_reports
from scripts.v38_v39_review import review, aligned, SIGNS
from scripts.collect import write_json
from scripts.analyze import correct_rows
from scripts.v35_quality import timestamp

SCHEMA="v40-learning-v1"
MIN_DRAWS=30
MIN_MATCHES=300

def pick_source(data,folder,base,now,time_keys):
    obs=timestamp(base["observed_at_utc"]);close=timestamp(base["reg_close_time"])
    valid=[]
    for d in archived_reports(data,folder,base["draw_number"]):
        try:
            if aligned(d,base,obs,close,now,time_keys):
                valid.append(d)
        except (ValueError,TypeError,KeyError,AttributeError):continue
    return min(valid,key=lambda d:timestamp(d["created_at_utc"])) if valid else {}

def audit_draw(base,official,insights,moves,now):
    # All source reports must match the selected pre-close market hash.
    # No current league cache, current AI text, or reconstructed team news.
    r=review(base,{},insights,moves,{},{},now)
    outcome=official["outcome"]
    seen=timestamp(official.get("observed_at_utc"));close=timestamp(base.get("reg_close_time"))
    if official.get("draw_number")!=base["draw_number"] or not seen or not close or not close<=seen<=now:
        raise ValueError("unverified result timing or identity")
    if len(outcome)!=13 or any(x not in SIGNS for x in outcome):raise ValueError("invalid result")
    by={m["number"]:m for m in r["matches"]}
    system=next(s for s in base["systems"] if s["key"]=="balanserad")
    choices=system["choices"]
    rows=[]
    for m in base["matches"]:
        n=m["number"];actual=outcome[n-1];rr=by[n];p=m["p"];j=SIGNS.index(actual)
        choice=choices[n-1]
        rows.append({"draw":base["draw_number"],"number":n,"home":m["home"],"away":m["away"],
                     "favorite":rr["favorite"],"actual":actual,"market_p":p,
                     "market_miss_probability":rr["market_miss_probability"],
                     "favorite_missed":rr["favorite"]!=actual,"actual_probability":p[j],
                     "selected":choice,"covered":actual in choice,"spike":len(choice)==1,
                     "flags":[f["code"] for f in rr["flags"]],"gaps":rr["gaps"],
                     "brier":sum((v-int(i==j))**2 for i,v in enumerate(p))})
    dist=correct_rows(choices,outcome)
    return {"draw":base["draw_number"],"observed_at":base["observed_at_utc"],
            "close":base["reg_close_time"],"source_snapshot_sha256":base["source_snapshot_sha256"],
            "result_observed_at":official["observed_at_utc"],"outcome":outcome,"rows":rows,
            "source_coverage":{"match_insights":bool(insights),"market_moves":bool(moves)},
            "balanced":{"cost":system["cost"],"max_correct":max(i for i,v in enumerate(dist) if v),
                        "paid":sum(dist[i]*official["payouts"][str(i)] for i in (10,11,12,13))}}

def summarize(rows,code=None):
    rows=[r for r in rows if r["favorite"]!="X"]
    if code is not None:rows=[r for r in rows if code in r["flags"]]
    n=len(rows);expected=sum(r["market_miss_probability"] for r in rows);miss=sum(r["favorite_missed"] for r in rows)
    draws=len({r["draw"] for r in rows})
    blocks=defaultdict(list)
    for r in rows:blocks[r["draw"]].append(float(r["favorite_missed"])-r["market_miss_probability"])
    ci=None
    if len(blocks)>=5:
        keys=sorted(blocks);rng=random.Random(40039);samples=[]
        for _ in range(1000):
            sample=[v for _ in keys for v in blocks[rng.choice(keys)]]
            samples.append(sum(sample)/len(sample))
        samples.sort();ci=[round(samples[25],5),round(samples[974],5)]
    return {"matches":n,"draws":draws,"misses":miss,"expected_misses":round(expected,5),
            "observed_miss_rate":miss/n if n else None,"market_expected_rate":expected/n if n else None,
            "excess_miss_rate":(miss-expected)/n if n else None,"draw_block_ci95":ci,
            "sample_status":"descriptive_only" if draws>=MIN_DRAWS and n>=MIN_MATCHES else "small_sample",
            "model_effect":0}

def build(data,now,verified_draws):
    # Fixed V19 rule: last real snapshot at least 30 minutes before cutoff.
    rounds=[];skipped=0
    for n in sorted(verified_draws):
        candidate=choose_report(Path(data),n,now)
        if not candidate:skipped+=1;continue
        _,base,official=candidate
        try:
            i=pick_source(Path(data),"match_insights",base,now,("source_observed_at_utc",))
            m=pick_source(Path(data),"market_moves",base,now,("observed_at_utc",))
            rounds.append(audit_draw(base,official,i,m,now))
        except (KeyError,TypeError,ValueError,AttributeError,StopIteration,ArithmeticError):skipped+=1
    rows=[m for d in rounds for m in d["rows"]]
    codes=sorted({f for m in rows for f in m["flags"]})
    flags={f:{**summarize(rows,f),"without_flag":summarize([m for m in rows if f not in m["flags"]])} for f in codes}
    failed=[m for m in rows if m["spike"] and not m["covered"]]
    succeeded=[m for m in rows if m["spike"] and m["covered"]]
    def group(x):
        return {"count":len(x),"with_indicators":sum(bool(m["flags"]) for m in x),
                "with_gaps":sum(bool(m["gaps"]) for m in x)}
    return {"schema":SCHEMA,"mode":"retrospective_exploratory","generated_at":now.isoformat(),
            "draws":len(rounds),"matches":len(rows),"skipped_draws":skipped,
            "source_coverage":{"match_insights_draws":sum(d["source_coverage"]["match_insights"] for d in rounds),
                               "market_moves_draws":sum(d["source_coverage"]["market_moves"] for d in rounds)},
            "baseline":summarize(rows),"indicators":flags,"failed_spikes":group(failed),"successful_spikes":group(succeeded),
            "rounds":rounds[-30:],"model_effect":0,
            "warning":"Efterhandsutforskning av regler valda efter 4982. Inte oberoende validering. Saknade källor är inte bevis för en risk. Inga automatiska modelländringar."}

def publish(data,public_data,now,verified_draws):
    d=build(data,now,verified_draws)
    write_json(Path(public_data)/"v40"/"latest.json",d)
    return d
