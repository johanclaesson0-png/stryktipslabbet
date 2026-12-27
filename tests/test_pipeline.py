import unittest
from datetime import datetime, timedelta, timezone
from scripts.collect import choose_draw, parse_draw, parse_result, should_collect, collection_interval_minutes
from scripts.publish import valid_snapshot, valid_result

NOW = datetime(2026, 11, 12, 18, 0, tzinfo=timezone.utc)


def sample():
    events = []
    for i in range(1, 14):
        events.append({
            "eventNumber": i,
            "match": {
                "participants": [
                    {"type": "home", "name": f"Hemmalag {i}"},
                    {"type": "away", "name": f"Bortalag {i}"}
                ],
                "matchStart": (NOW + timedelta(days=1)).isoformat(),
            },
            "odds": {"one": "2,20", "x": "3,30", "two": "3,10"},
            "svenskaFolket": {"one": 45, "x": 25, "two": 30},
        })
    return {"draw": {
        "drawNumber": 9999, "productName": "Stryktipset", "productId": 1,
        "drawState": "Open",
        "regCloseTime": (NOW + timedelta(hours=12)).isoformat(),
        "drawEvents": events
    }}


class TestDataIntegrity(unittest.TestCase):
    def test_choose_future_draw(self):
        d = {"draws": [
            {"drawState": "Finished", "regCloseTime": NOW.isoformat(), "drawNumber": 1},
            {"drawState": "Open", "regCloseTime": (NOW + timedelta(hours=12)).isoformat(), "drawNumber": 2},
        ]}
        self.assertEqual(choose_draw(d, NOW), 2)

    def test_accept_valid_pre_close_snapshot(self):
        d = parse_draw(sample(), 9999, NOW)
        self.assertTrue(valid_snapshot(d, NOW))

    def test_reject_future_dated_observation(self):
        d = parse_draw(sample(), 9999, NOW)
        self.assertFalse(valid_snapshot(d, NOW - timedelta(seconds=1)))

    def test_reject_observation_at_stop(self):
        with self.assertRaises(ValueError):
            parse_draw(sample(), 9999, NOW + timedelta(hours=12))

    def test_reject_missing_odds(self):
        d = sample()
        del d["draw"]["drawEvents"][0]["odds"]
        with self.assertRaises(ValueError):
            parse_draw(d, 9999, NOW)

    def test_reject_wrong_draw_number(self):
        with self.assertRaises(ValueError):
            parse_draw(sample(), 9998, NOW)

    def test_reject_12_events(self):
        d = sample()
        d["draw"]["drawEvents"].pop()
        with self.assertRaises(ValueError):
            parse_draw(d, 9999, NOW)

    def test_skip_fresh_snapshot(self):
        snap = parse_draw(sample(), 9999, NOW)
        self.assertFalse(should_collect(snap, NOW + timedelta(minutes=29)))
        self.assertTrue(should_collect(snap, NOW + timedelta(minutes=30)))

    def test_collection_cadence_leaves_freshness_headroom(self):
        for hours,expected in [(72,60),(25,60),(24,30),(6,30),(1,30)]:
            with self.subTest(hours=hours):
                self.assertEqual(collection_interval_minutes(NOW + timedelta(hours=hours), NOW), expected)
        snap = parse_draw(sample(), 9999, NOW)
        snap['reg_close_time']=(NOW+timedelta(days=3)).isoformat()
        self.assertFalse(should_collect(snap, NOW+timedelta(minutes=59)))
        self.assertTrue(should_collect(snap, NOW+timedelta(minutes=60)))

    def test_invalid_cached_observation_cannot_suppress_collection(self):
        snap = parse_draw(sample(),9999,NOW)
        fresh=NOW+timedelta(minutes=10)
        self.assertFalse(should_collect(snap,fresh))
        for broken in ({**snap,"matches":snap["matches"][:-1]}, {**snap,"matches":[snap["matches"][0]]*13}, {**snap,"draw_number":None}, {**snap,"observed_at_utc":(fresh+timedelta(minutes=1)).isoformat()}):
            with self.subTest(broken=broken):self.assertTrue(should_collect(broken,fresh))
        snap["matches"][0]["odds"]=[0,3,4]
        self.assertTrue(should_collect(snap,fresh))

    def test_actual_collector_entrypoints_use_fresh_cache_without_network(self):
        import json,os,subprocess,sys,tempfile
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]
        now=datetime.now(timezone.utc)
        snap=parse_draw(sample(),9999,NOW)
        snap.update(observed_at_utc=now.isoformat(),reg_close_time=(now+timedelta(days=2)).isoformat())
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"data";out.mkdir()
            (out/"latest.json").write_text(json.dumps(snap),encoding="utf-8")
            env={**os.environ,"V106_LOG_DIR":str(Path(tmp)/"receipts"),"GITHUB_RUN_ID":"test","GITHUB_RUN_ATTEMPT":"1"}
            env.pop("PYTHONPATH",None)
            for args,cwd in (([str(root/"scripts/collect.py")],tmp),(["-m","scripts.collect"],root)):
                with self.subTest(args=args):
                    result=subprocess.run([sys.executable,*args,"--outdir",str(out)],cwd=cwd,env=env,capture_output=True,text=True,timeout=10)
                    self.assertEqual(result.returncode,0,result.stderr)
                    self.assertIn("V106: throttled",result.stdout)
                    self.assertNotIn("ModuleNotFoundError",result.stderr)
                    receipt=json.loads((Path(tmp)/"receipts/stryktipset.json").read_text())
                    self.assertEqual(receipt["status"],"throttled")
                    self.assertEqual(receipt["counts"]["saved"],0)
                    self.assertEqual(json.loads((out/"latest.json").read_text()),snap)

    def test_result_validation(self):
        doc = {"result": {
            "productName": "Stryktipset", "drawNumber": 9999,
            "events": [{"eventNumber": i, "outcome": "1"} for i in range(1, 14)],
            "distribution": [{"name": str(i) + " rätt", "amount": "100,00"}
                             for i in (10, 11, 12, 13)]
        }}
        when = NOW + timedelta(days=2)
        outcome = parse_result(doc, 9999, when)
        self.assertTrue(valid_result(outcome, {9999: NOW + timedelta(hours=12)}, when))
        self.assertFalse(valid_result(outcome, {9999: NOW + timedelta(days=3)}, when))


if __name__ == "__main__":
    unittest.main()
