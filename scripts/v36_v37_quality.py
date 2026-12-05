"""V36/V37: content quality and conservative internal archive fallback.

No forecast coefficients or systems are changed. Coupon dates are draw dates,
not kickoffs. Archive results never masquerade as complete league form.
"""
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from scripts.league_history import key_team
from scripts.v35_quality import read, timestamp

SCHEMA = "v36-v37-match-quality-v1"
MAX_AGE = 21
# Exact aliases only, no fuzzy matching or collapsing different clubs.
ALIASES = {"hull":"hull city","hull city":"hull city",
           "coventry":"coventry city","coventry city":"coventry city",
           "norwich":"norwich city","norwich city":"norwich city",
           "stoke":"stoke city","stoke city":"stoke city",
           "peterborough":"peterborough united","peterborough united":"peterborough united"}

def canonical(name):
    key = key_team(name)
    return ALIASES.get(key,key)

def match_date(value):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None

def score(h,a):
    return type(h) is int and type(a) is int and 0<=h<=30 and 0<=a<=30

def league_rows(data, cutoff, now):
    """Read only the existing licensed sources, with source-time checks."""
    rows=[]
    for p in sorted((Path(data)/"form"/"leagues").glob("*/*.json")):
        d=read(p)
        fetched=timestamp(d.get("fetched_at_utc"))
        if d.get("schema")!="stryktipslabbet-league-results-v1" or not fetched or fetched>now:
            continue
        selected=d.get("matches",[])
        from scripts.v37_alternative import choose, LEAGUES
        year=now.year if now.month>=7 else now.year-1
        season=f"{year}-{str(year+1)[-2:]}"
        if d.get("season")==season and d.get("league") in LEAGUES:
            selected,_=choose(data,selected,season,d["league"],cutoff.isoformat(),now)
        for m in selected:
            try:
                day=match_date(m["date"]);h,a=canonical(m["home"]),canonical(m["away"])
                hg,ag=m["home_goals"],m["away_goals"]
                if not day or day>=cutoff or not h or not a or h==a or not score(hg,ag):
                    continue
                rows.append({"date":day.isoformat(),"home":h,"away":a,"hg":hg,"ag":ag,
                             "source":"league","competition":d["league"],
                             **({"provider":"OpenLigaDB","provider_match_id":m["provider_match_id"],"license":"ODbL-1.0"} if m.get("source")=="OpenLigaDB" else {})})
            except (KeyError,TypeError,AttributeError,ValueError):
                continue
    # National matches are already licensed and locally normalized by league_history.
    from scripts.league_history import read_nationals
    state=read(Path(data)/"form"/"national_fetch_state.json")
    checked=timestamp(state.get("checked_at_utc"))
    if checked and checked<=now:
        for m in read_nationals(Path(data)/"form"/"national_team_results.csv"):
            if match_date(m["date"]) and match_date(m["date"])<cutoff:
                rows.append({"date":m["date"],"home":canonical(m["home"]),"away":canonical(m["away"]),
                             "hg":m["home_goals"],"ag":m["away_goals"],"source":"league",
                             "competition":"men-national-teams","neutral":m.get("neutral",False)})
    return rows

def archive_rows(archive, cutoff):
    """Conservative past-draw filter; date is NOT exact match date.
    Allow at least seven days between a draw and observation. This is a
    descriptive reserve, not proof of actual historical availability.
    """
    if archive.get("schema")!="stryktipslabbet-five-years-v1":
        return []
    out=[]
    for draw in archive.get("archive",[]):
        try:
            day=match_date(draw["date"])
            if not day or (cutoff-day).days<7 or type(draw["draw"]) is not int:
                continue
            if len(draw["matches"])!=13:
                continue
            for m in draw["matches"]:
                if m.get("played_consistent") is not True:
                    continue
                h,a=canonical(m["home"]),canonical(m["away"])
                hg,ag=m["score_home"],m["score_away"]
                if not h or not a or h==a or not score(hg,ag):
                    continue
                if m.get("outcome") != ("1" if hg>ag else "2" if ag>hg else "X"):
                    continue
                out.append({"date":day.isoformat(),"home":h,"away":a,"hg":hg,"ag":ag,
                            "source":"coupon","draw":draw["draw"]})
        except (KeyError,TypeError,AttributeError,ValueError):
            continue
    return out

def link_official_fixtures(archive, snapshots, results, observation):
    """Attach official scheduled kickoff to an exact past coupon fixture.
    Never claim the planned time is the actual kickoff, or infer a score.
    """
    linked=[]
    for row in archive:
        snap=snapshots.get(row["draw"],{})
        official=results.get(row["draw"],{})
        seen=timestamp(snap.get("observed_at_utc"))
        settled=timestamp(official.get("observed_at_utc"))
        if not seen or not settled or not seen<settled<=observation or official.get("draw_number")!=row["draw"]:
            linked.append(row);continue
        matches=[m for m in snap.get("matches",[]) if (canonical(m["home"]),canonical(m["away"]))==(row["home"],row["away"])]
        if len(matches)==1:
            m=matches[0];kick=timestamp(m.get("match_start"));n=m.get("number")
            sign="1" if row["hg"]>row["ag"] else "2" if row["hg"]<row["ag"] else "X"
            outcome=official.get("outcome","")
            if kick and kick<settled and kick.date()<observation.date() and type(n) is int and 1<=n<=13 and len(outcome)==13 and outcome[n-1]==sign:
                row={**row,"official_scheduled_kickoff":kick.isoformat(),"official_position":n}
        linked.append(row)
    return linked

def reconcile(league, archive):
    # Same ordered teams + exact date: duplicate even across league files.
    # Conflicting scores: remove the disputed match, do not choose a score.
    # Coupon dates may differ from kickoff: suppress matches within 7 days
    # of the same ordered pair in league data or another coupon.
    groups={}
    for m in league:
        groups.setdefault((m["date"],m["home"],m["away"]),[]).append(m)
    good=[]; conflicts=[]
    for k,items in groups.items():
        if len({(m["hg"],m["ag"]) for m in items})!=1:
            conflicts.append({"date":k[0],"home":k[1],"away":k[2]})
        else:
            good.append(items[0])
    reserve=[]; seen={}
    by_pair={}
    for m in league:
        by_pair.setdefault((m["home"],m["away"]),[]).append(m)
    for m in sorted(archive,key=lambda x:(x["date"],x["draw"]),reverse=True):
        day=match_date(m["date"])
        pair=(m["home"],m["away"])
        earlier=seen.setdefault(pair,[])
        nearby=[x for x in by_pair.get(pair,[])+earlier
                if abs((match_date(x["date"])-day).days)<=7]
        if nearby:
            if any((x["hg"],x["ag"])!=(m["hg"],m["ag"]) for x in nearby):
                conflicts.append({"date":m["date"],"home":m["home"],"away":m["away"]})
            earlier.append(m)
            continue
        earlier.append(m);reserve.append(m)
    # A conflict with an archive is not used as a fallback and is surfaced.
    # Remove all reserve candidates near a disputed pair/date, including
    # earlier candidates that were provisionally accepted.
    disputes={}
    for m in conflicts:
        disputes.setdefault((m["home"],m["away"]),[]).append(match_date(m["date"]))
    reserve=[m for m in reserve if not any(abs((match_date(m["date"])-d).days)<=7
              for d in disputes.get((m["home"],m["away"]),[]))]
    return good,reserve,conflicts

def relevant(rows,team):
    return sorted([m for m in rows if team in (m["home"],m["away"])],
                  key=lambda m:m["date"],reverse=True)

def team_review(team, side, league, reserve, conflicts, cutoff, frozen_facts):
    k=canonical(team)
    games=relevant(league,k)
    fallback=relevant(reserve,k)
    last=games[0]["date"] if games else None
    age=(cutoff-match_date(last)).days if last else None
    recent5=games[:5]
    own_home=side=="home"
    venue=[m for m in games if not m.get("neutral") and (m["home"]==k)==own_home]
    flags=[]
    if not games: flags.append("Ligadata saknas")
    if age is not None and age>MAX_AGE: flags.append("Senaste ligamatch äldre än 21 dagar")
    if len(games)<5: flags.append("Färre än fem ligamatcher")
    if len(games)<10: flags.append("Färre än tio ligamatcher")
    if len(venue)<5: flags.append("Otillräcklig hemma-/bortahistorik")
    if any(k in (m["home"],m["away"]) for m in conflicts):
        flags.append("Källkonflikt eller tvetydig dubblett – granska")
    state="ok" if not flags else "missing" if not games else "stale" if age>MAX_AGE else "partial"
    # Separate actual frozen form input from the alternative identity lookup.
    original_count=len(frozen_facts.get("last10_matches") or [])
    original_age=frozen_facts.get("days_since_last_match_at_observation")
    if not original_count or type(original_age) is not int or original_age>MAX_AGE:
        flags.append("Ordinarie fryst matchunderlag saknas eller är för gammalt")
        if state=="ok": state="partial"
    def own(m):
        h=m["home"]==k
        gf,ga=(m["hg"],m["ag"]) if h else (m["ag"],m["hg"])
        return {"date":m["date"],"date_kind":"draw_date" if m["source"]=="coupon" else "match_date",
                "opponent":m["away"] if h else m["home"],"venue":"neutral" if m.get("neutral") else "home" if h else "away",
                "gf":gf,"ga":ga,"source":m["source"],
                **({"provider":"OpenLigaDB","provider_match_id":m["provider_match_id"],"license":"ODbL-1.0"} if m.get("provider")=="OpenLigaDB" else {}),**({"draw":m["draw"],**({"official_scheduled_kickoff":m["official_scheduled_kickoff"],"official_position":m["official_position"]} if m.get("official_scheduled_kickoff") else {})} if m["source"]=="coupon" else {})}
    return {"team":team,"canonical":k,"state":state,"issues":flags,
            "league_count":len(games),"league_last_date":last,"league_age_days":age,
            "league_last5":[own(m) for m in recent5],"league_last10":[own(m) for m in games[:10]],
            "venue_count":len(venue),"draws_last5":sum(m["hg"]==m["ag"] for m in recent5) if recent5 else None,
            "fallback_count":len(fallback),"fallback_last10":[own(m) for m in fallback[:10]],
            "original_count":original_count,"original_age_days":original_age}

def build(snapshot, insights, league, archive, now, expert=None, team_news=None):
    obs=timestamp(snapshot.get("observed_at_utc"));close=timestamp(snapshot.get("reg_close_time"))
    n=snapshot.get("draw_number");ms=snapshot.get("matches")
    if not obs or not close or not obs<=now or not obs<close or type(n) is not int or not isinstance(ms,list) or len(ms)!=13:
        raise ValueError("Ingen giltig kupong")
    cutoff=obs.date()
    if {m["number"] for m in ms}!=set(range(1,14)):
        raise ValueError("Ogiltiga positioner")
    if (insights.get("draw_number")!=n or insights.get("source_snapshot_sha256")!=snapshot.get("sha256")
        or timestamp(insights.get("source_observed_at_utc"))!=obs):
        insights={}
    deep={m["number"]:m for m in insights.get("matches",[])}
    if expert is None or expert.get("draw_number")!=n or timestamp(expert.get("market_observed_at"))!=obs:expert={}
    if team_news is None or team_news.get("draw_number")!=n or timestamp(team_news.get("market_observed_at"))!=obs:team_news={}
    ex={m["number"]:m for m in expert.get("rows",[])}
    tr={m["number"]:m for m in team_news.get("matches",[])}
    lg,rs,conflicts=reconcile(league,archive)
    out=[]
    for m in ms:
        number=m["number"];d=deep.get(number,{})
        if (d.get("home"),d.get("away"))!=(m["home"],m["away"]):d={}
        home=team_review(m["home"],"home",lg,rs,conflicts,cutoff,d.get("home_facts",{}))
        away=team_review(m["away"],"away",lg,rs,conflicts,cutoff,d.get("away_facts",{}))
        issues=[]
        if home["state"]!="ok" or away["state"]!="ok":issues.append("Lagstatistik ej komplett")
        if not d.get("head_to_head_last5"):issues.append("Inbördes möten saknas eller inga hittade")
        if any(not d.get(k,{}).get("inferred_league_table") for k in ("home_facts","away_facts")):issues.append("Aktuell tabell ej verifierad")
        if any(d.get(k,{}).get("opponent_form_samples",0)<3 for k in ("home_facts","away_facts")):issues.append("Motståndsstyrka otillräcklig")
        if ex.get(number,{}).get("groups",0)<2:issues.append("Expertunderlag otillräckligt")
        sides=tr.get(number,{}).get("sides",{})
        if any(not (sides.get(k,{}).get("absences") or sides.get(k,{}).get("lineup")) for k in ("home","away")):issues.append("Truppstatus delvis eller okänd")
        if any(not sides.get(k,{}).get("lineup") for k in ("home","away")):issues.append("Startelvor ej tillgängliga")
        issues.append("xG/xGA ej verifierat i denna version")
        out.append({"number":number,"home":home,"away":away,"issues":issues,
                    "state":"incomplete" if issues else "complete"})
    teams=[m[s] for m in out for s in ("home","away")]
    return {"schema":SCHEMA,"draw_number":n,"source_snapshot_sha256":snapshot.get("sha256"),
            "observed_at":obs.isoformat(),"reg_close_time":close.isoformat(),"generated_at":now.isoformat(),
            "mode":"prospective" if now<close else "retrospective_diagnostic",
            "matches":out,"league_ok_teams":sum(t["state"]=="ok" for t in teams),
            "fallback_teams":sum(t["fallback_count"]>0 and t["state"]!="ok" for t in teams),
            "complete_matches":sum(m["state"]=="complete" for m in out),
            "freshness_days":MAX_AGE,"conflicts":len(conflicts),
            "warning":"Reservarkivet är ett urval av kupongmatcher, inte komplett ligaform. Kupongdatum är inte matchdatum. Ingen automatisk modelljustering."}

def publish_quality(source_data, public_data, now, snapshots=None, verified_draws=None):
    source_data,public_data=Path(source_data),Path(public_data)
    snap=read(public_data/"latest.json")
    target=public_data/"v36"/"latest.json"
    target.parent.mkdir(parents=True,exist_ok=True)
    try:
        obs=timestamp(snap["observed_at_utc"])
        close=timestamp(snap["reg_close_time"])
        # Do not reconstruct a pre-cutoff report after the draw closed.
        # The closed report is explicitly diagnostic, not a frozen forecast.
        lg=league_rows(source_data,obs.date(),now)
        ar=archive_rows(read(public_data/"history"/"summary.json"),obs.date())
        results={n:read(source_data/"results"/f"{n}.json") for n in (verified_draws or set())}
        ar=link_official_fixtures(ar,snapshots or {},results,obs)
        result=build(snap,read(public_data/"match_insights"/f'{snap["draw_number"]}.json'),
                     lg,ar,now,read(public_data/"v33"/"latest.json"),read(public_data/"v34"/"latest.json"))
        from scripts.v37_alternative import LEAGUES, assess, cache_path, SCHEMA as ALT_SCHEMA
        year=now.year if now.month>=7 else now.year-1
        season=f"{year}-{str(year+1)[-2:]}"
        alternatives=[]
        for code in LEAGUES:
            doc=read(cache_path(source_data,season,code))
            primary=read(source_data/"form"/"leagues"/season/(code+".json"))
            check=assess(doc,primary.get("matches",[]),obs.date().isoformat(),now)
            alternatives.append({"league":code,**check})
        result["official_fixture_links"]=sum("official_scheduled_kickoff" in row for row in ar)
        result["alternative_sources"]=alternatives
        result["alternative_attribution"]="Data: OpenLigaDB (https://www.openligadb.de), ODbL 1.0"
        result["alternative_license"]="https://opendatacommons.org/licenses/odbl/1-0/"

    except (KeyError,ValueError,TypeError,AttributeError):
        result={"schema":SCHEMA,"mode":"unavailable","matches":[],"warning":"Ingen verifierad kupong. Analysen är inte komplett."}
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    return result
