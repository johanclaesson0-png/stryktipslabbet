"""V37.1: direct CC0 English upstream results when JSON lags.
The TXT and JSON sources are not independent. Never infer missing scores.
"""
import re,json
from datetime import datetime,timezone,date
from pathlib import Path
from urllib.request import Request,urlopen
from scripts.collect import write_json
from scripts.v35_quality import read
from scripts.league_history import key_team, DATA_SCHEMA
BASE="https://raw.githubusercontent.com/openfootball/england/master/"
PATHS={"en.1":"1-premierleague.txt","en.2":"2-championship.txt"}
MONTHS={v:i+1 for i,v in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split())}
DATE=re.compile(r"^\s+(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\s+([A-Z][a-z]{2})\s+(\d{1,2})(?:\s+(\d{4}))?\s*$")
RESULT=re.compile(r"^\s+(?:\d{1,2}:\d{2}\s+)?(.+?)\s+v\s+(.+?)\s+(\d{1,2})-(\d{1,2})(?:\s+\(\d{1,2}-\d{1,2}\))?\s*$")

def parse_txt(text,year,league,now):
    heading="= English "+{"en.1":"Premier League","en.2":"Championship"}.get(league,"")+" "+f"{year}/{str(year+1)[-2:]}"
    if league not in PATHS or not text.splitlines() or text.splitlines()[0].strip()!=heading:
        raise ValueError("unexpected upstream heading")
    day=None;rows={};pairs=set()
    for line in text.splitlines():
        if line.startswith("▪"):day=None
        d=DATE.fullmatch(line)
        if d:
            month=MONTHS[d[1]];y=int(d[3]) if d[3] else year if month>=7 else year+1
            if y!=(year if month>=7 else year+1):raise ValueError("season mismatch")
            day=date(y,month,int(d[2]));continue
        m=RESULT.fullmatch(line)
        if not m:continue
        if day is None:raise ValueError("result without date")
        if day>=now.date():continue
        h,a=key_team(m[1].strip()),key_team(m[2].strip());hg,ag=int(m[3]),int(m[4])
        if not h or not a or h==a or hg>30 or ag>30:raise ValueError("invalid result")
        k=(day.isoformat(),h,a)
        if (h,a) in pairs:raise ValueError("duplicate season fixture")
        pairs.add((h,a));rows[k]={"date":k[0],"home":h,"away":a,"home_goals":hg,"away_goals":ag}
    if len(rows)<20:raise ValueError("too few results")
    return sorted(rows.values(),key=lambda m:(m["date"],m["home"],m["away"]))

def improvement(primary,candidate):
    if not primary:return False
    old={(m["date"],key_team(m["home"]),key_team(m["away"])):(m["home_goals"],m["away_goals"]) for m in primary}
    new={(m["date"],key_team(m["home"]),key_team(m["away"])):(m["home_goals"],m["away_goals"]) for m in candidate}
    # A strict superset with identical known results is an improvement even
    # if it fills gaps on older dates rather than advancing the latest date.
    # Reject repeated ordered fixtures, including normalized alias collisions.
    if len(old)!=len(primary) or len(new)!=len(candidate):return False
    if len({k[1:] for k in old})!=len(old) or len({k[1:] for k in new})!=len(new):return False
    return len(new)>len(old) and all(new.get(k)==v for k,v in old.items())

def refresh(data,now):
    year=now.year if now.month>=7 else now.year-1;season=f"{year}-{str(year+1)[-2:]}"
    for league,file in PATHS.items():
        dest=Path(data)/"form"/"leagues"/season/(league+".json")
        old=read(dest);state=Path(data)/"form"/"upstream"/season/(league+".json")
        if read(state).get("date")==now.date().isoformat():continue
        report={"date":now.date().isoformat(),"status":"not_improved"}
        try:
            url=BASE+season+"/"+file
            req=Request(url,headers={"User-Agent":"Stryktipslabbet/37.1 (+https://github.com/johanclaesson0-png/stryktipslabbet/issues)"})
            with urlopen(req,timeout=18) as res:
                if res.geturl()!=url:raise ValueError("redirect")
                raw=res.read(250001)
                if len(raw)>250000:raise ValueError("file too large")
            rows=parse_txt(raw.decode("utf-8"),year,league,now)
            report["candidate_matches"]=len(rows);report["latest"]=max(m["date"] for m in rows)
            prior=old.get("matches",[])
            report["primary_matches"]=len(prior) if isinstance(prior,list) else None
            report["primary_latest"]=max((m["date"] for m in prior),default=None) if isinstance(prior,list) else None
            if old.get("schema")==DATA_SCHEMA and old.get("league")==league and old.get("season")==season and improvement(prior,rows):
                write_json(dest,{**old,"source":"OpenFootball England upstream TXT · CC0 1.0",
                           "source_url":url,"fetched_at_utc":now.isoformat(),"matches":rows})
                report["status"]="updated"
                report["added_matches"]=len(rows)-len(prior)
        except (OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
            report.update(status="failed",error=type(exc).__name__)
        write_json(state,report)
        print("V37 upstream",league,json.dumps(report,ensure_ascii=False),flush=True)

if __name__=="__main__":
    refresh(Path("data"),datetime.now(timezone.utc))
