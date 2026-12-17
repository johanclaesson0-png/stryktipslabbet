import json, tempfile, unittest
from datetime import date
from pathlib import Path

from scripts.league_history import key_team
from scripts.p1_fingerprint import build_post, build_pre
from scripts.p2_strength_backtest import features


class FingerprintTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)
        self.matches = [{"number": n, "home": f"H{n}", "away": f"A{n}", "odds": [2, 3, 4],
                         "streck": [50, 30, 20], "p": [.46, .31, .23]} for n in range(1, 14)]
        self.write("analysis/1.json", {"observed_at_utc": "2026-01-03T10:00:00+00:00",
                                       "reg_close_time": "2026-01-03T14:59:00+00:00", "matches": self.matches})

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, doc):
        path = self.data / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(doc), encoding="utf-8")

    def test_layer_created_after_close_is_rejected(self):
        self.write("v181/coverage/1.json", {"checked_at": "2026-01-03T16:00:00+00:00", "matches": []})
        pre = build_pre(self.data, 1)
        self.assertEqual(pre["layer_status"]["experts"], "rejected_not_before_close")
        self.assertIsNone(pre["matches"][0]["experts"])
        self.assertIsNone(pre["matches"][0]["xg"])

    def test_outcome_is_only_in_post(self):
        self.write("results/1.json", {"draw_number": 1, "outcome": "1X21X21X21X21",
                                      "observed_at_utc": "2026-01-04T03:00:00+00:00"})
        pre = build_pre(self.data, 1)
        self.assertNotIn("outcome", json.dumps(pre))
        self.assertEqual(build_post(self.data, pre)["matches"][1]["outcome"], "X")


class StrengthTests(unittest.TestCase):
    def match(self, day, hg, ag):
        return {"date": date(2026, 1, day), "season": "2025/2026", "tier": 1,
                "home": "A", "away": "B", "hg": hg, "ag": ag}

    def test_features_ignore_own_and_later_results(self):
        a = features([self.match(1, 1, 0), self.match(8, 5, 0)])
        b = features([self.match(1, 1, 0), self.match(8, 0, 5)])
        self.assertEqual(a[1]["f"], b[1]["f"])

    def test_coupon_short_name_meets_league_name(self):
        self.assertEqual(key_team("Tottenham"), key_team("Tottenham Hotspur"))


if __name__ == "__main__":
    unittest.main()
