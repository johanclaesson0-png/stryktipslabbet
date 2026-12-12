"""V175: bounded read-only PitchAPI coverage probe, not a production collector.

Only aggregate diagnostic counts are printed. No payload, key, player names,
provider IDs or predictions are written. No network without explicit opt-in.
Reference: https://pitchapi.dev/openapi.json and https://pitchapi.dev/terms
"""
import argparse
from datetime import datetime, timedelta, timezone
import json
import math
import os
from pathlib import Path
import re
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError
from scripts.league_history import key_team
from scripts.publish import instant, valid_snapshot

BASE = "https://api.pitchapi.dev/v1/"
LEAGUES = {"Premier League", "Championship", "League One", "League Two"}
LIMIT = 160
SCHEMA = "v175-pitch-coverage-probe-v1"

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise HTTPError(req.full_url, code, "Redirect refused", headers, fp)

def ident(value, prefix):
    return isinstance(value, str) and bool(re.fullmatch(prefix+r"_[A-Za-z0-9]{1,60}", value))

def team(item):
    if not isinstance(item, dict) or not ident(item.get("id"), "t") or not isinstance(item.get("name"), str):
        raise ValueError("invalid team")
    name = key_team(item["name"])
    if not name: raise ValueError("invalid name")
    return item["id"], name

def as_time(value):
    return instant(value).astimezone(timezone.utc)

def teams(match):
    h,a=team(match["home_team"]),team(match["away_team"])
    if h[0]==a[0] or h[1]==a[1]:raise ValueError("ambiguous team")
    return h,a

class Client:
    def __init__(self,key,transport=None):
        if not key:raise ValueError("key required")
        self.key=key; self.transport=transport;self.calls=0;self.blocked=False
        self.opener=build_opener(NoRedirect())
    def get(self,path,params=None):
        if self.blocked:raise ValueError("source authorization or quota blocked")
        if self.calls>=LIMIT:raise ValueError("probe budget exhausted")
        if not re.fullmatch(r"(date/\d{4}-\d{2}-\d{2}|leagues/l_[A-Za-z0-9]{1,60}/matches|matches/m_[A-Za-z0-9]{1,60}/(lineups|shots))",path):
            raise ValueError("unexpected path")
        self.calls+=1
        if self.transport:
            envelope=self.transport(path,params or {})
        else:
            url=BASE+path+("?"+urlencode(params) if params else "")
            req=Request(url,headers={"X-API-KEY":self.key,"Accept":"application/json","User-Agent":"Stryktipslabbet-source-coverage/175"})
            try:
                with self.opener.open(req,timeout=15) as response:
                    if response.status!=200 or response.geturl()!=url:raise ValueError("response status")
                    raw=response.read(2_000_001)
            except HTTPError as exc:
                if exc.code in (401,403,429):self.blocked=True
                raise
            if len(raw)>2_000_000:raise ValueError("oversized response")
            envelope=json.loads(raw)
        if not isinstance(envelope,dict) or envelope.get("error") or not isinstance(envelope.get("data"),dict):
            raise ValueError("invalid envelope")
        return envelope["data"]

def match_fixture(coupon,items):
    """Match exact canonical sides, kickoff, league and unique ID. No fuzzy choice."""
    expected=(key_team(coupon["home"]),key_team(coupon["away"]))
    start=as_time(coupon["match_start"]);matches=[]
    for f in items:
        try:
            if not ident(f["id"],"m") or f.get("status")!="not_started" or as_time(f["time_utc"])!=start:continue
            if (f.get("score_home") is not None or f.get("score_away") is not None):continue
            if f["league"]["name"] not in LEAGUES or not ident(f["league"]["id"],"l"):continue
            h,a=teams(f)
            if (h[1],a[1])==expected:matches.append(f)
        except (KeyError,ValueError,TypeError,AttributeError,OverflowError):continue
    return matches[0] if len(matches)==1 else None

def recent_results(doc,fixture,team_id,season,now):
    if doc.get("league",{}).get("id")!=fixture["league"]["id"] or doc["league"].get("season")!=season:raise ValueError("league season mismatch")
    rows=doc.get("matches")
    if not isinstance(rows,list) or len(rows)>1200:raise ValueError("invalid results")
    cutoff=now.date();found=[];seen=set();days=set()
    for f in rows:
        try:
            h,a=teams(f)
            if team_id not in (h[0],a[0]):continue
            if not ident(f["id"],"m"):raise ValueError("bad fixture id")
            at=as_time(f["time_utc"])
            if at>=now or at.date()>=cutoff:continue
            if f.get("status") not in ("finished","full_time","FT","ended"):continue
            if not all(type(f.get(k)) is int and 0<=f[k]<=30 for k in ("score_home","score_away")):continue
            if f["id"] in seen or at.date() in days:raise ValueError("duplicate match or day")
            seen.add(f["id"]);days.add(at.date());found.append((at,f))
        except (KeyError,TypeError,AttributeError,OverflowError):raise ValueError("bad result identity")
    found.sort(key=lambda t:t[0],reverse=True)
    return found[:5] if len(found)>=5 and 0<(cutoff-found[0][0].date()).days<=21 else []

def shot_totals(doc,fixture):
    """Presence of valid shot xG on both sides, not proof of full event capture."""
    if doc.get("match_id")!=fixture["id"]:return None
    try:
        h,a=teams(fixture);allowed={h[0],a[0]}
        periods=doc["periods"]
        if not isinstance(periods,list) or not periods:return None
        ids=set();observed=set();period_names=set();totals={tid:0.0 for tid in allowed}
        for p in periods:
            name=p["period"]
            if name not in ("FirstHalf","SecondHalf") or name in period_names:return None
            period_names.add(name)
            if not isinstance(p["shots"],list):return None
            for shot in p["shots"]:
                sid=shot["id"];tid=shot["team_id"];x=shot["expected_goals"]
                if not ident(sid,"s") or sid in ids or tid not in allowed or type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=1:return None
                ids.add(sid);observed.add(tid);totals[tid]+=x
        return totals if observed==allowed and period_names=={"FirstHalf","SecondHalf"} else None
    except (KeyError,TypeError,ValueError,AttributeError):return None

def has_xg(doc,fixture):
    return shot_totals(doc,fixture) is not None

def private_team_facts(recent,tid,shots):
    """Five dated results and sums of *observed* shot xG; never impute missing data."""
    if len(recent)!=5:return None
    facts=[]
    for at,f in recent:
        h,a=teams(f)
        if tid not in (h[0],a[0]):raise ValueError("team mismatch")
        home=tid==h[0];opponent=a if home else h
        gf,ga=(f["score_home"],f["score_away"]) if home else (f["score_away"],f["score_home"])
        totals=shots.get(f["id"])
        facts.append({"date":at.date().isoformat(),"venue":"home" if home else "away",
                      "opponent":opponent[1],"goals_for":gf,"goals_against":ga,
                      "outcome":"V" if gf>ga else "F" if gf<ga else "O",
                      "observed_xg_for":round(totals[tid],3) if totals is not None else None,
                      "observed_xg_against":round(totals[opponent[0]],3) if totals is not None else None})
    return {"recent":facts,"form_last5":"".join(f["outcome"] for f in reversed(facts)),
            "points_last5":sum(3 if f["outcome"]=="V" else 1 if f["outcome"]=="O" else 0 for f in facts),
            "observed_xg_matches":sum(f["observed_xg_for"] is not None for f in facts)}

def private_lineup(doc,fixture,side):
    try:
        if doc.get("match_id")!=fixture["id"] or teams(doc)!=teams(fixture):return None
        row=doc[side];confirmed=row.get("confirmed");players=row["starters"]
        if type(confirmed) is not bool or not isinstance(players,list) or len(players)!=11:return None
        ids=[p.get("player_id") for p in players];names=[p.get("name") for p in players]
        if not all(ident(i,"p") for i in ids) or len(set(ids))!=11:return None
        if not all(isinstance(n,str) and 0<len(n.strip())<=180 and not any(ord(ch)<32 for ch in n) for n in names):return None
        label=row.get("lineup_type")
        return {"status":"provider_confirmed" if confirmed else "provider_predicted",
                "prediction_type":label[:100] if not confirmed and isinstance(label,str) else None,
                "starters":[n.strip() for n in names]}
    except (KeyError,TypeError,ValueError,AttributeError):return None

def lineups(doc,fixture):
    try:
        if doc.get("match_id")!=fixture["id"] or teams(doc)!=teams(fixture):return (0,0)
        counts=[0,0]
        for side in ("home","away"):
            row=doc[side];confirmed=row.get("confirmed");players=row["starters"]
            if type(confirmed) is not bool or not isinstance(players,list) or len(players)!=11:continue
            ids=[p.get("player_id") for p in players]
            if not all(ident(i,"p") for i in ids) or len(set(ids))!=11:continue
            counts[0 if confirmed else 1]+=1
        return tuple(counts)
    except (KeyError,TypeError,ValueError,AttributeError):return (0,0)

def probe(snap,client,now,clock=lambda:datetime.now(timezone.utc),private_rows=None):
    if not valid_snapshot(snap,now):raise ValueError("invalid official coupon")
    close=as_time(snap["reg_close_time"])
    if not now<close or now-as_time(snap["observed_at_utc"])>timedelta(minutes=60):raise ValueError("stale or closed official coupon")
    # Default result is aggregate only. Explicit local-only caller can supply a private list.
    result={"schema":SCHEMA,"status":"observed_partial","draw_number":snap["draw_number"],
            "checked_at":now.isoformat(),"matched_fixtures":0,"form_teams":0,
            "xg_teams_five_games":0,"confirmed_lineup_teams":0,"predicted_lineup_teams":0,
            "injuries":"not_in_documented_contract","errors":0,"calls":0,"model_effect":0}
    season=str(close.year if close.month>=7 else close.year-1)+"/"+str(close.year+1 if close.month>=7 else close.year)
    names=[key_team(m[side]) for m in snap["matches"] for side in ("home","away")]
    if len(set(names))!=26 or not all(names) or any(as_time(m["match_start"])<close for m in snap["matches"]):raise ValueError("ambiguous coupon teams or kickoff")
    dates={as_time(m["match_start"]).date().isoformat() for m in snap["matches"]}
    if len(dates)>4:raise ValueError("unexpected date span")
    def get(path,params=None):
        if clock()>=close:raise ValueError("cutoff reached")
        try:return client.get(path,params)
        except (HTTPError,OSError,ValueError,TypeError,KeyError):
            result["errors"]+=1
            return {}
    days={d:get("date/"+d,{"status":"upcoming"}) for d in sorted(dates)}
    archives={};shots={};used=set()
    private_by_number={}
    if private_rows is not None:
        if private_rows:raise ValueError("private sink must be empty")
        for m in snap["matches"]:
            row={"number":m["number"],"home":m["home"],"away":m["away"],"kickoff":m["match_start"],"home_facts":None,"away_facts":None,"home_lineup":None,"away_lineup":None}
            private_rows.append(row);private_by_number[m["number"]]=row
    for m in snap["matches"]:
        if clock()>=close:break
        d=as_time(m["match_start"]).date().isoformat();doc=days[d];items=doc.get("matches",[])
        if doc.get("date")!=d or not isinstance(items,list):continue
        fixture=match_fixture(m,items)
        if not fixture or fixture["id"] in used:continue
        used.add(fixture["id"]);result["matched_fixtures"]+=1
        l=fixture["league"]["id"]
        if l not in archives:archives[l]=get("leagues/"+l+"/matches",{"season":season,"status":"played"})
        for side,(tid,name) in zip(("home","away"),teams(fixture)):
            try:recent=recent_results(archives[l],fixture,tid,season,now)
            except (ValueError,KeyError,TypeError,AttributeError):result["errors"]+=1;continue
            if not recent:continue
            result["form_teams"]+=1
            for _,f in recent:
                mid=f["id"]
                if mid not in shots:shots[mid]=shot_totals(get("matches/"+mid+"/shots"),f)
            if all(shots[f["id"]] is not None for _,f in recent):result["xg_teams_five_games"]+=1
            if private_rows is not None:private_by_number[m["number"]][side+"_facts"]=private_team_facts(recent,tid,shots)
        doc=get("matches/"+fixture["id"]+"/lineups")
        if clock()<close:
            confirmed,predicted=lineups(doc,fixture)
            result["confirmed_lineup_teams"]+=confirmed;result["predicted_lineup_teams"]+=predicted
            if private_rows is not None:
                for side in ("home","away"):private_by_number[m["number"]][side+"_lineup"]=private_lineup(doc,fixture,side)
    if client.blocked:result["status"]="authorization_or_quota_blocked"
    elif not result["matched_fixtures"]:result["status"]="no_verified_matches"
    result["calls"]=client.calls
    result["completed_at"]=clock().isoformat()
    return result

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--outdir",default="data");args=parser.parse_args()
    key=os.getenv("PITCHAPI_KEY")
    now=datetime.now(timezone.utc)
    if not key or os.getenv("PITCHAPI_RESEARCH_APPROVED")!="1":
        print(json.dumps({"schema":SCHEMA,"checked_at":now.isoformat(),"status":"key_missing" if not key else "research_not_approved","calls":0,"model_effect":0}));return
    try:
        snap=json.loads((Path(args.outdir)/"latest.json").read_text())
        report=probe(snap,Client(key),now)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):
        report={"schema":SCHEMA,"status":"unavailable_or_stale","checked_at":now.isoformat(),"model_effect":0}
    print(json.dumps(report,ensure_ascii=False))
if __name__=="__main__":main()
