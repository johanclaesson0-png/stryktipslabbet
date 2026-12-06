import unittest
from datetime import datetime,timezone
from scripts.v46_v48_depth import parse_csv,parse_schedule,audit_league,rolling_xg,summary
NOW=datetime(2026,12,6,12,tzinfo=timezone.utc)
ODDS="id,kickoff_utc,league,country,home,away,result,void_reason,teams_reversed_after_logging,pin_open_home,pin_open_draw,pin_open_away,pin_close_home,pin_close_draw,pin_close_away\n"
XG="match_id,match_date,league,home_team,away_team,home_score,away_score,result,xg_home,xg_away,shots_total_home,shots_total_away\n"
class DepthTests(unittest.TestCase):
    def test_odds_separate_and_void_reversed_excluded(self):
        raw=ODDS+"1,2026-11-28T15:00:00+00:00,Championship,England,Norwich,Stoke City,1,,0,2,3,4,2.1,3.2,3.9\n"
        raw+="2,2026-11-28T15:00:00+00:00,Championship,England,QPR,Derby,X,,1,2,3,4,2,3,4\n"
        rows,counts=parse_csv(raw.encode(),"odds",NOW)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["league"],"en.2")
        self.assertEqual(rows[0]["away"],"stoke")
        self.assertEqual(rows[0]["closing_odds"],[2.1,3.2,3.9])
        self.assertNotIn("streck",rows[0])
        self.assertEqual(counts["excluded"],1)
    def test_xg_missing_not_zero_and_score_conflict(self):
        raw=XG+"1,2026-11-28,Championship,Norwich,Stoke City,1,1,D,,1.2,10,9\n"
        raw+="2,2026-11-27,Championship,QPR,Derby,3,0,A,1.2,0.2,12,8\n"
        rows,counts=parse_csv(raw.encode(),"xg",NOW)
        self.assertEqual(len(rows),1)
        self.assertIsNone(rows[0]["xg_home"])
        self.assertEqual(counts["excluded"],1)
        self.assertEqual(summary({"rows":rows},"xg")["leagues"]["en.2"]["xg"],0)
    def test_duplicate_rejected(self):
        row="1,2026-11-28,Championship,Norwich,Stoke City,1,1,D,1.1,1.2,10,9\n"
        with self.assertRaises(ValueError):parse_csv((XG+row+row).encode(),"xg",NOW)
    def test_future_and_wrong_league_excluded(self):
        raw=XG+"1,2026-12-06,Championship,Norwich,Stoke City,1,1,D,1.1,1.2,10,9\n"
        raw+="2,2026-11-28,Premier League,Arsenal,Chelsea,1,0,H,1.1,0.2,10,3\n"
        rows,_=parse_csv(raw.encode(),"xg",NOW)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["league"],"en.1")
    def test_schedule_full_round_robin(self):
        names=[f"Club {i}" for i in range(24)]
        lines=["= English Championship 2026/27","▪ Matchday 1","  Sat Aug 15 2026"]
        for h in names:
            for a in names:
                if h!=a:lines.append(f"    15:00  {h} v {a}")
        fixtures=parse_schedule("\n".join(lines),2026,"en.2")
        self.assertEqual(len(fixtures),552)
        with self.assertRaises(ValueError):parse_schedule("\n".join(lines[:-1]),2026,"en.2")
    def test_missing_and_conflicting_schedule(self):
        rows,_=parse_csv((XG+"1,2026-11-28,Championship,Norwich,Stoke City,1,1,D,1.1,1.2,10,9\n").encode(),"xg",NOW)
        old=[{"date":"2026-11-28","home":"Norwich","away":"Stoke","home_goals":1,"away_goals":0}]
        fixtures=[{"date":"2026-11-28","home":"norwich","away":"stoke","score":[1,0]},
                  {"date":"2026-12-05","home":"stoke","away":"norwich","score":None}]
        d=audit_league("en.2",old,rows,fixtures,"2026-12-06")
        self.assertEqual(d["missing_scheduled"],1)
        self.assertEqual(d["primary_conflicts"],1)
        self.assertFalse(d["production_eligible"])
    def test_rolling_xg_strict_cutoff_and_age(self):
        rows=[]
        for i in range(1,7):
            rows.append({"id":str(i),"date":f"2026-11-{20+i}","league":"en.2","home":"norwich","away":f"team {i}","xg_home":1.5,"xg_away":.8})
        self.assertEqual(rolling_xg(rows,"en.2","norwich","2026-11-26")["matches"],5)
        self.assertEqual(rolling_xg(rows,"en.2","norwich","2026-11-26")["xga"],.8)
        self.assertIsNone(rolling_xg(rows,"en.2","norwich","2027-01-01"))
