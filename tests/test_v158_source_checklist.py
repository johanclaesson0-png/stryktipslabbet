import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from datetime import datetime,timezone,timedelta
from scripts.collect import write_json
from scripts.v158_source_checklist import form_row,build,attempt_evidence
NOW=datetime(2026,12,10,12,tzinfo=timezone.utc)
class ChecklistTests(unittest.TestCase):
    def snap(self):
        return {"draw_number":1,"sha256":"a","observed_at_utc":(NOW-timedelta(minutes=10)).isoformat(),"reg_close_time":(NOW+timedelta(days=2)).isoformat(),"matches":[{"number":i,"home":f"Home {i}","away":f"Away {i}"} for i in range(1,14)]}
    def test_latest_attempt_is_not_successful_fetch(self):
        old=(NOW-timedelta(days=1)).isoformat()
        recent=(NOW-timedelta(minutes=2)).isoformat()
        self.assertEqual(attempt_evidence({"attempted_at":recent,"status":"failed"},NOW),{"latest_attempt":"failed","latest_attempt_at":recent})
        self.assertIsNone(attempt_evidence({"attempted_at":(NOW+timedelta(minutes=1)).isoformat(),"status":"ok"},NOW)["latest_attempt"])
        self.assertIsNone(attempt_evidence({"attempted_at":old,"status":"arbitrary_error_string"},NOW)["latest_attempt"])
        s=self.snap()
        with TemporaryDirectory() as tmp:
            p=Path(tmp)
            write_json(p/"v46_v48/xg.status.json",{"attempted_at":recent,"status":"failed","error":"private error detail"})
            write_json(p/"v53/status.json",{"attempted_at":recent,"status":"checked","competitions":{k:{"status":"not_uniquely_listed"} for k in ("fa_cup","efl_cup","ucl","uel","uecl")}})
            r=build(p,p,s,{"status":"preclose","generated_at":NOW.isoformat()},{},NOW)
            rows={x["id"]:x for x in r["rows"]}
            self.assertEqual(rows["xg"]["latest_attempt"],"failed")
            self.assertIsNone(rows["xg"]["recorded_fetch_at"])
            self.assertIn("0/5 tävlingar hämtade",rows["cups"]["detail"])
            self.assertNotIn("private error detail",str(r))
            self.assertFalse(r["all_complete"])

    def test_primary_league_rejection_visible_without_changing_old_fetch_clock(self):
        s=self.snap()
        old=(NOW-timedelta(days=2)).isoformat()
        with TemporaryDirectory() as tmp:
            p=Path(tmp)
            write_json(p/"form/leagues/2026-27/en.2.json",{"fetched_at_utc":old})
            write_json(p/"form/fetch_receipts/2026-27/en.2.json",{"schema":"v167-league-fetch-receipt-v1","league":"en.2","season":"2026-27","attempted_at":NOW.isoformat(),"status":"rejected"})
            src={"status":"preclose","generated_at":NOW.isoformat(),"championship":{"season":"2026-27","primary_archive":{"status":"stale","teams_with_recent_result":0}}}
            d=build(p,p,s,src,{},NOW)
            row=next(x for x in d["rows"] if x["id"]=="results")
            self.assertEqual(row["recorded_fetch_at"],old)
            self.assertEqual(row["latest_attempt"],"rejected")
            self.assertIn("tidigare källdata bevarade",row["detail"])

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
