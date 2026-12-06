from datetime import datetime, timezone, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from scripts.collect import write_json
from scripts.v88_v90_audit import audit, coverage, valid_other

NOW=datetime(2026,12,6,20,tzinfo=timezone.utc)

def snapshot(game, n, observed, close):
    count=8 if game=="topptipset" else 13
    return {"schema":"stryktipslabbet-live-snapshot-v7" if game=="stryktipset" else "stryktipslabbet-other-game-v16",
            "game":game,"draw_number":n,"observed_at_utc":observed.isoformat(),"reg_close_time":close.isoformat(),
            "matches":[{"number":i,"home":"A","away":"B","odds":[2.0,3.0,4.0],"streck":[50,25,25]} for i in range(1,count+1)]}

class AuditTests(unittest.TestCase):
    def test_window_deduplication_and_gap(self):
        with TemporaryDirectory() as tmp:
            d=Path(tmp)/"data";p=Path(tmp)/"public"
            close=NOW-timedelta(hours=1)
            for i,offset in enumerate((180,120,120,40,5)):
                write_json(d/"snapshots"/"1"/f"{i}.json",snapshot("stryktipset",1,close-timedelta(minutes=offset),close))
            write_json(d/"snapshots"/"1"/"invalid.json",snapshot("stryktipset",1,close,close))
            r=audit(d,p,NOW)["games"]["stryktipset"][0]
            self.assertEqual(r["distinct_observations"],4)
            self.assertEqual(r["window_observations"],2)
            self.assertEqual(r["invalid_files"],1)
            self.assertEqual(r["last_24h_max_internal_gap_minutes"],80)
            self.assertEqual(r["minutes_last_to_close"],5)

    def test_missing_window_not_due_and_conflicts(self):
        with TemporaryDirectory() as tmp:
            d=Path(tmp);close=NOW+timedelta(hours=3)
            root=d/"other_games"/"topptipset"/"snapshots"/"9"
            write_json(root/"a.json",snapshot("topptipset",9,NOW,close))
            self.assertEqual(audit(d,d,NOW)["games"]["topptipset"][0]["window_state"],"not_due")
            self.assertEqual(audit(d,d,close)["games"]["topptipset"][0]["window_state"],"no_archived_observation")
            write_json(root/"b.json",snapshot("topptipset",9,NOW,close+timedelta(minutes=1)))
            self.assertEqual(audit(d,d,NOW)["games"]["topptipset"][0]["status"],"conflicting_close_times")

    def test_product_and_time_validation(self):
        d=snapshot("topptipset",1,NOW,NOW+timedelta(hours=1))
        self.assertTrue(valid_other(d,"topptipset",NOW))
        self.assertFalse(valid_other(d,"europatipset",NOW))
        self.assertFalse(valid_other(d,"topptipset",NOW-timedelta(seconds=1)))
        d["matches"][0]["odds"]=None
        self.assertFalse(valid_other(d,"topptipset",NOW))

    def test_absence_is_not_coverage(self):
        with TemporaryDirectory() as tmp:
            d=Path(tmp)
            r=coverage(d,NOW)
            self.assertEqual(r["xg"]["reported_leagues"],{})
            self.assertEqual(r["team_and_form"],[])
            self.assertEqual(r["model_effect"],0)
            self.assertEqual(audit(d,d,NOW)["games"]["europatipset"],[])

if __name__=="__main__":
    unittest.main()
