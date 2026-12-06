import tempfile,unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path
from unittest.mock import patch
from scripts.collect import write_json
from scripts.publish import LIVE,RESULT
from scripts.v43_inventory import inventory
from scripts.v44_experiment import make,valid,freeze,digest
from scripts.v45_evaluation import assess,build

NOW=datetime(2026,12,12,13,tzinfo=timezone.utc)
OBS=NOW-timedelta(minutes=20)
CLOSE=NOW+timedelta(hours=1)

def snapshot():
    return {"schema":LIVE,"draw_number":4983,"sha256":"a"*64,"observed_at_utc":OBS.isoformat(),"reg_close_time":CLOSE.isoformat(),
            "matches":[{"number":i,"home":f"Home {i}","away":f"Away {i}","odds":[1.65,4.0,6.0],"streck":[67,20,13]} for i in range(1,14)]}

def official():
    return {"schema":RESULT,"draw_number":4983,"observed_at_utc":(CLOSE+timedelta(hours=3)).isoformat(),
            "outcome":"X"+"1"*12,"payouts":{"10":1,"11":2,"12":3,"13":4}}

def prior(n,delay=False):
    obs=OBS-timedelta(days=7*(4983-n))
    return {"draw":n,"observed":obs.isoformat(),"close":(obs+timedelta(hours=1)).isoformat(),
            "result_seen":(OBS+timedelta(minutes=1) if delay else obs+timedelta(hours=5)).isoformat(),
            "rows":[{"p":[.6,.25,.15],"actual":"X","favorite":"1","group":"movement","form":"home"} for _ in range(13)]}

class EvidenceTests(unittest.TestCase):
    def test_inventory_does_not_invent_odds(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);write_json(p/"snapshots/4983/snapshot.json",snapshot())
            history={"schema":"stryktipslabbet-five-years-v1","archive":[{"draw":4700,"matches":[{}]*13}]}
            d=inventory(p,history,NOW,set())
            self.assertEqual(d["history_matches"],13)
            self.assertEqual(d["counts"]["locked_odds_streck"],1)
            self.assertEqual(d["counts"]["verified_settlement"],0)
            self.assertEqual(d["xg_verified_matches"],0)
    def test_baseline_and_exact_frozen_hash(self):
        s=snapshot();d=make(s,{},{},[],NOW)
        self.assertTrue(valid(d,s,NOW))
        self.assertEqual(d["status"],"baseline_only")
        self.assertEqual(d["matches"][0]["market_p"],d["matches"][0]["predictions"]["form"])
        d["matches"][0]["predictions"]["form"]=[.2,.3,.5]
        self.assertFalse(valid(d,s,NOW))
    def test_training_is_only_earlier_settled_draws(self):
        s=snapshot();prior_rows=[prior(n) for n in range(4977,4982)]+[prior(4982,True)]
        def features(base,*args):
            return [{"number":m["number"],"favorite":"1","group":"movement","form":"home"} for m in base["matches"]]
        with patch("scripts.v44_experiment.features",side_effect=features):
            d=make(s,{},{},prior_rows,NOW)
        self.assertEqual(len(d["training"]),5)
        self.assertNotIn(4982,[r["draw"] for r in d["training"]])
        self.assertEqual(d["status"],"experimental")
        self.assertTrue(valid(d,s,NOW))
    def test_reject_outside_window(self):
        for t in (NOW-timedelta(hours=2),CLOSE-timedelta(minutes=29),CLOSE):
            with self.assertRaises(ValueError):make(snapshot(),{},{},[],t)
    def test_freeze_once_and_no_late_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);write_json(p/"site/latest.json",snapshot())
            self.assertFalse(freeze(p/"site",p/"late",NOW,set(),clock=lambda:CLOSE))
            self.assertTrue(freeze(p/"site",p/"source",NOW,set()))
            self.assertFalse(freeze(p/"site",p/"source",NOW,set()))
            self.assertFalse(freeze(p/"site",p/"other",CLOSE,set()))
    def test_score_frozen_and_reject_late_result(self):
        s=snapshot();d=make(s,{},{},[],NOW);later=CLOSE+timedelta(hours=4)
        scores=assess(d,s,official(),later)
        self.assertEqual(len(scores["form"]["rows"]),13)
        self.assertFalse(any(r["changed"] for r in scores["form"]["rows"]))
        with self.assertRaises(ValueError):assess(d,s,official(),CLOSE)
        with self.assertRaises(ValueError):assess(d,{**s,"sha256":"b"*64},official(),later)
    def test_evaluation_pending_then_settled(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);s=snapshot();d=make(s,{},{},[],NOW)
            write_json(p/"v44/archive/4983.json",d)
            write_json(p/"snapshots/4983/s.json",s)
            write_json(p/"results/4983.json",official())
            self.assertEqual(build(p,NOW,set())["pending_draws"],1)
            e=build(p,CLOSE+timedelta(hours=4),{4983})
            self.assertEqual(e["settled_draws"],1)
            self.assertEqual(e["variants"]["form"]["metrics"]["adjusted_matches"],0)
            self.assertEqual(e["variants"]["form"]["status"],"insufficient_evidence")
            self.assertEqual(e["variants"]["form"]["market_paid"],e["variants"]["form"]["candidate_paid"])
    def test_even_rehashed_changed_prediction_rejected(self):
        s=snapshot();d=make(s,{},{},[],NOW)
        d["matches"][0]["predictions"]["form"]=[.2,.3,.5]
        d["report_sha256"]=digest({k:v for k,v in d.items() if k!="report_sha256"})
        self.assertFalse(valid(d,s,NOW))
