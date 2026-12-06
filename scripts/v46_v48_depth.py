"""V46–V48: separate historical bookmaker and xG datasets, English fixture audit.
No imported result or odds is ever substituted for a frozen Svenska Spel observation.
"""
import csv,io,math,hashlib,json,re
from collections import Counter,defaultdict
from datetime import datetime,timezone,date,timedelta
from pathlib import Path
from urllib.request import Request,urlopen
from scripts.collect import write_json
from scripts.league_history import key_team
from scripts.v35_quality import read,timestamp
from scripts.v37_upstream import DATE,MONTHS,RESULT

SOURCES={
 "odds":{"url":"https://raw.githubusercontent.com/tipsaudit/track-record-public/main/datasets/tipsaudit-predictions-all.csv",
         "credit":"TIPSAUDIT LLC · TipsAudit Public Track Record","reference":"https://github.com/tipsaudit/track-record-public","license":"CC BY 4.0","days":7},
 "xg":{"url":"https://raw.githubusercontent.com/ddzyx/xgmind-football-xg-dataset/main/data/european_football_xg_matches.csv",
       "credit":"XG Mind Data Engine · Open Historical Football Match & xG Dataset","reference":"https://doi.org/10.7910/DVN/IJ84J8","license":"CC BY 4.0 (publisher declaration)","days":1}}
ENGLISH={"Premier League":"en.1","Championship":"en.2","League One":"en.3","League Two":"en.4","National League":"en.5"}
LICENSE_URL="https://creativecommons.org/licenses/by/4.0/"
SCHEMA="v46-v48-depth-cache-v1"
ALIASES={"west brom":"west bromwich albion","sheffield utd":"sheffield united","sheff utd":"sheffield united",
         "west ham":"west ham united","spurs":"tottenham hotspur","brentford f c":"brentford",
         "fc arsenal":"arsenal","fc liverpool":"liverpool","manchester utd":"manchester united"}
def team(s):
    k=key_team(s)
    return ALIASES.get(k,k)

def number(s,lo,hi):
    try:
        n=float(s)
        return n if math.isfinite(n) and lo<=n<=hi else None
    except (ValueError,TypeError):return None

def integer(s,lo,hi):
    n=number(s,lo,hi)
    return int(n) if n is not None and n.is_integer() else None

def triplet(row,prefix):
    vals=[number(row.get(prefix+k),1.00001,10000) for k in ("home","draw","away")]
    return vals if all(v is not None for v in vals) else None

def parse_csv(raw,kind,now):
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig"),newline=""))
    required=({"id","kickoff_utc","league","country","home","away","result","void_reason","teams_reversed_after_logging",
              *("pin_open_"+k for k in ("home","draw","away")),*("pin_close_"+k for k in ("home","draw","away"))}
              if kind=="odds" else {"match_id","match_date","league","home_team","away_team","home_score","away_score","result","xg_home","xg_away"})
    if not reader.fieldnames or len(set(reader.fieldnames))!=len(reader.fieldnames) or not required.issubset(reader.fieldnames):
        raise ValueError("unexpected CSV schema")
    rows=[];ids=set();pairs=set();counts=Counter()
    for r in reader:
        counts["input"]+=1
        if None in r:raise ValueError("malformed CSV")
        if kind=="odds":
            league=r["league"]
            if r["country"]!="England" or league not in ENGLISH:continue
            if r["void_reason"] or r["teams_reversed_after_logging"]!="0" or r["result"] not in ("1","X","2"):
                counts["excluded"]+=1;continue
            kickoff=timestamp(r["kickoff_utc"])
            if not kickoff or kickoff>=now:counts["excluded"]+=1;continue
            mid=r["id"];day=kickoff.date().isoformat();h,a=team(r["home"]),team(r["away"])
            opening,closing=triplet(r,"pin_open_"),triplet(r,"pin_close_")
            if opening is None and closing is None:counts["excluded"]+=1;continue
            d={"id":mid,"date":day,"kickoff_utc":kickoff.isoformat(),"league":ENGLISH[league],"home":h,"away":a,
               "result":r["result"],"recorded_pre_kickoff_odds":opening,"closing_odds":closing}
        else:
            league=r["league"]
            if league not in ENGLISH:continue
            try:day=date.fromisoformat(r["match_date"]).isoformat()
            except ValueError:counts["excluded"]+=1;continue
            if day>=now.date().isoformat():counts["excluded"]+=1;continue
            mid=r["match_id"];h,a=team(r["home_team"]),team(r["away_team"])
            hg,ag=integer(r["home_score"],0,30),integer(r["away_score"],0,30)
            if hg is None or ag is None or r["result"]!=("H" if hg>ag else "D" if hg==ag else "A"):
                counts["excluded"]+=1;continue
            xh,xa=number(r["xg_home"],0,20),number(r["xg_away"],0,20)
            # Missing xG stays null. Never estimate from scores.
            d={"id":mid,"date":day,"league":ENGLISH[league],"home":h,"away":a,
               "home_goals":hg,"away_goals":ag,"xg_home":xh,"xg_away":xa}
            for k in ("shots_total_home","shots_total_away","shots_on_target_home","shots_on_target_away","corners_home","corners_away"):
                d[k]=integer(r.get(k),0,100)
        pair=(d["league"],day,h,a)
        if not mid or not h or not a or h==a or mid in ids or pair in pairs:
            raise ValueError("ambiguous fixture identity")
        ids.add(mid);pairs.add(pair);rows.append(d)
    if not rows:raise ValueError("no English matches")
    return sorted(rows,key=lambda r:(r["date"],r["league"],r["home"],r["away"])),dict(counts)

def fetch(url,max_bytes=12_000_000):
    if not url.startswith("https://raw.githubusercontent.com/"):raise ValueError("unexpected host")
    req=Request(url,headers={"User-Agent":"Stryktipslabbet/46-48 (public dataset research)","Accept":"text/plain"})
    with urlopen(req,timeout=25) as res:
        if res.geturl()!=url:raise ValueError("unexpected redirect")
        raw=res.read(max_bytes+1)
        if len(raw)>max_bytes:raise ValueError("oversized source")
        return raw

def cache_path(data,kind):return Path(data)/"v46_v48"/(kind+".json")
def refresh(data,now):
    for kind,src in SOURCES.items():
        path=cache_path(data,kind);state=path.with_suffix(".status.json")
        last=timestamp(read(state).get("attempted_at"))
        if last and now-last<timedelta(days=src["days"]):continue
        write_json(state,{"attempted_at":now.isoformat(),"status":"started"})
        try:
            raw=fetch(src["url"]);completed=max(now,datetime.now(timezone.utc));rows,counts=parse_csv(raw,kind,completed)
            # Separate research cache; the source's declared licence and raw hash are retained.
            doc={"schema":SCHEMA,"kind":kind,"source":src,"license_url":LICENSE_URL,
                 "fetched_at":completed.isoformat(),"raw_sha256":hashlib.sha256(raw).hexdigest(),
                 "input_counts":counts,"rows":rows}
            # Immutable normalized source version: rolling upstream snapshots can drop older matches.
            archive=Path(data)/"v46_v48"/"archive"/kind/(doc["raw_sha256"]+".json")
            if not archive.exists():write_json(archive,doc)
            write_json(path,doc);write_json(state,{"attempted_at":now.isoformat(),"status":"ok","rows":len(rows)})
            print("V46–V48",kind,len(rows),"accepted English rows",flush=True)
        except (OSError,ValueError,TypeError,KeyError,AttributeError) as e:
            write_json(state,{"attempted_at":now.isoformat(),"status":"failed","error":type(e).__name__+": "+str(e)[:160]})
            print("V46–V48",kind,"not refreshed",type(e).__name__,str(e)[:160],flush=True)

def cache(data,kind,now):
    d=read(cache_path(data,kind));t=timestamp(d.get("fetched_at"))
    if d.get("schema")!=SCHEMA or d.get("kind")!=kind or d.get("source")!=SOURCES[kind] or not t or t>now or not isinstance(d.get("rows"),list):
        return {}
    return d

def summary(d,kind):
    rows=d.get("rows",[]);by=defaultdict(list)
    for r in rows:by[r["league"]].append(r)
    groups={}
    for k,rs in by.items():
        groups[k]={"matches":len(rs),"first":min(r["date"] for r in rs),"latest":max(r["date"] for r in rs),
                   "teams":len({t for r in rs for t in (r["home"],r["away"])})}
        if kind=="odds":
            groups[k].update(pre=sum(r["recorded_pre_kickoff_odds"] is not None for r in rs),
                             closing=sum(r["closing_odds"] is not None for r in rs))
        else:
            groups[k].update(xg=sum(r["xg_home"] is not None and r["xg_away"] is not None for r in rs),
                             shots=sum(r["shots_total_home"] is not None and r["shots_total_away"] is not None for r in rs))
    return {"source":SOURCES[kind],"license_url":LICENSE_URL,"fetched_at":d.get("fetched_at"),
            "raw_sha256":d.get("raw_sha256"),"input_counts":d.get("input_counts",{}),"matches":len(rows),"leagues":groups}

def parse_schedule(text,year,league):
    heading="= English "+("Premier League" if league=="en.1" else "Championship")+" "+f"{year}/{str(year+1)[-2:]}"
    if not text.splitlines() or text.splitlines()[0].strip()!=heading:raise ValueError("wrong fixture schedule")
    expected=20 if league=="en.1" else 24
    day=None;out={}
    fixture=re.compile(r"^\s+(?:\d{1,2}:\d{2}\s+)?(.+?)\s+v\s+(.+?)\s*$")
    for line in text.splitlines():
        if line.startswith("▪"):day=None
        d=DATE.fullmatch(line)
        if d:
            month=MONTHS[d[1]];y=int(d[3]) if d[3] else year if month>=7 else year+1
            if y!=(year if month>=7 else year+1):raise ValueError("season mismatch")
            day=date(y,month,int(d[2]));continue
        result=RESULT.fullmatch(line)
        m=result or fixture.fullmatch(line)
        if not m:continue
        if day is None:raise ValueError("fixture has no date")
        h,a=team(m[1]),team(m[2])
        if not h or not a or h==a or (h,a) in out:raise ValueError("duplicate or invalid pair")
        out[(h,a)]={"date":day.isoformat(),"home":h,"away":a,"score":[int(result[3]),int(result[4])] if result else None}
    teams={t for p in out for t in p}
    if len(teams)!=expected or len(out)!=expected*(expected-1):raise ValueError("incomplete fixture list")
    return list(out.values())

def refresh_schedules(data,now):
    y=now.year if now.month>=7 else now.year-1;season=f"{y}-{str(y+1)[-2:]}"
    for league,file in (("en.1","1-premierleague.txt"),("en.2","2-championship.txt")):
        path=Path(data)/"v46_v48"/(league+"-schedule.json");state=path.with_suffix(".status.json")
        last=timestamp(read(state).get("attempted_at"))
        if last and now-last<timedelta(days=1):continue
        write_json(state,{"attempted_at":now.isoformat(),"status":"started"})
        url=f"https://raw.githubusercontent.com/openfootball/england/master/{season}/{file}"
        try:
            raw=fetch(url,250001);completed=max(now,datetime.now(timezone.utc));rows=parse_schedule(raw.decode("utf-8"),y,league)
            write_json(path,{"schema":"v48-fixtures-v1","league":league,"season":season,"source":url,"license":"CC0 1.0",
                            "fetched_at":completed.isoformat(),"sha256":hashlib.sha256(raw).hexdigest(),"fixtures":rows})
            write_json(state,{"attempted_at":now.isoformat(),"status":"ok","fixtures":len(rows)})
        except (OSError,ValueError,TypeError,KeyError,AttributeError) as e:
            write_json(state,{"attempted_at":now.isoformat(),"status":"failed","error":type(e).__name__+": "+str(e)[:160]})
            print("V48",league,"schedule not refreshed",str(e)[:160],flush=True)

def audit_league(league,primary,candidate,schedule,cutoff):
    # Compare exact ordered teams, dates and score; no fuzzy matching or shifting kickoff dates.
    old={(r["date"],team(r["home"]),team(r["away"])):(r["home_goals"],r["away_goals"]) for r in primary if r["date"]<cutoff}
    new={(r["date"],r["home"],r["away"]):r for r in candidate if r["league"]==league and r["date"]<cutoff}
    due={(r["date"],r["home"],r["away"]):r for r in schedule if r["date"]<cutoff}
    known={k:tuple(r["score"]) for k,r in due.items() if r.get("score") is not None}
    missing=[k for k in old if k not in new]
    conflicts=[k for k,v in old.items() if k in new and (new[k]["home_goals"],new[k]["away_goals"])!=v]
    score_conflicts=[k for k,v in known.items() if k in new and (new[k]["home_goals"],new[k]["away_goals"])!=v]
    verified=[r for k,r in new.items() if k not in conflicts and k not in score_conflicts and (k in old or k in known)]
    fresh={t for r in new.values() if (date.fromisoformat(cutoff)-date.fromisoformat(r["date"])).days<=21 for t in (r["home"],r["away"])}
    expected=20 if league=="en.1" else 24
    full=(len(schedule)==expected*(expected-1) and len(due)>0 and set(new)==set(due)
          and not missing and not conflicts and not score_conflicts and len(old)>=10 and len(fresh)==expected)
    return {"league":league,"primary_matches":len(old),"candidate_matches":len(new),
            "candidate_latest":max((k[0] for k in new),default=None),"fixture_count":len(schedule),
            "scheduled_before_cutoff":len(due),"missing_scheduled":len(set(due)-set(new)),
            "candidate_not_on_schedule":len(set(new)-set(due)),"primary_overlap":len(old)-len(missing),
            "missing_primary":len(missing),"primary_conflicts":len(conflicts),"schedule_score_conflicts":len(score_conflicts),
            "conflict_examples":[list(k) for k in conflicts[:3]+score_conflicts[:3]],
            "crosschecked_results":len(verified),"crosschecked_xg_matches":sum(r["xg_home"] is not None and r["xg_away"] is not None for r in verified),
            "fresh_candidate_teams":len(fresh),"full_schedule_match":full,"production_eligible":False,
            "reason":"Research only: xG upstream rights and model provenance not independently verified; no production replacement."}

def rolling_xg(rows,league,name,cutoff):
    games=sorted([r for r in rows if r["league"]==league and r["date"]<cutoff and name in (r["home"],r["away"])],key=lambda r:r["date"],reverse=True)[:5]
    if len(games)!=5 or (date.fromisoformat(cutoff)-date.fromisoformat(games[0]["date"])).days>21:return None
    if any(r["xg_home"] is None or r["xg_away"] is None for r in games):return None
    pairs=[(r["xg_home"],r["xg_away"]) if r["home"]==name else (r["xg_away"],r["xg_home"]) for r in games]
    return {"matches":5,"latest":games[0]["date"],"xg":round(sum(p[0] for p in pairs)/5,3),
            "xga":round(sum(p[1] for p in pairs)/5,3),"match_ids":[r["id"] for r in games]}

def publish(data,public_data,now):
    data=Path(data);p=Path(public_data);odds=cache(data,"odds",now);xg=cache(data,"xg",now)
    od=summary(odds,"odds");x=summary(xg,"xg")
    for kind,d in (("odds",od),("xg",x)):
        d["refresh_status"]=read(cache_path(data,kind).with_suffix(".status.json"))
        d["archive_versions"]=sum(1 for _ in (data/"v46_v48"/"archive"/kind).glob("*.json"))
    od.update(schema="v46-odds-history-v1",generated_at=now.isoformat(),model_effect=0,
              warning="Selected provider sample; pre-kickoff / closing odds are NOT timed Svenska Spel observations. No folkstreck. Not a coupon backtest.")
    x.update(schema="v47-xg-history-v1",generated_at=now.isoformat(),model_effect=0,
             warning="Provider-reported post-match xG, not verified shot-model provenance. Never use current data to backfill old forecasts.")
    y=now.year if now.month>=7 else now.year-1;season=f"{y}-{str(y+1)[-2:]}";cutoff=now.date().isoformat()
    current=[r for r in xg.get("rows",[]) if r["date"]>=f"{y}-07-01"]
    audits=[];form={}
    for league in ("en.1","en.2","en.3","en.4"):
        primary=read(data/"form"/"leagues"/season/(league+".json"))
        schedule=read(data/"v46_v48"/(league+"-schedule.json"))
        t=timestamp(schedule.get("fetched_at"))
        fixtures=schedule.get("fixtures",[]) if schedule.get("schema")=="v48-fixtures-v1" and schedule.get("season")==season and t and t<=now and now-t<=timedelta(days=3) else []
        report=audit_league(league,primary.get("matches",[]),current,fixtures,cutoff)
        report["historical_primary_matches"]=sum(len(read(path).get("matches",[])) for path in (data/"form"/"leagues").glob("*/"+league+".json") if path.parent.name!=season)
        audits.append(report)
        names={name for r in current if r["league"]==league for name in (r["home"],r["away"])}
        form[league]={name:v for name in sorted(names) if (v:=rolling_xg(current,league,name,cutoff)) is not None}
    # Public aggregates and attributed research team summaries, not ordinary forecast inputs.
    x["teams_with_five_recent_xg"]={k:len(v) for k,v in form.items()}
    x["research_team_form"]=form
    x["research_cutoff_date_exclusive"]=cutoff
    x["research_form_warning"]="Descriptive provider-reported xG/xGA from five latest recorded matches; not independently verified or a frozen coupon input."
    for n,d in ((46,od),(47,x),(48,{"schema":"v48-english-audit-v1","generated_at":now.isoformat(),"season":season,
                "leagues":audits,"model_effect":0,"warning":"No automatic production import. Result coverage and xG provenance are separate."})):
        write_json(p/f"v{n}"/"latest.json",d)
    return od,x,audits

if __name__=="__main__":
    now=datetime.now(timezone.utc);refresh(Path("data"),now);refresh_schedules(Path("data"),now)
