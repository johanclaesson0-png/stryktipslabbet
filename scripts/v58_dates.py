"""V58: corroborated date reconciliation, preserving original schedule."""
from datetime import date,timedelta
from pathlib import Path
from scripts.v35_quality import read,timestamp
from scripts.v46_v48_depth import team
from scripts.v37_alternative import cache_path,SCHEMA as ALT_SCHEMA
from scripts.v55_results import SCHEMA as CAND_SCHEMA,REFERENCE,LICENSE

def correct_dates(data,obs,season,league,fixtures,primary,official):
    if league!="en.1":return fixtures,[]
    alt=read(cache_path(data,season,league));cand=read(Path(data)/"v55"/"candidate.json")
    at=timestamp(alt.get("fetched_at_utc"));ac=timestamp(alt.get("checked_at_utc"));ct=timestamp(cand.get("fetched_at"))
    if (alt.get("schema")!=ALT_SCHEMA or alt.get("league")!=league or alt.get("season")!=season or alt.get("source")!="OpenLigaDB"
        or cand.get("schema")!=CAND_SCHEMA or cand.get("source")!=REFERENCE or cand.get("license")!=LICENSE
        or not at or not ac or not ct or not at<=ac<=obs or not ct<=obs or obs-ac>timedelta(days=2) or obs-ct>timedelta(days=3)):
        return fixtures,[]
    def pair(m):return team(m["home"]),team(m["away"])
    af=alt.get("fixtures",[])
    if len(af)!=380 or len(fixtures)!=380 or len({pair(f) for f in af})!=380 or {pair(f) for f in af}!={pair(f) for f in fixtures}:return fixtures,[]
    af={pair(f):f for f in af}
    def unique(rows):
        out={};duplicates=set()
        for m in rows:
            k=pair(m)
            if k in out:duplicates.add(k)
            out[k]=m
        return {k:v for k,v in out.items() if k not in duplicates}
    ar=unique(alt.get("matches",[]));cr=unique(m for m in cand.get("rows",[]) if m["league"]==league)
    prior={}
    for m in [*primary,*official]:
        score=[m["home_goals"],m["away_goals"]] if "home_goals" in m and "away_goals" in m else m.get("score")
        # An invalid previously stored score also blocks a correction.
        prior.setdefault(pair(m),[]).append((m["date"],tuple(score) if isinstance(score,(list,tuple)) else None))
    out=[];audit=[]
    for f in fixtures:
        k=pair(f);a=ar.get(k);c=cr.get(k);z=af[k]
        if f.get("score") is not None or not a or not c or not z.get("finished") or a.get("match_id")!=z.get("match_id") or not a["date"]==c["date"]==z["date"] or a["date"]==f["date"]:
            out.append(f);continue
        score=[a["home_goals"],a["away_goals"]]
        old=date.fromisoformat(f["date"]);new=date.fromisoformat(a["date"]);kick=timestamp(a.get("kickoff_utc"))
        if any(d!=new.isoformat() or s!=tuple(score) for d,s in prior.get(k,[])) or score!=c["score"] or not all(type(v) is int and 0<=v<=30 for v in score) or not kick or kick.date()!=new or not new<obs.date() or not old<obs.date() or abs((new-old).days)>3:
            out.append(f);continue
        # Both independently stored feeds agree; upstream independence is not established.
        out.append({**f,"date":new.isoformat()})
        audit.append({"home":k[0],"away":k[1],"scheduled_date":old.isoformat(),"corroborated_date":new.isoformat(),
                      "score":score,"openligadb_id":a["match_id"],"openligadb_checked":ac.isoformat(),
                      "candidate_fetched":ct.isoformat(),"candidate_hash":cand.get("raw_sha256"),
                      "sources":[alt.get("source_url"),REFERENCE]})
    return out,audit
