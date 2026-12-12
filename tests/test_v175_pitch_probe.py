from datetime import datetime,timezone,timedelta
from copy import deepcopy
import unittest
from scripts.v175_pitch_probe import Client,match_fixture,recent_results,has_xg,lineups
NOW=datetime(2026,12,12,7,tzinfo=timezone.utc)
def team(i,n):return {"id":"t_"+str(i),"name":n}
H,A=team(1,"Manchester City"),team(2,"Chelsea")
F={"id":"m_1","league":{"id":"l_1","name":"Premier League"},"home_team":H,"away_team":A,
   "time_utc":"2026-12-12T17:30:00Z","status":"not_started","score_home":None,"score_away":None}
M={"home":"Manchester City","away":"Chelsea","match_start":"2026-12-12T18:30:00+01:00"}
class PitchCoverageTests(unittest.TestCase):
    def test_exact_identity(self):
        self.assertEqual(match_fixture(M,[F]),F)
        self.assertIsNone(match_fixture(M,[F,F]))
        self.assertIsNone(match_fixture(M,[dict(F,time_utc="2026-12-12T16:30:00Z")]))
        self.assertIsNone(match_fixture(M,[dict(F,status="finished")]))
        self.assertIsNone(match_fixture(M,[dict(F,home_team=A,away_team=H)]))
    def test_results_latest_five(self):
        rows=[dict(F,id="m_"+str(i+2),status="finished",score_home=1,score_away=0,
              time_utc=(NOW-timedelta(days=i+1)).isoformat()) for i in range(6)]
        doc={"league":{"id":"l_1","season":"2026/2027"},"matches":rows}
        self.assertEqual(len(recent_results(doc,F,"t_1","2026/2027",NOW)),5)
        with self.assertRaises(ValueError):recent_results(doc,F,"t_1","2025/2026",NOW)
        with self.assertRaises(ValueError):recent_results(dict(doc,matches=rows+[rows[0]]),F,"t_1","2026/2027",NOW)
        self.assertEqual(recent_results(dict(doc,matches=rows[:4]),F,"t_1","2026/2027",NOW),[])
    def test_xg_positive_observations_not_empty(self):
        doc={"match_id":"m_1","periods":[{"period":"FirstHalf","shots":[{"id":"s_1","team_id":"t_1","expected_goals":.15}]},
             {"period":"SecondHalf","shots":[{"id":"s_2","team_id":"t_2","expected_goals":.42}]}]}
        self.assertTrue(has_xg(doc,F))
        self.assertFalse(has_xg(dict(doc,match_id="m_2"),F))
        self.assertFalse(has_xg(dict(doc,periods=[]),F))
        bad=deepcopy(doc);bad["periods"][1]["shots"][0]["expected_goals"]=None
        self.assertFalse(has_xg(bad,F))
        bad=deepcopy(doc);bad["periods"][1]["shots"][0]["id"]="s_1"
        self.assertFalse(has_xg(bad,F))
    def test_lineup_status_and_identity(self):
        xi=[{"player_id":"p_"+str(i)} for i in range(11)]
        doc={"match_id":"m_1","home_team":H,"away_team":A,"home":{"confirmed":True,"starters":xi},"away":{"confirmed":False,"starters":xi}}
        self.assertEqual(lineups(doc,F),(1,1))
        self.assertEqual(lineups(dict(doc,away_team=H),F),(0,0))
        self.assertEqual(lineups(dict(doc,home={"confirmed":True,"starters":xi[:10]}),F),(0,1))
    def test_strict_envelope_and_paths(self):
        client=Client("dummy",lambda p,q:{"data":{}})
        self.assertEqual(client.get("date/2026-12-12",{"status":"upcoming"}),{})
        with self.assertRaises(ValueError):client.get("https://elsewhere.test/")
        with self.assertRaises(ValueError):Client("dummy",lambda p,q:{"error":{"code":"UNAUTHORIZED"}}).get("date/2026-12-12")
        client.blocked=True
        with self.assertRaises(ValueError):client.get("date/2026-12-12")
        client.blocked=False
        client.calls=160
        with self.assertRaises(ValueError):client.get("date/2026-12-12")
