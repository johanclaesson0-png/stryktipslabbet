import itertools
import unittest
from unittest.mock import patch
import json, re, shutil, subprocess
from pathlib import Path
from scripts.v22_rows import (top_rows, exact_coverage, validate_rows, row_index, value_scores,
    value_rows, settle_value, VALUE_FIRST_DRAW,
    upset_candidates, settle_upsets)
from math import prod

class V22Tests(unittest.TestCase):
    def setUp(self):
        self.ps=[[.6,.25,.15],[.4,.35,.25],[.2,.3,.5],[.5,.25,.25]]
        self.all_rows=["".join(r) for r in itertools.product("1X2",repeat=4)]
    def mass(self,r):
        return prod(p["1X2".index(c)] for p,c in zip(self.ps,r))
    def test_top_k_matches_exhaustive(self):
        expect=sorted(self.all_rows,key=lambda r:(-self.mass(r),r))[:17]
        actual=top_rows(self.ps,17)
        self.assertAlmostEqual(sum(map(self.mass,expect)),sum(map(self.mass,actual)),12)
        self.assertEqual(len(set(actual)),17)
    def test_coverage_matches_exhaustive(self):
        rows=top_rows(self.ps,9)
        got=exact_coverage(rows,self.ps)
        for k in range(1,5):
            expect=sum(self.mass(r) for r in self.all_rows if
                max(sum(a==b for a,b in zip(r,s)) for s in rows)>=k)
            self.assertAlmostEqual(got[str(k)],expect,9)
    def test_duplicates_and_bad_signs_rejected(self):
        for rows in (["1"*13]*2,["0"*13],["1"*12],[]):
            with self.assertRaises(ValueError):validate_rows(rows)
    def test_index_order(self):
        self.assertEqual([row_index(r) for r in self.all_rows],list(range(81)))
    def test_budget(self):
        with self.assertRaises(ValueError):top_rows(self.ps,1801)

    def frozen(self):
        return json.loads(Path("data/v22/4985.json").read_text(encoding="utf-8"))
    def test_value_scores_favour_underbet_sign(self):
        q=value_scores([.4,.3,.3],[60,25,15])
        self.assertAlmostEqual(sum(q),1)
        self.assertGreater(q[2],q[1])
        self.assertGreater(q[1],q[0])
        for a,b in zip(value_scores([.5,.3,.2],[50,30,20]),[.5,.3,.2]):self.assertAlmostEqual(a,b)
        with self.assertRaises(ValueError):value_scores([.5,.3,.2],[0,0,0])
    def test_value_rule_is_not_applied_backwards(self):
        report=self.frozen()
        self.assertLess(report["draw_number"],VALUE_FIRST_DRAW)
        with self.assertRaises(ValueError):settle_value(report,{})
    def test_value_settlement_from_locked_draw(self):
        report=dict(self.frozen(),draw_number=VALUE_FIRST_DRAW)
        result=dict(json.loads(Path("data/results/4985.json").read_text(encoding="utf-8")),draw_number=VALUE_FIRST_DRAW)
        with patch("scripts.v22_rows.valid_result",return_value=True):out=settle_value(report,result)
        self.assertEqual([(s["id"],s["cost"],s["best"]) for s in out["systems"]],[("likely",1728,8),("value",1728,8)])
    @unittest.skipUnless(shutil.which("node"),"node saknas")
    def test_page_selects_same_rows_and_coverage(self):
        report=self.frozen()
        core=re.search(r"/\*rows-core\*/(.*?)/\*end-rows-core\*/",Path("v22-radoptimering.html").read_text(encoding="utf-8"),re.S).group(1)
        js=core+"""const m=JSON.parse(require('fs').readFileSync(0,'utf8'));const ps=m.map(x=>x.market_p);
        const a=topRows(ps,1728),b=topRows(m.map(x=>valueScores(x.market_p,x.streck,1)),1728);
        console.log(JSON.stringify({u:upsetCandidates(m),a,b,ca:coverage(a,ps),f:rowFile(a)}))"""
        out=json.loads(subprocess.run(["node","-e",js],input=json.dumps(report["matches"]),capture_output=True,text=True,check=True).stdout)
        ps=[m["market_p"] for m in report["matches"]]
        likely=top_rows(ps,1728)
        self.assertEqual(set(out["a"]),set(likely))
        self.assertEqual(set(out["b"]),set(value_rows(report["matches"])))
        for k,v in exact_coverage(likely,ps).items():self.assertAlmostEqual(out["ca"][k],v,8)
        self.assertEqual([(u["number"],u["sign"]) for u in out["u"]],[(u["number"],u["sign"]) for u in upset_candidates(report["matches"])])
        lines=out["f"].split("\r\n")
        self.assertEqual((lines[0],len(lines)),("Stryktipset",1730))
        self.assertRegex(lines[1],r"^E(,[1X2]){13}$")

    def test_upset_profile_limits(self):
        def pick(p,s):return [c["sign"] for c in upset_candidates([{"number":1,"market_p":p,"streck":s}])]
        self.assertEqual(pick([.5,.25,.25],[60,20,20]),["2"])
        self.assertEqual(pick([.25,.25,.5],[20,20,60]),["1"])
        self.assertEqual(pick([.6,.26,.14],[70,18,12]),[])
        self.assertEqual(pick([.5,.25,.25],[70,15,15]),[])
        self.assertEqual(pick([.5,.25,.25],[50,25,25]),[])
    def test_upset_settlement_only_from_locked_draw(self):
        report=self.frozen()
        with self.assertRaises(ValueError):settle_upsets(report,{})
        report["draw_number"]=VALUE_FIRST_DRAW
        result=dict(json.loads(Path("data/results/4985.json").read_text(encoding="utf-8")),draw_number=VALUE_FIRST_DRAW)
        with patch("scripts.v22_rows.valid_result",return_value=True):out=settle_upsets(report,result)
        self.assertEqual((len(out["candidates"]),out["hits"]),(11,4))
