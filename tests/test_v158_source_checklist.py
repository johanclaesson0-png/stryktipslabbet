import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from datetime import datetime,timezone,timedelta
from scripts.collect import write_json
from scripts.v158_source_checklist import form_row,build
NOW=datetime(2026,12,10,12,tzinfo=timezone.utc)
class ChecklistTests(unittest.TestCase):
    def snap(self):
        return {"draw_number":1,"sha256":"a","observed_at_utc":(NOW-timedelta(minutes=10)).isoformat(),"reg_close_time":(NOW+timedelta(days=2)).isoformat(),"matches":[{"number":i,"home":f"Home {i}","away":f"Away {i}"} for i in range(1,14)]}
    def test_form_counts_recomputed_and_duplicates_rejected(self):
        s=self.snap()
        f={"schema":"stryktipslabbet-team-form-v1","draw_number":1,"source_snapshot_sha256":"a","source_observed_at_utc":s["observed_at_utc"],"reg_close_time":s["reg_close_time"],"created_at_utc":NOW.isoformat(),"cutoff_date_exclusive":"2026-12-10","complete_matches":13,"matches":[{**m,"home_form":{"last_match_date":"2026-09-20","last5":{"n":5}},"away_form":{"last_match_date":"2026-12-05","last5":{"n":5}}} for m in s["matches"]]}
        with TemporaryDirectory() as tmp:
            p=Path(tmp);write_json(p/"form/features/1.json",f)
            r=form_row(p,s,NOW)
            self.assertEqual((r["state"],r["count"],r["total"]),("partial",13,26))
            self.assertIsNone(r["recorded_fetch_at"])
            f["matches"][-1]=f["matches"][0];write_json(p/"form/features/1.json",f)
            self.assertEqual(form_row(p,s,NOW)["state"],"unknown")
    def test_current_observation_without_receipt_never_certifies_everything(self):
        s=self.snap()
        with TemporaryDirectory() as tmp:
            p=Path(tmp);source={"status":"preclose","generated_at":NOW.isoformat(),"run_id":"1","run_attempt":"1"}
            r=build(p,p,s,source,{},NOW)
            self.assertFalse(r["all_complete"])
            self.assertEqual(r["rows"][0]["state"],"unknown")
            self.assertEqual(len(r["rows"]),8)
            start=(NOW-timedelta(minutes=11)).isoformat()
            op={"run_id":"1","run_attempt":"1","collectors":{"stryktipset":{"status":"saved","started_at":start,"completed_at":NOW.isoformat()}}}
            source["collection_receipts"]={"stryktipset":{"collector_status":"saved","status":"observations_match_run_window"}}
            r=build(p,p,s,source,op,NOW)
            self.assertEqual(r["rows"][0]["state"],"complete")
            self.assertFalse(r["all_complete"])
            source["run_id"]="2"
            self.assertEqual(build(p,p,s,source,op,NOW)["rows"][0]["state"],"unknown")
