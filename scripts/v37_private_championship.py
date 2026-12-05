"""Local Championship file audit. No fetch, no public cache, no data commit."""
import argparse,csv,json
from collections import Counter
from datetime import date,datetime,timezone
from pathlib import Path
from scripts.league_history import key_team
from scripts.collect import write_json
from scripts.v35_quality import read

def compare(csv_path,primary,cutoff):
    season_year=cutoff.year if cutoff.month>=7 else cutoff.year-1
    season=f"{season_year}/{season_year+1}"
    results={}; pairs=set()
    with Path(csv_path).open(encoding="utf-8-sig",newline="") as f:
        for m in csv.DictReader(f):
            if m["Season"]!=season or m["Tier"]!="2" or m["Expunged"]!="0":continue
            d=date.fromisoformat(m["Date"])
            if d>=cutoff:continue
            if d<date(season_year,7,1):raise ValueError("outside season")
            h,a=key_team(m["HomeTeam"]),key_team(m["AwayTeam"])
            hg,ag=int(m["hGoal"]),int(m["aGoal"])
            if not h or not a or h==a or not 0<=hg<=30 or not 0<=ag<=30 or (h,a) in pairs:
                raise ValueError("invalid or duplicate match")
            if m["Score"]!=f"{hg}-{ag}" or m["Result"]!=("H" if hg>ag else "A" if ag>hg else "D"):
                raise ValueError("inconsistent score")
            pairs.add((h,a));results[(d.isoformat(),h,a)]=(hg,ag)
    counts=Counter(t for _,h,a in results for t in (h,a))
    latest={t:max(k[0] for k in results if t in k[1:]) for t in counts}
    old={(m["date"],key_team(m["home"]),key_team(m["away"])):(m["home_goals"],m["away_goals"])
         for m in primary if m["date"]<cutoff.isoformat()}
    missing=sum(k not in results for k in old)
    conflicts=sum(k in results and results[k]!=v for k,v in old.items())
    # No fixture schedule here: do not certify complete coverage.
    return {"season":season,"cutoff_exclusive":cutoff.isoformat(),"results":len(results),"teams":len(counts),
            "latest":max(latest.values(),default=None),"overlap":len(old)-missing,"missing_primary":missing,"conflicts":conflicts,
            "teams_fresh_21d":sum((cutoff-date.fromisoformat(d)).days<=21 for d in latest.values()),
            "min_matches_per_team":min(counts.values(),default=0),"qualified_for_production":False,
            "reason":"No independently verified full fixture schedule; local data only",
            "source":"English Football League Data, compiled and maintained by Sean Elvidge",
            "source_url":"https://github.com/seanelvidge/England-football-results",
            "license":"CC BY 4.0, scope and third-party rights per source LICENCE.md"}

def main():
    p=argparse.ArgumentParser();p.add_argument("csv");args=p.parse_args()
    root=Path(__file__).resolve().parents[1]
    cutoff=datetime.now(timezone.utc).date();y=cutoff.year if cutoff.month>=7 else cutoff.year-1
    primary=read(root/"data"/"form"/"leagues"/f"{y}-{str(y+1)[-2:]}"/"en.2.json")
    d=compare(args.csv,primary.get("matches",[]),cutoff)
    folder=root/"private"/"championship"
    if (root/"private").is_symlink() or not folder.resolve().is_relative_to((root/"private").resolve()):raise ValueError("private output path")
    path=folder/"audit.json"
    if path.is_symlink():raise ValueError("symlink output")
    write_json(path,d)
    print(json.dumps(d,ensure_ascii=False,indent=2))

if __name__=="__main__":main()
