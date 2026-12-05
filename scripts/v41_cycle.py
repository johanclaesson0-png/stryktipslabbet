"""V41: cutoff-relative review cycle with explicit evidence and archive checks.
No model change, automatic betting, additional external data calls or secrets.
"""
from datetime import datetime, timezone, timedelta
from pathlib import Path
from scripts.v35_quality import read,timestamp
from scripts.collect import write_json

SCHEMA="v41-weekly-cycle-v1"
PHASES=("foundation","gap_review","preclose_review","final_review","last_check")
LABELS={"foundation":"Grundanalys","gap_review":"Komplettering av luckor",
        "preclose_review":"Fördjupad granskning","final_review":"Slutgranskning",
        "last_check":"Sista kontroll","settlement":"Inväntar verifierat facit",
        "learning":"Efterhandsuppföljning","unknown":"Ingen verifierad kupong"}
LIMITS={"foundation":120,"gap_review":120,"preclose_review":60,"final_review":60,"last_check":60}

def phase(close,now,settled=False):
    remaining=close-now
    if remaining<=timedelta(0):return "learning" if settled else "settlement"
    if remaining>timedelta(hours=72):return "foundation"
    if remaining>timedelta(hours=24):return "gap_review"
    if remaining>timedelta(hours=2):return "preclose_review"
    if remaining>timedelta(minutes=30):return "final_review"
    return "last_check"

def aligned(doc,snap,now,schema,obs_key="observed_at"):
    obs=timestamp(snap.get("observed_at_utc"));close=timestamp(snap.get("reg_close_time"))
    made=timestamp(doc.get("generated_at"))
    return (doc.get("schema")==schema and doc.get("draw_number")==snap.get("draw_number")
            and doc.get("source_snapshot_sha256")==snap.get("sha256")
            and timestamp(doc.get(obs_key))==obs and timestamp(doc.get("reg_close_time"))==close
            and obs is not None and made is not None and close is not None
            and obs<=made<=now and made<close and doc.get("mode")=="prospective")

def index(doc):
    rows=doc.get("matches",[])
    if not isinstance(rows,list) or len(rows)!=13 or any(not isinstance(m,dict) or type(m.get("number")) is not int for m in rows):
        return {}
    out={m["number"]:m for m in rows}
    return out if set(out)==set(range(1,14)) else {}

def checkpoint_valid(d,n,close,now):
    t=timestamp(d.get("generated_at"));obs=timestamp(d.get("observed_at"))
    return (d.get("schema")==SCHEMA and d.get("draw_number")==n and d.get("mode")=="prospective"
            and timestamp(d.get("reg_close_time"))==close and t is not None and obs is not None
            and obs<=t<=now and t<close and d.get("phase")==phase(close,t)
            and d.get("phase") in PHASES and len(d.get("matches",[]))==13
            and bool(d.get("source_snapshot_sha256")))

def build(snap,quality,review,health,learning,archives,now,settled=False):
    obs=timestamp(snap.get("observed_at_utc"));close=timestamp(snap.get("reg_close_time"));n=snap.get("draw_number")
    sx=index(snap)
    if type(n) is not int or n<=0 or not obs or not close or not obs<=now or not obs<close or not sx or not snap.get("sha256"):
        return {"schema":SCHEMA,"phase":"unknown","mode":"unavailable","generated_at":now.isoformat(),
                "matches":[],"status":"blocked","warning":"Ingen verifierad kupong. Ingen slutgranskning."}
    current=phase(close,now,settled)
    live=current in PHASES
    age=(now-obs).total_seconds()/60
    qx=index(quality) if aligned(quality,snap,now,"v36-v37-match-quality-v1") else {}
    rx=index(review) if aligned(review,snap,now,"v38-v39-review-v1") else {}
    result=[]
    for number,m in sorted(sx.items()):
        q=qx.get(number,{});r=rx.get(number,{})
        if (q.get("home",{}).get("team"),q.get("away",{}).get("team"))!=(m["home"],m["away"]):q={}
        if (r.get("home"),r.get("away"))!=(m["home"],m["away"]):r={}
        gaps=[]
        if not q:gaps.append("Tidsfryst V36-matchgranskning saknas")
        else:gaps.extend(q.get("issues",[]))
        if not r:gaps.append("Tidsfryst V38-granskning saknas")
        else:gaps.extend(r.get("gaps",[]))
        gaps=list(dict.fromkeys(gaps))
        # Never infer complete data from the absence of a text warning.
        complete=bool(q and r and q.get("state")=="complete" and not gaps
                      and len(r.get("roles",[]))==9)
        result.append({"number":number,"home":m["home"],"away":m["away"],
                       "gaps":gaps,"complete":complete})
    coverage=sum(m["complete"] for m in result)
    archived={}
    for d in archives:
        if checkpoint_valid(d,n,close,now):
            k=d["phase"]
            if k not in archived or timestamp(d["generated_at"])>timestamp(archived[k]["generated_at"]):archived[k]=d
    checkpoints=[]
    for i,k in enumerate(PHASES):
        d=archived.get(k)
        active=current==k
        past=not live or PHASES.index(current)>i
        checkpoints.append({"phase":k,"label":LABELS[k],"state":"recorded" if d else "active" if active else "missed" if past else "upcoming",
                            "recorded_at":d.get("generated_at") if d else None,
                            "recorded_status":d.get("status") if d else None})
    tasks=[]
    def task(code,label,state,detail):
        tasks.append({"code":code,"label":label,"state":state,"detail":detail})
    task("snapshot","Aktuell officiell kupong","ok" if live and age<=LIMITS[current] else "blocked" if live else "closed",
         f"Observation {obs.isoformat()}; ålder {int(age)} minuter.")
    health_ok=(health.get("schema")=="v35-data-quality-v1" and health.get("draw_number")==n
               and timestamp(health.get("observed_at"))==obs and timestamp(health.get("reg_close_time"))==close
               and timestamp(health.get("generated_at")) is not None and obs<=timestamp(health["generated_at"])<=now)
    task("modules","Modulgranskning V35","ok" if live and health_ok and all(row.get("state")=="ok" for row in health.get("rows",[])[:8]) and len(health.get("rows",[]))==11 else "incomplete" if live else "closed",
         "Källtid, filhash och innehåll kontrolleras; se V35.")
    task("quality","Lag- och källtäckning V36/V37","ok" if live and coverage==13 else "incomplete" if live else "closed",
         f"{coverage}/13 helt granskade matcher. Privata och rättighetsblockerade källor aktiveras inte automatiskt.")
    task("review","Skrällradar och kritisk granskning V38/V39","ok" if live and len(rx)==13 and all(len(m.get("roles",[]))==9 for m in rx.values()) else "incomplete" if live else "closed",
         "Regelbaserad granskning; lokal AI är frivillig, ej automatisk.")
    final=archived.get("final_review") or archived.get("last_check")
    task("freeze","Förhandsarkiv","recorded" if final else "due" if current in ("final_review","last_check") else "missing" if not live else "upcoming",
         "Rapporter före stopp sparas per fas; efterhandsdiagnoser får inte fylla luckorna.")
    learned=any(d.get("draw")==n for d in learning.get("rounds",[])) and learning.get("schema")=="v40-learning-v1"
    task("learning","Officiellt facit och V40","ok" if settled and learned else "incomplete" if settled else "waiting",
         "Historisk diagnos finns" if settled and learned else "Väntar på verifierat facit eller jämförbart arkivunderlag")
    status=("blocked" if age>LIMITS[current] or not health_ok or not qx or not rx
            else "reviewed_with_gaps" if coverage<13 or any(t["state"]!="ok" for t in tasks[:4]) else "reviewed") if live else "settled" if settled else "waiting_result"
    return {"schema":SCHEMA,"draw_number":n,"source_snapshot_sha256":snap["sha256"],
            "observed_at":obs.isoformat(),"reg_close_time":close.isoformat(),"generated_at":now.isoformat(),
            "phase":current,"phase_label":LABELS[current],"mode":"prospective" if live else "postclose",
            "status":status,"complete_matches":coverage,"matches":result,"tasks":tasks,"checkpoints":checkpoints,
            "model_effect":0,"warning":"Granskningsstatus, inte en garanti om prognoskvalitet. Inga automatiska spel eller sannolikhetsändringar."}

def publish(public_data,source_data,now,verified_draws):
    p=Path(public_data);source=Path(source_data)
    snap=read(p/"latest.json");n=snap.get("draw_number")
    archives=[read(f) for f in (source/"v41"/"archive"/str(n)).glob("*.json")] if type(n) is int else []
    report=build(snap,read(p/"v36"/"latest.json"),read(p/"v38"/"latest.json"),
                 read(p/"v35"/"latest.json"),read(p/"v40"/"latest.json"),archives,now,n in verified_draws)
    write_json(p/"v41"/"latest.json",report)
    return report

def freeze(public_data,source_data,now):
    d=read(Path(public_data)/"v41"/"latest.json")
    close=timestamp(d.get("reg_close_time"));n=d.get("draw_number")
    if type(n) is not int or not close or now>=close or not checkpoint_valid(d,n,close,now):
        return False
    # Keep one immutable first and one strictly newer latest per phase.
    folder=Path(source_data)/"v41"/"archive"/str(n)
    first=folder/(d["phase"]+"-first.json");latest=folder/(d["phase"]+"-latest.json")
    if not first.exists():write_json(first,d)
    old=timestamp(read(latest).get("generated_at"))
    if not old or timestamp(d["generated_at"])>old:write_json(latest,d)
    return True

def publication_problems(report,snap,now):
    """Independent heartbeat only: not an assertion of provider availability."""
    made=timestamp(report.get("generated_at"))
    obs=timestamp(snap.get("observed_at_utc"))
    close=timestamp(snap.get("reg_close_time"))
    problems=[]
    if (report.get("schema")!=SCHEMA or report.get("draw_number")!=snap.get("draw_number")
            or report.get("source_snapshot_sha256")!=snap.get("sha256") or not index(snap)
            or not made or not obs or not close or not obs<=made<=now or not obs<close):
        return ["Publicerad rapport saknas, är framtida eller matchar inte kupongen"]
    if now-made>timedelta(minutes=90):problems.append("Publicerat bygge äldre än 90 minuter")
    if now<close:
        current=phase(close,now)
        if now-obs>timedelta(minutes=LIMITS[current]):problems.append("Officiell oddsobservation för gammal")
        if report.get("mode")!="prospective":problems.append("Fel fas före spelstopp")
    elif report.get("mode")=="prospective" and now-close>timedelta(minutes=60):
        problems.append("Ingen uppdaterad status efter spelstopp")
    return problems

if __name__=="__main__":
    freeze(".site/data","data",datetime.now(timezone.utc))
