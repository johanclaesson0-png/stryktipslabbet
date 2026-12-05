import tempfile,unittest,csv
from datetime import datetime,timezone,timedelta,date
from pathlib import Path
from unittest.mock import patch
from scripts.v40_learning import audit_draw,summarize,build
from scripts.v38_v39_review import review
from scripts.v38_local_ai import packet,validate,run
from scripts.v37_private_championship import compare
NOW=datetime(2026,12,6,12,tzinfo=timezone.utc)
OBS=NOW-timedelta(days=1,hours=1)
CLOSE=OBS+timedelta(hours=4)

def base():
    return {"draw_number":4982,"observed_at_utc":OBS.isoformat(),"reg_close_time":CLOSE.isoformat(),
            "source_snapshot_sha256":"a"*64,"matches":[{"number":i,"home":f"Home {i}","away":f"Away {i}","p":[.58,.23,.19],"streck":[68,20,12]} for i in range(1,14)],
            "systems":[{"key":"balanserad","choices":["1"]*13,"cost":1}]}

def result():
    return {"draw_number":4982,"observed_at_utc":(CLOSE+timedelta(hours=5)).isoformat(),
            "outcome":"X"+"1"*12,"payouts":{"10":1,"11":2,"12":3,"13":4}}

class LearningTests(unittest.TestCase):
    def test_correct_and_missed_spikes(self):
        d=audit_draw(base(),result(),{},{},NOW)
        self.assertEqual(len(d["rows"]),13)
        self.assertFalse(d["rows"][0]["covered"])
        self.assertTrue(d["rows"][1]["covered"])
        self.assertEqual(d["balanced"]["max_correct"],12)
        self.assertEqual(d["balanced"]["paid"],3)
        s=summarize(d["rows"],"crowd_over_5")
        self.assertEqual(s["misses"],1)
        self.assertAlmostEqual(s["expected_misses"],5.46,places=4)
        self.assertEqual(s["model_effect"],0)
        self.assertEqual(s["sample_status"],"small_sample")
    def test_no_future_or_wrong_result(self):
        for r in ({**result(),"draw_number":999},{**result(),"observed_at_utc":OBS.isoformat()},{**result(),"observed_at_utc":(NOW+timedelta(hours=1)).isoformat()}):
            with self.assertRaises(ValueError):audit_draw(base(),r,{},{},NOW)
    def test_empty_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=build(Path(tmp),NOW,set())
        self.assertEqual(d["draws"],0)
        self.assertEqual(d["mode"],"retrospective_exploratory")
        self.assertEqual(d["model_effect"],0)

class PrivateTests(unittest.TestCase):
    def test_local_roles_only_and_evidence_validation(self):
        r=review(base(),{},{},{},{},{},NOW)
        rows=packet(r)
        self.assertEqual(len(rows),13)
        findings=[{"number":m["number"],"evidence_ids":[m["evidence"][0]["id"]],"comment":"Kontrollera underlaget","needs_review":True} for m in rows]
        self.assertEqual(len(validate({"findings":findings},rows)),13)
        bad=[dict(f) for f in findings];bad[0]["evidence_ids"]=["2:r0"]
        with self.assertRaises(ValueError):validate({"findings":bad},rows)
        calls=[]
        def local(model,role,rows):
            calls.append(role);return findings
        d=run(r,"local-test",NOW,caller=local)
        self.assertEqual(len(calls),3)
        self.assertEqual(d["model_effect"],0)
        self.assertTrue(all(x["status"]=="ok" for x in d["roles"].values()))
    def test_championship_file_is_local_and_not_qualified(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"source.csv"
            p.write_text("Date,Season,HomeTeam,AwayTeam,Score,hGoal,aGoal,Division,Tier,Result,Expunged\n2026-11-28,2026/2027,Norwich City,Stoke City,2-2,2,2,Championship,2,D,0\n2026-12-06,2026/2027,Stoke City,Norwich City,1-0,1,0,Championship,2,H,0\n")
            d=compare(p,[{"date":"2026-11-28","home":"Norwich","away":"Stoke","home_goals":2,"away_goals":2}],date(2026,12,6))
            self.assertEqual(d["results"],1)
            self.assertEqual(d["overlap"],1)
            self.assertFalse(d["qualified_for_production"])
