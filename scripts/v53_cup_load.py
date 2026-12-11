"""V53: explicit, bounded discovery of cup results in OpenLigaDB (ODbL).
An observed cup match is a positive observation, never evidence of complete workload.
"""
from datetime import datetime,timezone,timedelta
from pathlib import Path
import re
from scripts.v37_alternative import get,valid_shortcut
from scripts.v46_v48_depth import team
from scripts.v35_quality import timestamp,read
from scripts.collect import write_json

SCHEMA="v53-cup-results-v1"
SOURCE="https://www.openligadb.de"
LICENSE="https://opendatacommons.org/licenses/odbl/1-0/"
COMPETITIONS={
    "fa_cup":{"fa cup","english fa cup","england fa cup"},
    "efl_cup":{"efl cup","english league cup","carabao cup","football league cup"},
    "ucl":{"uefa champions league","champions league"},
    "uel":{"uefa europa league","europa league"},
    "uecl":{"uefa conference league","uefa europa conference league","conference league"}}

# Explicitly reviewed duplicate in the provider's 2026 season catalogue.
# The primary entry (4946, ucl) has quality index 100; ucl2026 (5997) has 0.
# Do not generalize this exception to other seasons, unknown IDs or extra entries.
REVIEWED_DUPLICATES={(2026,"ucl"):{"ucl":4946,"ucl2026":5997}}
REVIEWED_PRIMARY={(2026,"ucl"):"ucl"}

def catalog_name(value,year):
    if not isinstance(value,str):return ""
    name=" ".join(value.strip().casefold().split())
    # Remove only a suffix describing the exact requested season.
    suffixes=(f" {year}/{year+1}",f" {year}/{str(year+1)[-2:]}",f" {year}-{year+1}",f" {year}-{str(year+1)[-2:]}")
    for suffix in suffixes:
        if name.endswith(suffix):return name[:-len(suffix)]
    return name

def discover(catalog,year):
    if not isinstance(catalog,list):raise ValueError("invalid catalog")
    out={}
    for code,names in COMPETITIONS.items():
        matches=[m for m in catalog if isinstance(m,dict) and catalog_name(m.get("leagueName"),year) in names
                 and str(m.get("leagueSeason"))==str(year) and valid_shortcut(m.get("leagueShortcut"))]
        out[code]=matches[0]["leagueShortcut"] if len(matches)==1 else None
        reviewed=REVIEWED_DUPLICATES.get((year,code))
        if reviewed and len(matches)==len(reviewed) and {m["leagueShortcut"]:str(m.get("leagueId")) for m in matches}=={k:str(v) for k,v in reviewed.items()}:
            out[code]=REVIEWED_PRIMARY[(year,code)]
    # A provider shortcut cannot represent multiple competitions.
    for code,short in list(out.items()):
        if short and list(out.values()).count(short)>1:out[code]=None
    return out

def parse(doc,code,shortcut,year,now):
    if code not in COMPETITIONS or not valid_shortcut(shortcut) or not isinstance(doc,list) or not doc or len(doc)>2000:
        raise ValueError("invalid cup fixture list")
    ids=set();names={};teams={};rows=[];fixtures=0
    for m in doc:
        mid=m["matchID"];h,a=m["team1"],m["team2"]
        hi,ai=h["teamId"],a["teamId"];hn,an=team(h["teamName"]),team(a["teamName"])
        raw=str(m["matchDateTimeUTC"])
        dt=timestamp(raw if raw.endswith(("Z","+00:00")) else raw+"+00:00")
        if (type(mid) is not int or mid<=0 or mid in ids or not dt or
            not datetime(year,7,1,tzinfo=timezone.utc)<=dt<datetime(year+1,7,1,tzinfo=timezone.utc) or
            m.get("leagueShortcut")!=shortcut or type(hi) is not int or type(ai) is not int or
            hi==ai or not hn or not an or hn==an):raise ValueError("invalid cup identity")
        for tid,name in ((hi,hn),(ai,an)):
            if (tid in teams and teams[tid]!=name) or (name in names and names[name]!=tid):raise ValueError("ambiguous club identity")
            teams[tid]=name;names[name]=tid
        ids.add(mid);fixtures+=1
        if not m.get("matchIsFinished") is True or dt>=now:continue
        finals=[x for x in m.get("matchResults",[]) if x.get("resultTypeID")==2]
        if len(finals)!=1:continue
        hg,ag=finals[0].get("pointsTeam1"),finals[0].get("pointsTeam2")
        if type(hg) is not int or type(ag) is not int or not 0<=hg<=30 or not 0<=ag<=30:continue
        rows.append({"id":mid,"home_id":hi,"away_id":ai,"home":hn,"away":an,"date":dt.date().isoformat(),
                     "scheduled_kickoff":dt.isoformat(),"competition":code})
    return {"schema":SCHEMA,"source":SOURCE,"license":"ODbL-1.0","license_url":LICENSE,
            "source_url":f"https://api.openligadb.de/getmatchdata/{shortcut}/{year}","competition":code,
            "season":year,"fetched_at":now.isoformat(),"fixture_count":fixtures,"rows":rows}

def refresh(data,now):
    folder=Path(data)/"v53";state=folder/"status.json"
    old=read(state);last=timestamp(old.get("attempted_at"))
    if last and now-last<timedelta(days=1):return
    year=now.year if now.month>=7 else now.year-1
    write_json(state,{"attempted_at":now.isoformat(),"status":"started","competitions":{}})
    reports={}
    try:shortcuts=discover(get(f"/getavailableleagues/{year}"),year)
    except (OSError,ValueError,TypeError,KeyError,AttributeError) as e:
        write_json(state,{"attempted_at":now.isoformat(),"status":"failed","error":type(e).__name__,"competitions":{}})
        return
    for code,short in shortcuts.items():
        if not short:reports[code]={"status":"not_uniquely_listed"};continue
        try:
            payload=get(f"/getmatchdata/{short}/{year}")
            completed=max(now,datetime.now(timezone.utc))
            d=parse(payload,code,short,year,completed)
            write_json(folder/(code+".json"),d)
            reports[code]={"status":"ok","rows":len(d["rows"]),"fixture_count":d["fixture_count"]}
        except (OSError,ValueError,TypeError,KeyError,AttributeError) as e:
            reports[code]={"status":"failed","error":type(e).__name__}
    write_json(state,{"attempted_at":now.isoformat(),"status":"checked","competitions":reports})
    print("V53 cup source status",reports,flush=True)

def observations(data,now):
    folder=Path(data)/"v53";year=now.year if now.month>=7 else now.year-1
    rows=[];coverage={}
    for code in COMPETITIONS:
        d=read(folder/(code+".json"));t=timestamp(d.get("fetched_at"))
        if d.get("schema")!=SCHEMA or d.get("competition")!=code or d.get("season")!=year or d.get("source")!=SOURCE or not t or t>now or now-t>timedelta(days=3):
            coverage[code]={"status":"unavailable_or_stale","rows":0};continue
        rs=[r for r in d["rows"] if r["date"]<now.date().isoformat()]
        rows.extend(rs);coverage[code]={"status":"observed_not_complete","rows":len(rs),"fetched_at":t.isoformat()}
    return rows,coverage

def cup_load(rows,name,day,known_league_keys=()):
    league=set(known_league_keys)
    # Same team pair/date in multiple competitions is ambiguous, not two matches.
    counts={}
    for r in rows:
        k=(r["date"],r["home"],r["away"])
        counts[k]=counts.get(k,0)+1
    matches=[]
    for r in rows:
        age=(day-datetime.fromisoformat(r["date"]).date()).days
        k=(r["date"],r["home"],r["away"])
        if 0<age<=14 and name in (r["home"],r["away"]) and counts[k]==1 and k not in league:
            matches.append({**r,"days_ago":age})
    return {"observed_cup_7d":sum(r["days_ago"]<=7 for r in matches),
            "observed_cup_14d":len(matches),"matches":matches,"complete":False,
            "total_matches_14d":None,"actual_rest_days":None,
            "warning":"Confirmed source observations only; missing cup and international fixtures remain unknown."}

if __name__=="__main__":
    refresh(Path("data"),datetime.now(timezone.utc))
