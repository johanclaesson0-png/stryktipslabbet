import unittest,tempfile
from pathlib import Path
from datetime import datetime,timezone,timedelta,date
from scripts.v49_v51_experiment import team_form,league_load,poisson,predictions,make,valid,freeze,evaluate
from scripts.publish import LIVE,RESULT
from scripts.collect import write_json
from scripts.v44_experiment import digest
NOW=datetime(2026,12,12,13,tzinfo=timezone.utc)
OBS=NOW-timedelta(minutes=20)
CLOSE=NOW+timedelta(hours=1)
def group():
    due={};known={};verified={}
    for i,day in enumerate(("2026-11-18","2026-11-24","2026-11-28","2026-12-03","2026-12-09")):
        k=(day,"norwich","club "+str(i))
        due[k]={"date":day,"home":k[1],"away":k[2]}
        known[k]=(2,1)
        verified[k]={"id":str(i),"home":k[1],"away":k[2],"xg_home":1.5,"xg_away":.8}
    return {"due":due,"known":known,"verified":verified,"conflicts":set()}
def snap():
    return {"schema":LIVE,"draw_number":4983,"sha256":"a"*64,"observed_at_utc":OBS.isoformat(),"reg_close_time":CLOSE.isoformat(),
            "matches":[{"number":i,"home":f"Home {i}","away":f"Away {i}","odds":[1.65,4.,6.],"streck":[67,20,13],
                        "match_start":(CLOSE+timedelta(minutes=1)).isoformat()} for i in range(1,14)]}
class ModelTests(unittest.TestCase):
    def test_xg_and_trend(self):
        g=group();x=team_form(g,"norwich",date(2026,12,12))
        self.assertAlmostEqual(x["xg"],1.5)
        self.assertAlmostEqual(x["xga"],.8)
        self.assertAlmostEqual(x["trend"],0.)
    def test_no_skipping_missing_recent_match(self):
        g=group();del g["verified"][max(g["verified"])]
        self.assertIsNone(team_form(g,"norwich",date(2026,12,12)))
    def test_load_scope_and_unknown_result(self):
        g=group();x=league_load(g,"norwich",date(2026,12,12))
        self.assertEqual(x["league_matches_7d"],1)
        self.assertEqual(x["league_matches_14d"],3)
        self.assertIsNone(x["all_competitions_rest"])
        del g["known"][max(g["known"])]
        self.assertIsNone(league_load(g,"norwich",date(2026,12,12)))
    def test_poisson_and_maximum_shift(self):
        p=[.6,.25,.15];q=poisson(1.3,1.3)
        self.assertAlmostEqual(sum(q),1)
        self.assertAlmostEqual(q[0],q[2])
        result=predictions(p,{"xg":.4,"xga":3.},{"xg":3.,"xga":.4},{"league_matches_7d":3},{"league_matches_7d":1},[p,p])
        for v in result.values():
            self.assertAlmostEqual(sum(v),1)
            self.assertLessEqual(max(abs(a-b) for a,b in zip(p,v)),.030000001)
        self.assertLess(result["workload"][0],p[0])
    def test_no_data_exact_market(self):
        p=[.6,.25,.15]
        self.assertTrue(all(v==p for v in predictions(p,None,None,None,None,[p,p]).values()))
    def test_archive_validation_and_tamper(self):
        s=snap();d=make(s,{},None,{},{},[],NOW)
        self.assertTrue(valid(d,s,NOW))
        self.assertTrue(all(m["predictions"]["combined"]==m["market_p"] for m in d["matches"]))
        d["matches"][0]["predictions"]["combined"]=[.4,.3,.3]
        d["report_sha256"]=digest({k:v for k,v in d.items() if k!="report_sha256"})
        self.assertFalse(valid(d,s,NOW))
    def test_after_cutoff_never_frozen(self):
        s=snap()
        with self.assertRaises(ValueError):make(s,{},None,{},{},[],CLOSE)
        d=make(s,{},None,{},{},[],CLOSE,diagnostic=True)
        self.assertFalse(valid(d,s,CLOSE))
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);write_json(p/"site/latest.json",s)
            self.assertFalse(freeze(p/"site",p/"late",NOW,clock=lambda:CLOSE))
            self.assertTrue(freeze(p/"site",p/"data",NOW))
            self.assertFalse(freeze(p/"site",p/"data",NOW))
    def test_evaluate_frozen_only(self):
        s=snap();d=make(s,{},None,{},{},[],NOW)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);write_json(p/"snapshots/4983/s.json",s);write_json(p/"v51/archive/4983.json",d)
            self.assertEqual(evaluate(p,NOW,set())["pending"],1)
            write_json(p/"results/4983.json",{"schema":RESULT,"draw_number":4983,"observed_at_utc":(CLOSE+timedelta(hours=3)).isoformat(),
                        "outcome":"1"*13,"payouts":{"10":1,"11":2,"12":3,"13":4}})
            e=evaluate(p,CLOSE+timedelta(hours=4),{4983})
            self.assertEqual(e["settled"],1)
            self.assertEqual(e["variants"]["combined"]["metrics"]["adjusted_matches"],0)
