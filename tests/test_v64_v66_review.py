import tempfile,unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path
from scripts.v64_v66_review import spike_review,replay,combinations,register
from scripts.collect import write_json
from scripts.analyze import create_analysis
from scripts.publish import LIVE
NOW=datetime(2026,12,6,12,tzinfo=timezone.utc)
def snap():
    close=NOW-timedelta(days=1)
    return {"schema":LIVE,"draw_number":4982,"sha256":"a"*64,"observed_at_utc":(close-timedelta(hours=2)).isoformat(),
        "reg_close_time":close.isoformat(),"matches":[{"number":i,"home":f"Club {i}","away":f"Other {i}","odds":[1.65,4.,6.],"streck":[67,20,13]} for i in range(1,14)]}
class ReviewTests(unittest.TestCase):
    def test_spike_gaps_not_probability_penalty(self):
        b=create_analysis(snap())
        rr={"matches":[{"number":m["number"],"flags":[],"gaps":["missing"]} for m in b["matches"]]}
        rows=spike_review(b,rr)
        self.assertTrue(rows)
        self.assertTrue(all(x["review_required"] and x["model_effect"]==0 for x in rows))
    def test_replay_no_data_is_market_and_equal_cost(self):
        s=snap();b=create_analysis(s)
        o={"outcome":"1"*13,"payouts":{"10":1,"11":2,"12":3,"13":4}}
        r=replay(s,b,o,{})
        self.assertEqual(r["mode"],"retrospective_later_sources")
        self.assertEqual(r["metrics"]["combined"]["adjusted"],0)
        for v in r["systems"].values():
            self.assertEqual(v["market"],v["candidate"])
            self.assertEqual(v["market_paid"],v["candidate_paid"])
    def test_combinations_missing_is_not_negative(self):
        row={"draw":4982,"favorite":"1","market_miss_probability":.4,"favorite_missed":True,
             "flags":["crowd_over_5","crowd_market_divergence"],"gaps":[]}
        missing={**row,"flags":[],"gaps":["Verifierad oddsrörelse saknas"]}
        other={**row,"flags":[]}
        r=combinations([{"rows":[row,missing,other]}])
        x=r["crowd_over_and_divergence"]
        self.assertEqual(x["positive"]["matches"],1)
        self.assertEqual(x["other_with_source"]["matches"],1)
        self.assertIsNone(r["h2h_and_divergence"]["other_with_source"])
    def test_register_never_promotes_missing_or_retrospective(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            write_json(p/"v45/latest.json",{"variants":{"a":{"metrics":None},"b":{"metrics":{"matches":13,"draws":1,"adjusted_matches":0}}}})
            write_json(p/"v42/latest.json",{"variants":{"c":{"metrics":{"matches":400,"draws":40,"adjusted_matches":400},"adjusted_only_metrics":{"draws":40}}}})
            rows=register(p)
            self.assertEqual([x["state"] for x in rows],["no_test_data","baseline_only","insufficient_evidence"])
