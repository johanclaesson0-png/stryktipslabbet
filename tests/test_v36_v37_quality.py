import json
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from scripts.v36_v37_quality import canonical, league_rows, archive_rows, reconcile, build
from scripts.league_history import read_db, key_team
from scripts.feature_model import fresh_form

NOW=datetime(2026,12,5,11,tzinfo=timezone.utc)
CUT=NOW.date()
def game(d,h,a,hg=1,ag=0,source="league",draw=4978):
    return {"date":d,"home":h,"away":a,"hg":hg,"ag":ag,
            "source":source,**({"draw":draw} if source=="coupon" else {})}

class TestV36V37(unittest.TestCase):
    def setUp(self):
        self.snap={"draw_number":4982,"observed_at_utc":"2026-12-05T10:46:58+00:00",
                   "reg_close_time":"2026-12-05T14:59:00+00:00","sha256":"a"*64,
                   "matches":[{"number":i,"home":"Bournemouth" if i==6 else f"Home {i}",
                               "away":"Hull" if i==6 else f"Away {i}"} for i in range(1,14)]}
    def test_exact_aliases(self):
        self.assertEqual(key_team("Hull"),key_team("Hull City"))
        self.assertEqual(canonical("Hull"),canonical("Hull City"))
        self.assertNotEqual(canonical("Manchester City"),canonical("Manchester United"))
    def test_existing_cached_league_file_rekeyed(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"form/leagues/2026-27/en.1.json"
            p.parent.mkdir(parents=True)
            p.write_text(json.dumps({"schema":"stryktipslabbet-league-results-v1",
                "season":"2026-27","league":"en.1","fetched_at_utc":NOW.isoformat(),
                "matches":[{"date":"2026-09-19","home":"newcastle united","away":"hull city",
                            "home_goals":2,"away_goals":1}]}))
            self.assertEqual(read_db(Path(tmp))[0][0]["away"],"hull")
            self.assertEqual(league_rows(Path(tmp),CUT,NOW)[0]["away"],"hull city")
    def test_reject_future_league_fetch(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"form/leagues/2026-27/en.1.json"
            p.parent.mkdir(parents=True)
            p.write_text(json.dumps({"schema":"stryktipslabbet-league-results-v1",
                "league":"en.1","fetched_at_utc":"2026-12-06T00:00:00+00:00","matches":[]}))
            self.assertEqual(league_rows(Path(tmp),CUT,NOW),[])
    def test_archive_date_and_score_filter(self):
        m={"home":"Arsenal","away":"Hull","score_home":1,"score_away":0,
           "outcome":"1","played_consistent":True}
        doc={"schema":"stryktipslabbet-five-years-v1","archive":[
            {"draw":4978,"date":"2026-11-07","matches":[m]*13},
            {"draw":4982,"date":"2026-12-05","matches":[m]*13},
            {"draw":4981,"date":"2026-12-01","matches":[m]*13},
            {"draw":4977,"date":"2026-10-31","matches":[{**m,"played_consistent":False}]*13}]}
        rows=archive_rows(doc,CUT)
        self.assertEqual({m["draw"] for m in rows},{4978})
        self.assertEqual(len(reconcile([],rows)[1]),1)
    def test_duplicate_draw_date_not_exact_match_date(self):
        league=[game("2026-09-13","hull city","chelsea",2,2)]
        archive=[game("2026-09-12","hull city","chelsea",2,2,"coupon")]
        self.assertEqual(len(reconcile(league,archive)[1]),0)
    def test_conflicting_scores_excluded(self):
        a=game("2026-09-13","hull city","chelsea",2,2)
        b={**a,"hg":3}
        lg,rs,conflicts=reconcile([a,b],[])
        self.assertEqual(lg,[])
        self.assertEqual(len(conflicts),1)
    def test_conflicting_reserve_removed(self):
        a=game("2026-09-12","hull city","chelsea",2,2,"coupon")
        b={**a,"hg":3}
        self.assertEqual(reconcile([],[a,b])[1],[])
    def test_hull_fallback_and_stale_villa_pattern(self):
        league=[game("2026-09-19","newcastle united","hull city",2,1)]
        archive=[game("2026-11-07","arsenal","hull city",1,0,"coupon")]
        d=build(self.snap,{},league,archive,NOW)
        hull=d["matches"][5]["away"]
        self.assertEqual(hull["state"],"stale")
        self.assertEqual(hull["league_age_days"],77)
        self.assertEqual(hull["fallback_count"],1)
        self.assertEqual(hull["fallback_last10"][0]["date_kind"],"draw_date")
        self.assertEqual(d["complete_matches"],0)
        self.assertEqual(len(d["matches"]),13)
    def test_freshness_guard(self):
        self.assertFalse(fresh_form({"last_match_date":"2026-09-19","last5":{"n":5}},"2026-12-05"))
        self.assertFalse(fresh_form({"last_match_date":"2026-12-01","last5":{"n":4}},"2026-12-05"))
        self.assertTrue(fresh_form({"last_match_date":"2026-12-01","last5":{"n":5}},"2026-12-05"))
        self.assertFalse(fresh_form({"last_match_date":"2026-12-06","last5":{"n":5}},"2026-12-05"))
    def test_closed_report_not_preclose(self):
        d=build(self.snap,{},[],[],datetime(2026,12,5,20,tzinfo=timezone.utc))
        self.assertEqual(d["mode"],"retrospective_diagnostic")
