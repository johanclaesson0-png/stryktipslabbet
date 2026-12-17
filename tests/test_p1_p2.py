import importlib.util, json, tempfile, unittest
from datetime import date, datetime, timezone
from pathlib import Path

from scripts import form_elvidge
from scripts.league_history import key_team
from scripts.p1_fingerprint import build_post, build_pre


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


@unittest.skipUnless(importlib.util.find_spec("numpy") and importlib.util.find_spec("scipy"),
                     "forskningstestet kräver numpy och scipy, som produktionen inte installerar")
class StrengthTests(unittest.TestCase):
    def match(self, day, hg, ag):
        return {"date": date(2026, 1, day), "season": "2025/2026", "tier": 1,
                "home": "A", "away": "B", "hg": hg, "ag": ag}

    def test_features_ignore_own_and_later_results(self):
        from scripts.p2_strength_backtest import features
        a = features([self.match(1, 1, 0), self.match(8, 5, 0)])
        b = features([self.match(1, 1, 0), self.match(8, 0, 5)])
        self.assertEqual(a[1]["f"], b[1]["f"])

    def test_coupon_short_name_meets_league_name(self):
        self.assertEqual(key_team("Tottenham"), key_team("Tottenham Hotspur"))



class ElvidgeFormTests(unittest.TestCase):
    now = datetime(2026, 12, 17, 12, tzinfo=timezone.utc)

    def rows(self, data, primary):
        rows = [{"league": "en.3", "date": "2026-12-12", "home": f"h{i}", "away": f"a{i}", "score": [1, 0]}
                for i in range(20)]
        form_elvidge.path(data).parent.mkdir(parents=True)
        form_elvidge.path(data).write_text(json.dumps({
            "schema": form_elvidge.SCHEMA, "source": form_elvidge.REFERENCE,
            "license": form_elvidge.LICENSE, "season": "2026-27",
            "fetched_at": "2026-12-17T01:00:00+00:00", "rows": rows}), encoding="utf-8")
        return form_elvidge.current(data, self.now, primary, key_team)

    def test_consistent_source_is_used(self):
        with tempfile.TemporaryDirectory() as tmp:
            known = {"date": "2026-12-12", "home": "h0", "away": "a0", "home_goals": 1, "away_goals": 0}
            self.assertEqual(len(self.rows(Path(tmp), {"en.3": [known]})["en.3"]), 20)

    def test_conflicting_score_keeps_primary(self):
        with tempfile.TemporaryDirectory() as tmp:
            known = {"date": "2026-12-12", "home": "h0", "away": "a0", "home_goals": 0, "away_goals": 0}
            self.assertEqual(self.rows(Path(tmp), {"en.3": [known]}), {})

if __name__ == "__main__":
    unittest.main()
