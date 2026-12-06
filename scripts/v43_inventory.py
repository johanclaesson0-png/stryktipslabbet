"""V43: inventory usable evidence, not reconstructed historical odds."""
from collections import defaultdict
from pathlib import Path
from scripts.v19_evaluation import choose_report,pick_locked_snapshot
from scripts.v40_learning import pick_source
from scripts.v42_validation import records
from scripts.match_insights import validate as validate_insights
from scripts.v35_quality import timestamp,read
from scripts.collect import write_json

SCHEMA="v43-evidence-inventory-v1"

def settled_records(data,now,draws):
    rows=[]
    for n in sorted(set(draws)):
        candidate=choose_report(Path(data),n,now)
        if not candidate:continue
        _,base,official=candidate
        try:
            i=pick_source(Path(data),"match_insights",base,now,("source_observed_at_utc",))
            m=pick_source(Path(data),"market_moves",base,now,("observed_at_utc",))
            rows.append(records(base,official,i,m,now))
        except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError):continue
    return rows

def inventory(data,history,now,verified_draws):
    data=Path(data)
    archive=history.get("archive",[]) if history.get("schema")=="stryktipslabbet-five-years-v1" else []
    historical={r["draw"]:r for r in archive if type(r.get("draw")) is int and len(r.get("matches",[]))==13}
    candidates=set(historical)|set(verified_draws)
    # Include real snapshot folders even if the historical results archive ends earlier.
    candidates.update(int(p.name) for p in (data/"snapshots").glob("*") if p.is_dir() and p.name.isdigit())
    counts=defaultdict(int);leagues=defaultdict(lambda:{"teams":0,"fresh_form_teams":0,"stale_teams":0,"five_matches":0,"opponent_data_teams":0})
    rows=[]
    for n in sorted(candidates):
        snap=pick_locked_snapshot(data,n,now)
        candidate=choose_report(data,n,now) if n in verified_draws else None
        row={"draw":n,"result_archive":n in historical,"locked_odds_streck":bool(snap),
             "verified_settlement":bool(candidate),"matched_insights":False,"matched_movement":False,
             "fresh_form_teams":0,"adjusted_form_matches":0,"xg_verified_matches":0}
        if candidate:
            _,base,official=candidate
            i=pick_source(data,"match_insights",base,now,("source_observed_at_utc",))
            m=pick_source(data,"market_moves",base,now,("observed_at_utc",))
            if not validate_insights(i,base):i={}
            row["matched_insights"]=bool(i);row["matched_movement"]=bool(m)
            try:
                rec=records(base,official,i,m,now)
                row["adjusted_form_matches"]=sum(x["form"] is not None for x in rec["rows"])
            except (ValueError,KeyError,TypeError,AttributeError,ArithmeticError):pass
            for match in i.get("matches",[]):
                for side in ("home_facts","away_facts"):
                    f=match[side];games=f.get("last10_matches") or []
                    # Competition is last recorded league, not proof of the coupon's competition.
                    league=games[0].get("league","unknown") if games else "unknown"
                    b=leagues[league];b["teams"]+=1
                    age=f.get("days_since_last_match_at_observation")
                    fresh=type(age) is int and 0<age<=21 and len(games)>=5
                    b["fresh_form_teams"]+=fresh;b["stale_teams"]+=type(age) is int and age>21
                    b["five_matches"]+=len(games)>=5
                    b["opponent_data_teams"]+=f.get("opponent_form_samples",0)>=3
                    row["fresh_form_teams"]+=fresh
        for k in ("result_archive","locked_odds_streck","verified_settlement","matched_insights","matched_movement"):
            counts[k]+=int(row[k])
        rows.append(row)
    return {"schema":SCHEMA,"generated_at":now.isoformat(),"draws_scanned":len(candidates),
            "history_draws":len(historical),"history_matches":sum(len(r["matches"]) for r in historical.values()),
            "counts":dict(counts),"fresh_form_teams":sum(r["fresh_form_teams"] for r in rows),
            "adjusted_form_matches":sum(r["adjusted_form_matches"] for r in rows),
            "xg_verified_matches":0,"xg_status":"not_integrated","league_coverage":dict(leagues),
            "draws":rows,"model_effect":0,
            "warning":"Arkivresultat är inte odds. Ligagrupper är senaste registrerade tävling per lagobservation, inte verifierad tävling för historiska kupongmatcher. Inga nya källor importerade."}

def publish(data,public_data,now,verified_draws):
    p=Path(public_data)
    d=inventory(data,read(p/"history"/"summary.json"),now,verified_draws)
    write_json(p/"v43"/"latest.json",d)
    return d
