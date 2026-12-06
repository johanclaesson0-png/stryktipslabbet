"""V55: attributed current-season result candidate, exact fixture corroboration."""
import csv,io,hashlib
from datetime import datetime,timezone,date,timedelta
from pathlib import Path
from urllib.request import Request,urlopen
from scripts.v46_v48_depth import team
from scripts.v35_quality import read,timestamp
from scripts.collect import write_json
URL="https://raw.githubusercontent.com/seanelvidge/England-football-results/main/League_Results.csv"
REFERENCE="https://github.com/seanelvidge/England-football-results"
CREDIT="English Football League Data, compiled and maintained by Sean Elvidge"
LICENSE="https://creativecommons.org/licenses/by/4.0/"
SCHEMA="v55-current-result-candidate-v1"

def parse(raw,now):
    y=now.year if now.month>=7 else now.year-1
    season=f"{y}/{y+1}";rows=[];seen=set()
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig"),newline=""))
    required={"Date","Season","HomeTeam","AwayTeam","Score","hGoal","aGoal","Division","Tier","Result","Expunged"}
    if not reader.fieldnames or not required.issubset(reader.fieldnames):raise ValueError("unexpected CSV")
    for r in reader:
        if r["Season"]!=season or r["Tier"] not in ("1","2") or r["Expunged"]!="0":continue
        d=date.fromisoformat(r["Date"])
        if d>=now.date():continue
        if d<date(y,7,1):raise ValueError("invalid season date")
        h,a=team(r["HomeTeam"]),team(r["AwayTeam"]);hg,ag=int(r["hGoal"]),int(r["aGoal"])
        league="en."+r["Tier"];k=(league,h,a)
        if not h or not a or h==a or k in seen or not 0<=hg<=30 or not 0<=ag<=30 or r["Score"]!=f"{hg}-{ag}" or r["Result"]!=("H" if hg>ag else "D" if hg==ag else "A"):raise ValueError("invalid or duplicate result")
        seen.add(k);rows.append({"league":league,"date":d.isoformat(),"home":h,"away":a,"score":[hg,ag]})
    if not rows:raise ValueError("empty current season")
    return {"schema":SCHEMA,"source":REFERENCE,"credit":CREDIT,"license":LICENSE,"fetched_at":now.isoformat(),
            "raw_sha256":hashlib.sha256(raw).hexdigest(),"rows":rows}

def refresh(data,now):
    folder=Path(data)/"v55";state=folder/"status.json";last=timestamp(read(state).get("attempted_at"))
    if last and now-last<timedelta(days=1):return
    write_json(state,{"attempted_at":now.isoformat(),"status":"started"})
    try:
        req=Request(URL,headers={"User-Agent":"Stryktipslabbet-V55 (noncommercial research)"})
        with urlopen(req,timeout=45) as res:
            if res.geturl()!=URL:raise ValueError("redirect")
            raw=res.read(32_000_001)
            if len(raw)>32_000_000:raise ValueError("oversized")
        completed=datetime.now(timezone.utc)
        d=parse(raw,completed)
        # Only current-season score facts, not raw database or rankings.
        write_json(folder/"candidate.json",d)
        write_json(state,{"attempted_at":now.isoformat(),"status":"ok","rows":len(d["rows"])})
        print("V55 candidate scores",len(d["rows"]),flush=True)
    except (OSError,ValueError,TypeError,KeyError,AttributeError) as e:
        write_json(state,{"attempted_at":now.isoformat(),"status":"failed","error":type(e).__name__+": "+str(e)[:120]})

def reconcile(data,obs,league,due,known,conflicts):
    d=read(Path(data)/"v55"/"candidate.json");t=timestamp(d.get("fetched_at"))
    status={"state":"missing_or_stale","overlap":0,"conflicts":0,"added":0}
    if d.get("schema")!=SCHEMA or d.get("source")!=REFERENCE or d.get("license")!=LICENSE or not t or t>obs or obs-t>timedelta(days=3):return status
    rs={}
    for m in d.get("rows",[]):
        if m["league"]!=league or m["date"]>=obs.date().isoformat():continue
        k=(m["date"],m["home"],m["away"])
        if k not in due:continue
        v=m["score"]
        if k in rs or len(v)!=2 or not all(type(x) is int and 0<=x<=30 for x in v):return {**status,"state":"invalid"}
        rs[k]=tuple(v)
    overlap=set(rs)&set(known)
    bad={k for k in overlap if rs[k]!=known[k]}
    status.update(state="held",overlap=len(overlap),conflicts=len(bad),matched=len(rs),
                  source=REFERENCE,credit=CREDIT,license=LICENSE,fetched_at=t.isoformat(),raw_sha256=d["raw_sha256"])
    # Do not silently overwrite a disputed score or treat sources as independent.
    if bad:
        conflicts.update(bad);return status
    if len(overlap-conflicts)<20:return status
    additions={k:v for k,v in rs.items() if k not in known and k not in conflicts}
    known.update(additions)
    status.update(state="research_reconciled",added=len(additions))
    return status

if __name__=="__main__":
    refresh(Path("data"),datetime.now(timezone.utc))
