from datetime import datetime,timezone,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from scripts.collect import write_json
from scripts.v103_archive_receipt import verify
from scripts.v108_v112_operations import cadence,logs,build
from scripts.v97_v99_evidence import build as evidence,freeze,evaluate
from scripts.v88_v90_audit import audit

NOW=datetime(2026,12,6,20,tzinfo=timezone.utc)

def snap(game="stryktipset",n=999):
    return {"schema":"stryktipslabbet-live-snapshot-v7" if game=="stryktipset" else "stryktipslabbet-other-game-v16",
            "game":game,"draw_number":n,"sha256":"test-hash",
            "observed_at_utc":(NOW-timedelta(minutes=20)).isoformat(),
            "reg_close_time":(NOW+timedelta(hours=1)).isoformat(),
            "matches":[{"number":i,"home":f"Home {i}","away":f"Away {i}","odds":[2.0,3.0,4.0],"streck":[50,25,25]} for i in range(1,9 if game=="topptipset" else 14)]}

class OperationsTests(unittest.TestCase):
    def test_exact_remote_bytes_and_cutoff(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);data=root/"data";pub=root/"public";s=snap()
            write_json(pub/"latest.json",s)
            write_json(data/"snapshots/999/a.json",s)
            write_json(pub/"v97/latest.json",evidence(pub,NOW))
            self.assertTrue(freeze(data,pub,NOW))
            def check(clock,reader):
                return verify(root,pub,NOW,clock=lambda:clock,reader=reader,commit="a"*40)
            self.assertEqual(check(NOW,lambda p:p.read_bytes())["status"],"verified_before_close")
            self.assertEqual(check(NOW,lambda p:b"bad")["status"],"mismatch")
            self.assertEqual(check(NOW+timedelta(hours=1),lambda p:p.read_bytes())["status"],"verified_after_close")

    def test_sides_preserved(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);data=root/"data";pub=root/"public";s=snap()
            write_json(pub/"latest.json",s)
            write_json(data/"snapshots/999/a.json",s)
            d=evidence(pub,NOW);write_json(pub/"v97/latest.json",d)
            self.assertTrue(freeze(data,pub,NOW))
            write_json(data/"results/999.json",{"schema":"stryktipslabbet-result-v7","draw_number":999,
                        "observed_at_utc":(NOW+timedelta(hours=2)).isoformat(),"outcome":"1"*13,"payouts":{str(i):0 for i in (10,11,12,13)}})
            row=evaluate(data,NOW+timedelta(hours=3))["draws"][0]["matches"][0]
            self.assertEqual(row["sides"],d["matches"][0]["sides"])

    def test_partial_odds_are_not_invalid(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);s=snap("topptipset")
            s["matches"][0]["odds"]=None
            write_json(root/"other_games/topptipset/snapshots/999/a.json",s)
            d=audit(root,root,NOW)["games"]["topptipset"][0]
            self.assertEqual(d["fixture_only_observations"],1)
            self.assertEqual(d["complete_odds_observations"],0)
            self.assertEqual(d["invalid_files"],0)

    def test_cadence_keeps_quality_gate(self):
        s=snap();s["reg_close_time"]=(NOW+timedelta(days=3)).isoformat()
        s["observed_at_utc"]=(NOW-timedelta(hours=3)).isoformat()
        d=cadence(s,NOW)
        self.assertEqual(d["status"],"collection_due")
        self.assertTrue(d["quality_stale"])
        self.assertEqual(d["planned_interval_minutes"],60)
        self.assertEqual(d["quality_limit_minutes"],120)
        s["observed_at_utc"]=(NOW-timedelta(minutes=40)).isoformat()
        self.assertEqual(cadence(s,NOW)["status"],"scheduled_pause")
        self.assertFalse(cadence(s,NOW)["quality_stale"])
        s["reg_close_time"]=(NOW+timedelta(hours=24)).isoformat()
        self.assertEqual(cadence(s,NOW)["planned_interval_minutes"],30)
        self.assertEqual(cadence(s,NOW)["quality_limit_minutes"],60)
        self.assertEqual(cadence(s,NOW)["status"],"collection_due")

    def test_log_bound_to_run_and_attempt(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            write_json(root/"topptipset.json",{"schema":"v106-collector-run-v1","game":"topptipset","run_id":"10","run_attempt":"2","status":"throttled",
                "started_at":(NOW-timedelta(seconds=1)).isoformat(),"completed_at":NOW.isoformat(),"counts":{"saved":0,"secret":"no"}})
            self.assertEqual(logs(root,NOW,"10","1")["topptipset"]["status"],"not_reported")
            d=logs(root,NOW,"10","2")
            self.assertEqual(d["topptipset"]["status"],"throttled")
            self.assertNotIn("secret",d["topptipset"]["counts"])
            self.assertEqual(d["stryktipset"]["status"],"not_reported")
            self.assertEqual(build(root,root,NOW)["model_effect"],0)
