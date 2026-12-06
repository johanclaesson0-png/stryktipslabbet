import unittest,tempfile,math
from datetime import datetime,timezone,timedelta
from pathlib import Path
from scripts.v61_v63_outcomes import variants,draw_target,systems,make,valid,freeze,evaluate
from scripts.v44_experiment import digest
from scripts.collect import write_json
from scripts.publish import LIVE,RESULT
NOW=datetime(2026,12,12,13,tzinfo=timezone.utc)
OBS=NOW-timedelta(minutes=20)
CLOSE=NOW+timedelta(hours=1)

def snap():
    return {"schema":LIVE,"draw_number":4983,"sha256":"a"*64,"observed_at_utc":OBS.isoformat(),"reg_close_time":CLOSE.isoformat(),
            "matches":[{"number":i,"home":f"Club {i}","away":f"Other {i}","odds":[1.65,4.,6.],"streck":[67,20,13]} for i in range(1,14)]}
def evidence():
    return {"league_n":200,"league_draws":60,"home_venue":{"n":10,"draws":6},"away_venue":{"n":10,"draws":5},
            "home_strength":{"rating":1400,"recent_adjusted_form":-.2},"away_strength":{"rating":1600,"recent_adjusted_form":.2}}
class OutcomesTests(unittest.TestCase):
    def test_draw_shrinkage_and_ratio(self):
        p=[.6,.25,.15];e=evidence()
        self.assertAlmostEqual(draw_target(e),.425)
        q=variants(p,e)["draw"]
        self.assertGreater(q[1],p[1]);self.assertAlmostEqual(q[0]/q[2],p[0]/p[2])
    def test_direction_keeps_draw(self):
        p=[.6,.25,.15];q=variants(p,evidence())["direction"]
        self.assertEqual(q[1],p[1]);self.assertLess(q[0],p[0]);self.assertGreater(q[2],p[2])
    def test_limits_and_no_data(self):
        p=[.6,.25,.15]
        self.assertTrue(all(q==p for q in variants(p,None).values()))
        for q in variants(p,evidence()).values():
            self.assertAlmostEqual(sum(q),1)
            self.assertLessEqual(max(abs(x-y) for x,y in zip(p,q)),.030000001)
        self.assertIsNone(draw_target({**evidence(),"home_venue":None}))
    def test_exact_cost_and_equal_baseline(self):
        p=[.6,.25,.15]
        rows=[{"market_p":p,"predictions":variants(p,evidence())} for _ in range(13)]
        for budget,d in systems(rows).items():
            self.assertLessEqual(d["cost"],int(budget))
            self.assertEqual(math.prod(map(len,d["market"])),d["cost"])
            self.assertEqual(math.prod(map(len,d["candidate"])),d["cost"])
        for d in systems([{"market_p":p,"predictions":variants(p,None)}]*13).values():
            self.assertEqual(d["market"],d["candidate"])
    def test_archive_and_tamper(self):
        s=snap();d=make(s,{},NOW)
        self.assertTrue(valid(d,s,NOW))
        d["matches"][0]["predictions"]["draw"]=[.3,.4,.3]
        d["report_sha256"]=digest({k:v for k,v in d.items() if k!="report_sha256"})
        self.assertFalse(valid(d,s,NOW))
    def test_freeze_once_and_late_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);write_json(p/"site/latest.json",snap())
            self.assertFalse(freeze(p/"site",p/"late",NOW,clock=lambda:CLOSE))
            self.assertTrue(freeze(p/"site",p/"data",NOW))
            self.assertFalse(freeze(p/"site",p/"data",NOW))
        with self.assertRaises(ValueError):make(snap(),{},CLOSE)
    def test_official_evaluation_and_same_cost(self):
        s=snap();d=make(s,{},NOW)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);write_json(p/"v63/archive/4983.json",d);write_json(p/"snapshots/4983/s.json",s)
            self.assertEqual(evaluate(p,NOW,set())["pending"],1)
            write_json(p/"results/4983.json",{"schema":RESULT,"draw_number":4983,"observed_at_utc":(CLOSE+timedelta(hours=3)).isoformat(),
                         "outcome":"1"*13,"payouts":{"10":1,"11":2,"12":3,"13":4}})
            e=evaluate(p,CLOSE+timedelta(hours=4),{4983})
            self.assertEqual(e["settled"],1)
            self.assertEqual(e["variants"]["combined"]["metrics"]["adjusted_matches"],0)
            for x in e["equal_cost"].values():self.assertEqual(x["market_paid"],x["candidate_paid"])
