from datetime import datetime, timezone, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from scripts.collect import write_json
from scripts.v97_v99_evidence import build, freeze, evaluate
from scripts.v35_quality import read

NOW=datetime(2026,12,6,20,tzinfo=timezone.utc)

def snapshot():
    return {"schema":"stryktipslabbet-live-snapshot-v7","draw_number":999,"sha256":"test-hash",
            "observed_at_utc":(NOW-timedelta(minutes=20)).isoformat(),
            "reg_close_time":(NOW+timedelta(hours=1)).isoformat(),
            "matches":[{"number":i,"home":f"Home {i}","away":f"Away {i}",
                        "odds":[2.0,3.0,4.0],"streck":[50,25,25]} for i in range(1,14)]}

class EvidenceTests(unittest.TestCase):
    def test_freeze_is_immutable_and_requires_matching_snapshot(self):
        with TemporaryDirectory() as tmp:
            data=Path(tmp)/"data";pub=Path(tmp)/"public"
            snap=snapshot()
            write_json(pub/"latest.json",snap)
            report=build(pub,NOW)
            self.assertEqual(len(report["matches"]),13)
            self.assertEqual(report["reviewed_matches"],0)
            write_json(pub/"v97/latest.json",report)
            self.assertFalse(freeze(data,pub,NOW))
            write_json(data/"snapshots/999/a.json",snap)
            self.assertTrue(freeze(data,pub,NOW))
            p=data/"v98/archive/999.json"
            original=p.read_bytes()
            self.assertFalse(freeze(data,pub,NOW+timedelta(minutes=1)))
            self.assertEqual(original,p.read_bytes())
            self.assertEqual(evaluate(data,NOW)["pending"],1)

    def test_reject_late_or_stale_freeze(self):
        with TemporaryDirectory() as tmp:
            data=Path(tmp)/"data";pub=Path(tmp)/"public"
            snap=snapshot()
            write_json(pub/"latest.json",snap)
            write_json(data/"snapshots/999/a.json",snap)
            write_json(pub/"v97/latest.json",build(pub,NOW))
            self.assertFalse(freeze(data,pub,NOW+timedelta(minutes=31)))
            self.assertFalse(freeze(data,pub,NOW+timedelta(minutes=16)))
            self.assertFalse(freeze(data,pub,NOW+timedelta(hours=1)))

    def test_misaligned_quality_is_unknown(self):
        with TemporaryDirectory() as tmp:
            pub=Path(tmp);snap=snapshot()
            write_json(pub/"latest.json",snap)
            write_json(pub/"v74/latest.json",{"schema":"v74-round-readiness-v1","draw_number":999,
                "source_snapshot_sha256":"different-hash","observed_at":snap["observed_at_utc"],
                "reg_close_time":snap["reg_close_time"],"generated_at":NOW.isoformat(),
                "matches":[{"number":1,"home":"Home 1","away":"Away 1","quality_aligned":True,"review_aligned":True,"complete":True}]})
            self.assertEqual(build(pub,NOW)["complete_matches"],0)
            self.assertEqual(build(pub,NOW+timedelta(hours=1))["matches"],[])

    def test_settlement_never_replaces_frozen_report(self):
        with TemporaryDirectory() as tmp:
            data=Path(tmp)/"data";pub=Path(tmp)/"public";snap=snapshot()
            write_json(pub/"latest.json",snap)
            write_json(data/"snapshots/999/a.json",snap)
            write_json(pub/"v97/latest.json",build(pub,NOW))
            self.assertTrue(freeze(data,pub,NOW))
            result={"schema":"stryktipslabbet-result-v7","draw_number":999,
                    "observed_at_utc":(NOW+timedelta(hours=2)).isoformat(),
                    "outcome":"1"*13,"payouts":{str(i):0 for i in (10,11,12,13)}}
            write_json(data/"results/999.json",result)
            r=evaluate(data,NOW+timedelta(hours=3))
            self.assertEqual(r["settled_draws"],1)
            self.assertEqual(r["draws"][0]["matches"][0]["gaps"],["Aligned match review unavailable"])
            self.assertEqual(r["draws"][0]["matches"][0]["official_outcome"],"1")
