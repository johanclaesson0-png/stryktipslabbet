"""V95/V96: descriptive coverage, never a forecast input."""
from datetime import date, timedelta
from pathlib import Path
from scripts.collect import write_json
from scripts.v35_quality import read, timestamp
from scripts.v46_v48_depth import cache, team

def championship(data, now):
    data=Path(data)
    season_start=now.year if now.month>=7 else now.year-1
    season=f"{season_start}-{str(season_start+1)[-2:]}"
    cutoff=now.date().isoformat()
    schedule=read(data/"v46_v48"/"en.2-schedule.json")
    t=timestamp(schedule.get("fetched_at"))
    fixtures=schedule.get("fixtures",[]) if (schedule.get("schema")=="v48-fixtures-v1" and schedule.get("season")==season and t and t<=now and now-t<=timedelta(days=3)) else []
    primary=read(data/"form"/"leagues"/season/"en.2.json")
    candidate=cache(data,"xg",now)
    start=f"{season_start}-07-01"
    def key(r):return (r["date"],team(r["home"]),team(r["away"]))
    due={key(r) for r in fixtures if start<=r["date"]<cutoff}
    teams={team(r[s]) for r in fixtures for s in ("home","away")}
    scores={key(r) for r in primary.get("matches",[]) if start<=r["date"]<cutoff}
    xg={key(r) for r in candidate.get("rows",[]) if r.get("league")=="en.2" and start<=r["date"]<cutoff and r.get("xg_home") is not None and r.get("xg_away") is not None}
    teams |= {n for k in scores|xg for n in k[1:]}
    def count(keys,name):return sum(name in k[1:] for k in keys)
    rows=[]
    for name in sorted(teams):
        dates=[k[0] for k in xg if name in k[1:]]
        last=max(dates,default=None)
        age=(now.date()-date.fromisoformat(last)).days if last else None
        rows.append({"team":name,"scheduled_before_today":count(due,name) if fixtures else None,
                     "primary_results":count(scores,name),"candidate_xg_matches":count(xg,name),
                     "xg_latest_date":last,"xg_age_days":age,
                     "xg_status":"unknown" if age is None else "older_than_21_days" if age>21 else "recent_match_recorded"})
    return {"schema":"v95-championship-coverage-v1","generated_at":now.isoformat(),
            "season":season,"schedule_available":bool(fixtures),"teams":rows,
            "scheduled_teams":len({team(r[s]) for r in fixtures for s in ("home","away")}) if fixtures else None,
            "xg_source_time":candidate.get("fetched_at"),"model_effect":0,
            "warning":"Date-based inventory. Due fixtures may be postponed; recent xG does not prove complete coverage or preclose availability."}

def squad(public,now):
    public=Path(public)
    snap=read(public/"latest.json")
    d=read(public/"v34"/"latest.json")
    close=timestamp(snap.get("reg_close_time"));obs=timestamp(snap.get("observed_at_utc"))
    g=timestamp(d.get("generated_at"))
    base={"schema":"v96-squad-evidence-v1","generated_at":now.isoformat(),"draw_number":snap.get("draw_number"),
          "status":"unknown","teams":[],"model_effect":0,
          "warning":"Provider-listed lineups are not confirmed. Missing reports do not mean healthy or available."}
    if not close or not obs or not g or not obs<=g<close or g>now or d.get("schema")!="v34-team-news-public-v1" or d.get("draw_number")!=snap.get("draw_number") or timestamp(d.get("market_observed_at"))!=obs or timestamp(d.get("reg_close_time"))!=close:
        return base
    if len(d.get("matches",[]))!=13:return base
    by={m.get("number"):m for m in snap.get("matches",[])}
    if set(by)!=set(range(1,14)):return base
    for m in d["matches"]:
        n=m.get("number")
        if n not in by or any(m.get(s)!=by[n].get(s) for s in ("home","away")):return base
    if {m.get("number") for m in d["matches"]}!=set(range(1,14)):return base
    rows=[]
    for m in d["matches"]:
        for side in ("home","away"):
            s=m.get("sides",{}).get(side,{})
            if s.get("team")!=m[side]:return base
            lineup=s.get("lineup") or {}
            status=lineup.get("status")
            rows.append({"number":m["number"],"team":s["team"],"lineup":"conflict" if s.get("lineup_conflict") else status if status in ("confirmed","provider_listed") else "unknown",
                         "absence_reports":len(s.get("absences") or []),"absence_conflicts":len(s.get("absence_conflicts") or []),
                         "normal_lineup_window_after_close":m.get("lineup_window_after_cutoff") is True})
    base.update(status="aligned_historical" if now>=close else "aligned_preclose",teams=rows,
                source_snapshot_sha256=snap.get("sha256"),observed_at=obs.isoformat(),reg_close_time=close.isoformat(),
                confirmed_teams=sum(r["lineup"]=="confirmed" for r in rows),
                provider_listed_teams=sum(r["lineup"]=="provider_listed" for r in rows),
                teams_with_absence_reports=sum(r["absence_reports"]>0 for r in rows))
    return base

def publish(data,public,now):
    public=Path(public)
    write_json(public/"v95"/"latest.json",championship(data,now))
    write_json(public/"v96"/"latest.json",squad(public,now))
