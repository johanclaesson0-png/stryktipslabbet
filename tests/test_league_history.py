import unittest
from datetime import datetime, timedelta, timezone
from tests.test_solo import sample, NOW
from scripts.analyze import create_analysis
from scripts.league_history import key_team, parse_source, team_form, build_features, result_for, read_nationals, live_replacement, update_leagues, DATA_SCHEMA

class LeagueHistoryTests(unittest.TestCase):
    def test_aliases(self):
        self.assertEqual(key_team("Manchester U"), key_team("Manchester United FC"))
        self.assertEqual(key_team("Brighton"), key_team("Brighton & Hove Albion FC"))
        self.assertEqual(key_team("Queens Park Rangers"), key_team("QPR"))
        self.assertNotEqual(key_team("Bristol City"), key_team("Bristol Rovers"))
        self.assertEqual(key_team("West Ham"), key_team("West Ham United FC"))
        self.assertNotEqual(key_team("West Ham"), key_team("West Bromwich Albion"))

    def test_west_ham_alias_reads_existing_form(self):
        db=[{"date":"2026-11-09","home":"west ham united","away":"bristol city","home_goals":2,"away_goals":1},
            {"date":"2026-11-13","home":"west ham united","away":"bristol city","home_goals":0,"away_goals":4}]
        f=team_form("West Ham","2026-11-13",db,"home")
        self.assertEqual(f["canonical_name"],"west ham united")
        self.assertEqual(f["last5"]["n"],1)
        self.assertEqual(f["last5"]["points_per_game"],3)
        self.assertEqual(f["last_match_date"],"2026-11-09")

    def test_parse_only_known_finished_matches(self):
        doc={"matches":[
          {"date":"2026-11-%02d"%(i+1),"team1":"Manchester United FC","team2":"AFC Bournemouth",
           "score":{"ft":[1,0]}} for i in range(20)
        ] + [{"date":"2026-12-01","team1":"A","team2":"B","score":{}}]}
        out=parse_source(doc,"2026-27","en.1",NOW)
        self.assertEqual(len(out["matches"]),20)
        self.assertEqual(out["matches"][0]["home"],"manchester united")
        self.assertTrue(all(x["date"]!="2026-12-01" for x in out["matches"]))

    def test_live_archive_preserves_known_fixtures_and_scores(self):
        from copy import deepcopy
        rows=[{"date":"2026-09-10","home":f"Club {i}","away":f"Other {i}","home_goals":2,"away_goals":1} for i in range(20)]
        old={"schema":DATA_SCHEMA,"season":"2026-27","league":"en.2","matches":rows}
        new=deepcopy(old)
        new["matches"].append({"date":"2026-10-10","home":"New Club","away":"Other Club","home_goals":1,"away_goals":1})
        self.assertEqual(live_replacement(old,new,"2026-27","en.2",NOW),("updated",1))
        self.assertEqual(live_replacement(old,old,"2026-27","en.2",NOW),("unchanged",0))
        changed=deepcopy(new);changed["matches"][0]["home_goals"]=3
        self.assertEqual(live_replacement(old,changed,"2026-27","en.2",NOW),("rejected",0))
        missing=deepcopy(new);missing["matches"].pop(0)
        self.assertEqual(live_replacement(old,missing,"2026-27","en.2",NOW),("rejected",0))
        duplicate=deepcopy(new);duplicate["matches"].append({**rows[0],"date":"2026-10-12"})
        with self.assertRaises(ValueError):live_replacement(old,duplicate,"2026-27","en.2",NOW)
        future=deepcopy(new);future["matches"][-1]["date"]="2027-01-01"
        with self.assertRaises(ValueError):live_replacement(old,future,"2026-27","en.2",NOW)

    def test_rejected_refresh_preserves_cache_and_records_attempt(self):
        import json,tempfile
        from pathlib import Path
        from unittest.mock import patch,MagicMock
        from scripts.collect import write_json
        rows=[{"date":"2026-09-10","home":f"Club {i}","away":f"Other {i}","home_goals":2,"away_goals":1} for i in range(20)]
        old={"schema":DATA_SCHEMA,"season":"2026-27","league":"en.2","fetched_at_utc":(NOW-timedelta(days=2)).isoformat(),"matches":rows}
        incoming={"matches":[{"date":m["date"],"team1":m["home"],"team2":m["away"],"score":{"ft":[3 if i==0 else 2,1]}} for i,m in enumerate(rows)]}
        response=MagicMock()
        response.__enter__.return_value.read.return_value=json.dumps(incoming).encode()
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);dest=p/"form/leagues/2026-27/en.2.json";write_json(dest,old)
            with patch("scripts.league_history.SOURCES",{"2026-27":["en.2"]}),patch("scripts.league_history.urlopen",return_value=response) as fetch,patch("scripts.league_history.time.sleep"):
                self.assertEqual(update_leagues(p,NOW),1)
                self.assertEqual(json.loads(dest.read_text()),old)
                d=json.loads((p/"form/fetch_receipts/2026-27/en.2.json").read_text())
                self.assertEqual(d["status"],"rejected")
                self.assertEqual(d["received_matches"],20)
                self.assertEqual(update_leagues(p,NOW+timedelta(minutes=30)),0)
                self.assertEqual(fetch.call_count,1)

    def test_national_aliases_and_neutral_ground(self):
        self.assertEqual(key_team("Sverige"),key_team("Sweden"))
        self.assertEqual(key_team("Bosnien & Hercegovina"),key_team("Bosnia and Herzegovina"))
        self.assertEqual(key_team("Nordirland"),key_team("Northern Ireland"))
        self.assertEqual(key_team("Irland"),key_team("Republic of Ireland"))
        game={"date":"2026-10-02","home":"ukraine","away":"northern ireland",
              "home_goals":0,"away_goals":3,"neutral":True}
        r=result_for("northern ireland",game)
        self.assertEqual(r["venue"],"neutral")
        sample=read_nationals(__import__("pathlib").Path(__file__).resolve().parents[1] /
                              "data" / "form" / "national_team_results.csv")
        self.assertGreater(len(sample),6000)
        sweden=team_form("Sverige","2026-11-13",sample,"home")
        self.assertGreater(sweden["last5"]["n"],3)

    def test_no_today_or_future_results_in_form(self):
        db=[
          {"date":"2026-11-09","home":"manchester united","away":"arsenal","home_goals":2,"away_goals":1},
          {"date":"2026-11-12","home":"arsenal","away":"manchester united","home_goals":4,"away_goals":0},
          {"date":"2026-11-13","home":"manchester united","away":"arsenal","home_goals":10,"away_goals":0},
          {"date":"2026-11-14","home":"manchester united","away":"arsenal","home_goals":10,"away_goals":0},
        ]
        form=team_form("Manchester U","2026-11-13",db,"home")
        self.assertEqual(form["last5"]["n"],2)
        self.assertEqual(form["last5"]["goals_for_per_game"],1)
        self.assertEqual(form["venue5"]["n"],1)
        self.assertEqual(form["venue5"]["goals_for_per_game"],2)

    def test_missing_team_is_explicit(self):
        a=create_analysis(sample())
        db=[{"date":"2026-11-09","home":"liverpool","away":"chelsea","home_goals":2,"away_goals":0}]
        features=build_features(a,db,1,created=NOW+timedelta(minutes=1))
        self.assertEqual(len(features["matches"]),13)
        self.assertEqual(features["missing_matches"],13)
        self.assertLess(features["created_at_utc"],features["reg_close_time"])
        self.assertEqual(features["cutoff_date_exclusive"],"2026-11-12")

    def test_stale_form_never_counts_as_current_coverage(self):
        a=create_analysis(sample())
        def games(days):
            return [{"date":(NOW-timedelta(days=i)).date().isoformat(),"home":"home 1","away":"away 1","home_goals":1,"away_goals":0} for i in days]
        old=build_features(a,games(range(40,45)),1,created=NOW+timedelta(minutes=1))
        self.assertEqual(old["historical_complete_matches"],1)
        self.assertEqual(old["complete_matches"],0)
        self.assertEqual(old["matches"][0]["home_quality"]["state"],"stale")
        self.assertEqual(old["matches"][0]["coverage"],"saknas")
        current=build_features(a,games(range(1,6)),1,created=NOW+timedelta(minutes=1))
        self.assertEqual(current["complete_matches"],1)
        self.assertEqual(current["matches"][0]["home_quality"]["state"],"current")
        self.assertEqual(current["freshness_gate_version"],"v36-21-days")
        partial=build_features(a,games(range(1,5)),1,created=NOW+timedelta(minutes=1))
        self.assertEqual(partial["complete_matches"],0)
        self.assertEqual(partial["matches"][0]["home_quality"]["state"],"insufficient")

    def test_result_for_team_away(self):
        game={"date":"2026-10-01","home":"team a","away":"team b","home_goals":0,"away_goals":3}
        r=result_for("team b",game)
        self.assertEqual(r["points"],3)
        self.assertEqual(r["gf"],3)
        self.assertEqual(r["venue"],"away")

    def test_reject_post_close_form_creation(self):
        a=create_analysis(sample())
        with self.assertRaises(ValueError):
            build_features(a,[],0,created=NOW+timedelta(days=1))

if __name__=="__main__":
    unittest.main()
