from datetime import datetime,timezone,timedelta
from pathlib import Path
import tempfile
import unittest
from scripts.v175_pitch_probe import shot_totals,private_team_facts,private_lineup
from scripts.v176_private_facts import save_local
NOW=datetime(2026,12,12,7,tzinfo=timezone.utc)
H,A={"id":"t_1","name":"Manchester City"},{"id":"t_2","name":"Chelsea"}
F={"id":"m_1","home_team":H,"away_team":A}
class PrivateFactsTests(unittest.TestCase):
    def test_observed_xg_and_missing(self):
        doc={"match_id":"m_1","periods":[{"period":"FirstHalf","shots":[{"id":"s_1","team_id":"t_1","expected_goals":.15}]},{"period":"SecondHalf","shots":[{"id":"s_2","team_id":"t_2","expected_goals":.42}]}]}
        totals=shot_totals(doc,F)
        self.assertAlmostEqual(totals["t_1"],.15)
        self.assertIsNone(shot_totals(dict(doc,periods=[]),F))
        rows=[(NOW-timedelta(days=i+1),dict(F,id="m_"+str(i+1),score_home=1,score_away=0)) for i in range(5)]
        facts=private_team_facts(rows,"t_1",{"m_1":totals})
        self.assertEqual(facts["points_last5"],15)
        self.assertEqual(facts["observed_xg_matches"],1)
        self.assertIsNone(facts["recent"][1]["observed_xg_for"])
        self.assertEqual(facts["recent"][0]["observed_xg_against"],.42)
    def test_lineup_separate_prediction(self):
        xi=[{"player_id":"p_"+str(i),"name":"Player "+str(i)} for i in range(11)]
        doc={"match_id":"m_1","home_team":H,"away_team":A,"home":{"confirmed":False,"lineup_type":"lastStarting11","starters":xi}}
        self.assertEqual(private_lineup(doc,F,"home")["status"],"provider_predicted")
        self.assertIsNone(private_lineup(doc,F,"away"))
        self.assertIsNone(private_lineup(dict(doc,match_id="m_2"),F,"home"))
    def test_no_repo_output(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);repo=root/"repo";repo.mkdir()
            with self.assertRaises(ValueError):save_local({"draw_number":1},repo/"data",repo)
            target=save_local({"draw_number":1},root/"private",repo)
            self.assertTrue(target.is_file())
