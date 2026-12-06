import unittest
from datetime import datetime,timezone,timedelta,date
from unittest.mock import patch
from scripts.v42_validation import fresh_adjusted,fit,predict,walk_forward,compare_systems,MAX_SHIFT
from scripts.analyze import optimize

def sample(n,delay=0,actual="X"):
    obs=datetime(2026,1,1,tzinfo=timezone.utc)+timedelta(days=n*7)
    return {"draw":n,"observed":obs.isoformat(),"close":(obs+timedelta(hours=1)).isoformat(),
            "result_seen":(obs+timedelta(hours=4,days=delay)).isoformat(),
            "rows":[{"p":[.60,.25,.15],"actual":actual,"favorite":"1","group":"movement","form":"home"} for _ in range(13)],
            "payouts":{"10":1,"11":2,"12":3,"13":4}}

class ValidationTests(unittest.TestCase):
    def test_warmup_and_no_false_gain(self):
        d=walk_forward([sample(n) for n in range(1,5)],"indicators")
        self.assertIsNone(d["metrics"])
        self.assertEqual(d["warmup_draws"],4)
        self.assertEqual(d["equal_cost_total"],0)
    def test_fit_and_bound(self):
        d=fit([sample(n) for n in range(1,6)],"indicators")
        self.assertIn("1:movement",d)
        self.assertLessEqual(max(abs(v) for v in d["1:movement"]),MAX_SHIFT+1e-10)
        p=[.6,.25,.15];q=predict(p,d["1:movement"])
        self.assertAlmostEqual(sum(q),1)
        self.assertGreater(q[1],p[1])
        self.assertEqual(predict(p,None),p)
    def test_future_results_not_used(self):
        rounds=[sample(n) for n in range(1,6)]+[sample(6,delay=20),sample(7)]
        with patch("scripts.v42_validation.fit",wraps=fit) as called:
            d=walk_forward(rounds,"indicators")
        self.assertEqual(d["metrics"]["draws"],2)
        self.assertEqual([x["draw"] for x in called.call_args_list[-1].args[0]],list(range(1,6)))
    def test_test_result_does_not_change_fit(self):
        rounds=[sample(n) for n in range(1,6)]
        with patch("scripts.v42_validation.fit",wraps=fit) as f:
            walk_forward(rounds+[sample(6,actual="1")],"form")
            first=f.call_args.args[0]
            walk_forward(rounds+[sample(6,actual="2")],"form")
            self.assertEqual(first,f.call_args.args[0])
    def test_identical_cost(self):
        p=[[.6,.25,.15]]*13;q=[[.2,.3,.5]]*13
        d=compare_systems(p,q,"1"*13,{"10":1,"11":2,"12":3,"13":4})
        self.assertEqual(d["cost"],optimize(p)[0])
        self.assertTrue(d["changed"])
        self.assertEqual(d["market"]["max_correct"],13)
    def test_adjusted_form_freshness(self):
        g=[{"date":f"2026-11-{n}","opponent":f"Club {n}","points":3,"opponent_pre_form_ppg":2} for n in (30,25,20,15,10)]
        self.assertAlmostEqual(fresh_adjusted({"last10_matches":g},date(2026,12,5)),3.25)
        self.assertIsNone(fresh_adjusted({"last10_matches":g},date(2027,1,1)))
        self.assertIsNone(fresh_adjusted({"last10_matches":[g[0]]*5},date(2026,12,5)))
    def test_duplicate_draw_rejected(self):
        with self.assertRaises(ValueError):walk_forward([sample(1),sample(1)],"form")
