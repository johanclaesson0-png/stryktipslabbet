import unittest,math,tempfile
from pathlib import Path
from scripts.v70_v72_evidence import distribution,gap_codes,gap_summary,error_patterns,model_status
from scripts.collect import write_json

class EvidenceTests(unittest.TestCase):
    def test_single_row_binomial(self):
        d=distribution([[.5,.3,.2]]*13,["1"]*13)
        self.assertAlmostEqual(d["best_at_least"]["13"],.5**13)
        self.assertAlmostEqual(d["best_at_least"]["12"],14*.5**13)
        self.assertEqual(d["best_exact"],d["expected_rows_exact"])
    def test_full_cover(self):
        d=distribution([[.5,.3,.2]]*13,["1X2"]*13)
        self.assertAlmostEqual(d["best_at_least"]["13"],1)
        self.assertAlmostEqual(d["expected_rows_exact"][13],1)
        self.assertAlmostEqual(d["expected_rows_exact"][12],26)
        self.assertAlmostEqual(sum(d["expected_rows_exact"]),3**13)
    def test_partial_cover(self):
        d=distribution([[.6,.25,.15]]*13,["1X"]*13)
        self.assertAlmostEqual(d["best_at_least"]["13"],.85**13)
        self.assertAlmostEqual(sum(d["expected_rows_exact"]),2**13)
        self.assertGreater(d["expected_rows_exact"][12],d["best_exact"][12])
    def test_invalid_choices(self):
        with self.assertRaises(ValueError):distribution([[.6,.25,.15]]*13,["11"]*13)
    def test_gaps_deduplicate_and_no_causal_claim(self):
        codes=gap_codes(["A: fryst form saknas eller är för gammal","B: fryst form saknas eller är för gammal","Expertunderlag otillräckligt"])
        self.assertEqual(codes,["experts","form"])
        d=gap_summary([{"gap_categories":codes,"covered":False,"spike":True,"first_grid_pp":3}])
        self.assertEqual(d["form"]["reported_gap"]["failed_spikes"],1)
        self.assertEqual(d["movement"]["not_reported"]["matches"],1)
    def test_outcome_totals_and_empty(self):
        rows=[{"market_p":[.6,.25,.15],"actual":"X","favorite":"1","favorite_missed":True,"market_miss_probability":.4,"spike":True,"covered":False}]
        d=error_patterns(rows)
        self.assertEqual(d["outcomes"]["X"]["actual"],1)
        self.assertAlmostEqual(d["outcomes"]["X"]["observed_minus_expected"],.75)
        self.assertEqual(d["favorites"]["1"]["misses"],1)
        self.assertIsNone(error_patterns([])["outcomes"]["X"]["binary_brier"])
    def test_no_scores_no_improvement(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            write_json(p/"v66/latest.json",{"schema":"v66-model-register-v1","models":[{"mode":"prospective","state":"no_test_data","market_brier":None,"candidate_brier":None}]})
            d=model_status(p)[0]
            self.assertIsNone(d["brier_gain"])
            self.assertEqual(d["next_step"],"collect_frozen_adjusted_forecasts")
