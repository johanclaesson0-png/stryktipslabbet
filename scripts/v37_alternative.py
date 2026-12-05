"""V37.1: independent ODbL result cache, explicit coverage and fixture IDs.
Never substitute a sparse coupon archive or unverified provider data for league form.
Data: OpenLigaDB (https://www.openligadb.de), ODbL 1.0.
"""
import argparse,json
from collections import defaultdict
from datetime import datetime,timezone,date,timedelta
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from scripts.v35_quality import read,timestamp
from scripts.collect import write_json

BASE="https://api.openligadb.de"
LICENSE="https://opendatacommons.org/licenses/odbl/1-0/"
SCHEMA="v37-openligadb-results-v1"
# Only explicit verified competition shortcuts, not guessed league IDs.
LEAGUES={"en.2":("catalog",24,552),"en.1":("pl",20,380),"de.1":("bl1",18,306),"de.2":("bl2",18,306),"es.1":("la1",20,380)}
AGENT="Stryktipslabbet/37.1 (+https://github.com/johanclaesson0-png/stryktipslabbet/issues)"
MAX_BYTES=8_000_000

def get(path):
    if not path.startswith(("/getlastchangedate/","/getmatchdata/","/getavailableleagues/")):
        raise ValueError("unapproved endpoint")
    req=Request(BASE+path,headers={"Accept":"application/json","User-Agent":AGENT})
    with urlopen(req,timeout=22) as r:
        if r.geturl()!=BASE+path:raise ValueError("unexpected redirect")
        raw=r.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:raise ValueError("response too large")
        return json.loads(raw)

def canonical(name):
    from scripts.league_history import key_team
    # Explicit names only. Do not equate clubs based on fuzzy text.
    aliases={"fc arsenal":"arsenal","fc liverpool":"liverpool","brentford f c":"brentford",
             "tsg hoffenheim":"tsg 1899 hoffenheim",
             "tottenham":"tottenham hotspur","tottenham hotspur":"tottenham hotspur",
             "hull city":"hull","hull":"hull","coventry city":"coventry",
             "norwich city":"norwich","stoke city":"stoke","peterborough united":"peterborough",
             "brighton hove albion":"brighton hove albion"}
    k=key_team(name)
    return aliases.get(k,k)

def parse(doc,league,year,now,changed=None,discovered_shortcut=None):
    shortcut,expected_teams,expected_fixtures=LEAGUES[league]
    if league=="en.2":
        if not discovered_shortcut or not valid_shortcut(discovered_shortcut):raise ValueError("unverified Championship shortcut")
        shortcut=discovered_shortcut
    if not isinstance(doc,list) or not doc or len(doc)>expected_fixtures+30:
        raise ValueError("unexpected fixture count")
    ids=set();teams={};names={};pairs=set();rows=[];fixtures=[]
    for m in doc:
        mid=m["matchID"]; t1,t2=m["team1"],m["team2"]
        h,a=canonical(t1["teamName"]),canonical(t2["teamName"])
        hi,ai=t1["teamId"],t2["teamId"]
        dt=timestamp(m["matchDateTimeUTC"] if str(m["matchDateTimeUTC"]).endswith(("Z","+00:00"))
                     else str(m["matchDateTimeUTC"])+"+00:00")
        if (type(mid) is not int or mid<=0 or mid in ids or not dt
            or not datetime(year,7,1,tzinfo=timezone.utc)<=dt<datetime(year+1,7,1,tzinfo=timezone.utc)
            or m.get("leagueShortcut")!=shortcut or type(hi) is not int or type(ai) is not int
            or hi==ai or not h or not a or h==a or (hi,ai) in pairs):
            raise ValueError("fixture identity, league or date mismatch")
        for tid,name in ((hi,h),(ai,a)):
            if (tid in teams and teams[tid]!=name) or (name in names and names[name]!=tid):
                raise ValueError("ambiguous team identity")
            teams[tid]=name;names[name]=tid
        ids.add(mid);pairs.add((hi,ai))
        row={"match_id":mid,"home_id":hi,"away_id":ai,"date":dt.date().isoformat(),
             "kickoff_utc":dt.isoformat(),"home":h,"away":a,
             "group":(m.get("group") or {}).get("groupOrderID")}
        results=[v for v in m.get("matchResults",[]) if v.get("resultTypeID")==2]
        final=None
        if m.get("matchIsFinished") is True and dt<now and len(results)==1:
            hg,ag=results[0].get("pointsTeam1"),results[0].get("pointsTeam2")
            if type(hg) is int and type(ag) is int and 0<=hg<=30 and 0<=ag<=30:
                final={**row,"home_goals":hg,"away_goals":ag}
                rows.append(final)
        fixtures.append({**row,"finished":final is not None})
    return {"schema":SCHEMA,"source":"OpenLigaDB","source_url":BASE+"/getmatchdata/"+shortcut+"/"+str(year),
            "license":"ODbL-1.0","license_url":LICENSE,"league":league,"season":f"{year}-{str(year+1)[-2:]}",
            "checked_at_utc":now.isoformat(),"fetched_at_utc":now.isoformat(),"change_marker":changed,
            "team_count":len(teams),"expected_teams":expected_teams,"expected_fixtures":expected_fixtures,
            "fixtures":fixtures,"matches":rows}

# Manually reviewed, exact fixture correction. Raw provider cache is preserved.
# Do not generalize this exception to any other conflict.
REVIEWED_CORRECTIONS = {
    ("en.1","2026-27","2026-09-12","bournemouth","brentford"): {
        "score":(2,2),"reviewed_on":"2026-12-05",
        "sources":["https://www.premierleague.com/en/news/4715192/bournemouth-2-brentford-2-schades-brace-secures-draw-on-south-coast",
                   "https://www.brentfordfc.com/en/matches/mens/bournemouth-v-brentford-premier-league-20260912"]
    }
}

def reviewed_rows(doc,primary,now):
    primary_index={(m["date"],canonical(m["home"]),canonical(m["away"])):m for m in primary}
    rows=[];corrections=[]
    for m in doc.get("matches",[]):
        k=(m["date"],canonical(m["home"]),canonical(m["away"]))
        review=REVIEWED_CORRECTIONS.get((doc.get("league"),doc.get("season"),*k))
        old=primary_index.get(k)
        if review and now.date().isoformat()>=review["reviewed_on"] and old and (old["home_goals"],old["away_goals"])==review["score"] and (m["home_goals"],m["away_goals"])!=review["score"]:
            corrections.append({"match_id":m["match_id"],"date":m["date"],"home":m["home"],"away":m["away"],
                                "provider_score":[m["home_goals"],m["away_goals"]],"verified_score":list(review["score"]),
                                "sources":review["sources"],"reviewed_on":review["reviewed_on"]})
            m={**m,"home_goals":review["score"][0],"away_goals":review["score"][1],
               "score_correction_sources":review["sources"]}
        rows.append(m)
    return rows,corrections

def assess(doc,primary,cutoff,now):
    """Only choose a complete, newer league season with consistent overlap.
    Missing/unfinished historical fixtures block replacement, even if latest is fresh.
    """
    if doc.get("schema")!=SCHEMA or doc.get("league") not in LEAGUES:
        return {"eligible":False,"reason":"no validated cache"}
    checked=timestamp(doc.get("checked_at_utc"));fetched=timestamp(doc.get("fetched_at_utc"))
    if not checked or not fetched or not fetched<=checked<=now or now-checked>timedelta(days=2):
        return {"eligible":False,"reason":"cache stale or future"}
    fixtures=doc.get("fixtures",[]);rows,corrections=reviewed_rows(doc,primary,now)
    due=[m for m in fixtures if m["date"]<cutoff]
    actual=[m for m in rows if m["date"]<cutoff]
    due_index={m["match_id"]:m for m in due}
    if len(due_index)!=len(due) or len({m["match_id"] for m in actual})!=len(actual) or any(m["match_id"] not in due_index or not due_index[m["match_id"]]["finished"] or any(m[k]!=due_index[m["match_id"]][k] for k in ("home","away","date","kickoff_utc","home_id","away_id")) for m in actual):
        return {"eligible":False,"reason":"cached result identity mismatch"}
    last=max((m["date"] for m in actual),default=None)
    out={"eligible":False,"last_date":last,"due":len(due),"completed":len(actual),
         "fixture_count":len(fixtures),"team_count":doc.get("team_count"),"reviewed_corrections":corrections}
    _,nt,nf=LEAGUES[doc["league"]]
    if len(fixtures)!=nf or doc.get("team_count")!=nt or len(actual)<20 or len(due)!=len(actual):
        return {**out,"reason":"fixture list or historical results incomplete"}
    counts=defaultdict(int);latest={}
    for m in actual:
        for t in (m["home"],m["away"]):
            counts[t]+=1;latest[t]=max(latest.get(t,""),m["date"])
    if len(counts)!=nt or min(counts.values())<5 or any((date.fromisoformat(cutoff)-date.fromisoformat(d)).days>21 for d in latest.values()):
        return {**out,"reason":"not all teams have five recent completed matches"}
    existing=[m for m in primary if m["date"]<cutoff]
    # Compare exact ordered teams and scores. The source date is UTC;
    # reject rather than guess if overlapping fixtures disagree.
    index={(canonical(m["home"]),canonical(m["away"])):m for m in actual}
    overlaps=0
    missing=[]; mismatches=[]
    for m in existing:
        k=(canonical(m["home"]),canonical(m["away"]))
        a=index.get(k)
        if a is None:
            missing.append({"date":m["date"],"home":k[0],"away":k[1]});continue
        overlaps+=1
        if a["date"]!=m["date"] or (a["home_goals"],a["away_goals"])!=(m["home_goals"],m["away_goals"]):
            mismatches.append({"primary_date":m["date"],"candidate_date":a["date"],"home":k[0],"away":k[1]})
    if missing or mismatches:
        return {**out,"reason":"known primary fixture missing" if missing else "primary fixture conflict","overlap":overlaps,
                "missing_count":len(missing),"conflict_count":len(mismatches),"missing_sample":missing[:5],
                "conflict_sample":mismatches[:5],"candidate_teams":sorted(counts)}
    if overlaps<10 or last<=max((m["date"] for m in existing),default="") or len(actual)<=len(existing):
        return {**out,"reason":"insufficient cross-check or no improvement","overlap":overlaps}
    return {**out,"eligible":True,"reason":"complete newer source, overlapping results consistent","overlap":overlaps}

def cache_path(data,season,league):
    return Path(data)/"form"/"alternatives"/"openligadb"/season/(league+".json")

def valid_shortcut(value):
    import re
    return isinstance(value,str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,60}",value) is not None

def championship_shortcut(catalog,year):
    if not isinstance(catalog,list):raise ValueError("invalid catalog")
    names={"championship","efl championship","english championship","england championship","sky bet championship","englische championship"}
    matches=[m for m in catalog if isinstance(m,dict) and str(m.get("leagueName","")).strip().casefold() in names
             and str(m.get("leagueSeason"))==str(year) and valid_shortcut(m.get("leagueShortcut"))]
    if len(matches)!=1:
        nearby=[str(m.get("leagueName",""))[:100] for m in catalog if isinstance(m,dict) and any(t in str(m.get("leagueName","")).casefold() for t in ("championship","englische","england","english","efl"))]
        raise ValueError(f"Championship not uniquely identified ({len(matches)} exact); candidates: {nearby[:8]}")
    return matches[0]["leagueShortcut"]

def refresh(data,now,probe=False):
    year=now.year if now.month>=7 else now.year-1
    season=f"{year}-{str(year+1)[-2:]}"
    for league,(shortcut,_,_) in LEAGUES.items():
        p=cache_path(data,season,league); old=read(p)
        state=p.with_suffix(".status.json");last=timestamp(read(state).get("attempted_at"))
        if last and now-last<timedelta(hours=24):continue
        write_json(state,{"attempted_at":now.isoformat(),"status":"started"})
        try:
            if league=="en.2":
                shortcut=championship_shortcut(get(f"/getavailableleagues/{year}"),year)
                if old.get("source_url")!=BASE+f"/getmatchdata/{shortcut}/{year}":old={}
            # The documented change endpoint requires a specific matchday.
            # Initial/weekly full refresh; otherwise poll recent matchdays.
            groups=sorted({m["group"] for m in old.get("fixtures",[])
                           if type(m.get("group")) is int and m["date"]<=now.date().isoformat()})
            fetched=timestamp(old.get("fetched_at_utc"))
            markers={}
            for group in groups[-2:]:
                marker=get(f"/getlastchangedate/{shortcut}/{year}/{group}")
                if not isinstance(marker,str):raise ValueError("invalid change marker")
                markers[str(group)]=marker
            if (old.get("schema")==SCHEMA and markers and fetched and now-fetched<timedelta(days=7)
                    and old.get("change_marker")==markers):
                old["checked_at_utc"]=now.isoformat();doc=old
            else:
                doc=parse(get(f"/getmatchdata/{shortcut}/{year}"),league,year,now,markers,discovered_shortcut=shortcut if league=="en.2" else None)
            write_json(p,doc)
            primary=read(Path(data)/"form"/"leagues"/season/(league+".json"))
            check=assess(doc,primary.get("matches",[]),now.date().isoformat(),now)
            write_json(state,{"attempted_at":now.isoformat(),"status":"checked","assessment":check})
            print("V37.1",league,json.dumps(check,ensure_ascii=False),flush=True)
        except (OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
            error=("HTTP "+str(exc.code)) if isinstance(exc,HTTPError) else type(exc).__name__+(": "+str(exc)[:150] if isinstance(exc,ValueError) else "")
            write_json(state,{"attempted_at":now.isoformat(),"status":"failed","error":error})
            print("V37.1",league,"source unavailable or invalid",error,flush=True)

def choose(data,primary,season,league,cutoff,now):
    """Select an entire qualified current-season competition, never patch partial rows."""
    doc=read(cache_path(data,season,league))
    result=assess(doc,primary,cutoff,now)
    if not result["eligible"]:return primary,result
    reviewed,_=reviewed_rows(doc,primary,now)
    rows=[{"date":m["date"],"home":m["home"],"away":m["away"],
           "home_goals":m["home_goals"],"away_goals":m["away_goals"],
           "provider_match_id":m["match_id"],"source":"OpenLigaDB","license":"ODbL-1.0",
           **({"score_correction_sources":m["score_correction_sources"]} if m.get("score_correction_sources") else {})}
          for m in reviewed if m["date"]<cutoff]
    return rows,result

def main():
    p=argparse.ArgumentParser();p.add_argument("--outdir",default="data");args=p.parse_args()
    refresh(Path(args.outdir),datetime.now(timezone.utc))

if __name__=="__main__":main()
