from datetime import datetime,timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from scripts.collect import write_json
from scripts.v100_v102_review import build

NOW=datetime(2026,12,6,20,tzinfo=timezone.utc)

class ReviewTests(unittest.TestCase):
    def test_missing_evidence_is_unknown(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)
            d=build(p,p,NOW)
            self.assertIsNone(d["evidence"]["prospective_variants"])
            self.assertIsNone(d["evidence"]["verified_settled_draws"])
            self.assertEqual(d["model_effect"],0)

    def test_populations_stay_distinct(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)
            write_json(p/"v43/latest.json",{"history_draws":260,"counts":{"locked_odds_streck":5,"verified_settlement":4}})
            write_json(p/"v66/latest.json",{"models":[{"mode":"prospective","matches":13,"adjusted_matches":0},
                {"mode":"prospective","matches":0,"adjusted_matches":0},{"mode":"retrospective","matches":40,"adjusted_matches":20}]})
            d=build(p,p,NOW)["evidence"]
            self.assertEqual(d["historical_result_draws"],260)
            self.assertEqual(d["locked_odds_draws"],5)
            self.assertEqual(d["verified_settled_draws"],4)
            self.assertEqual(d["prospective_variants"],2)
            self.assertEqual(d["variants_with_test_matches"],1)
            self.assertEqual(d["variants_with_adjusted_matches"],0)
