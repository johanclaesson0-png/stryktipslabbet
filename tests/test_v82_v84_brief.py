import tempfile,unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path
from scripts.collect import write_json
from scripts.publish import LIVE
from scripts.v82_v84_brief import history,queue,brief,header,SCHEMA82,SCHEMA83
NOW=datetime(2026,12,12,13,tzinfo=timezone.utc)
OBS=NOW-timedelta(minutes=20)
CLOSE=NOW+timedelta(hours=1)
def snap():
    return {"schema":LIVE,"draw_number":4983,"sha256":"a"*64,"observed_at_utc":OBS.isoformat(),"reg_close_time":CLOSE.isoformat(),
            "matches":[{"number":i,"home":f"Club {i}","away":f"Other {i}","odds":[1.65,4.,6.],"streck":[67,20,13],
                        "match_start":(CLOSE+timedelta(minutes=1)).isoformat()} for i in range(1,14)]}
def old(hours,sha,streck):
    s=snap();s["observed_at_utc"]=(OBS-timedelta(hours=hours)).isoformat();s["sha256"]=sha*64
    s["matches"][0]["streck"]=streck;return s
def docs(s):
    q=header("v74-round-readiness-v1",s,NOW);r=header("v80-match-report-v1",s,NOW)
    q.update(status="reviewed",market_ready=True,aligned_matches=13,complete_matches=13,
             matches=[{"number":m["number"],"home":m["home"],"away":m["away"],"quality_aligned":True,"review_aligned":True,"complete":True,"gaps":[]} for m in s["matches"]])
    r["matches"]=[{"number":m["number"],"home":m["home"],"away":m["away"],"gaps":[],"counter_evidence":[]} for m in s["matches"]]
    ar=header("v73-archive-integrity-v1",s,NOW);ar["families"]={k:{"state":"valid","remote":"verified_before_close","remote_checked_at":NOW.isoformat()} for k in ("v44","v51","v63")}
    return q,r,ar

class HistoryTests(unittest.TestCase):
    def test_single_does_not_infer_zero_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=history(Path(tmp),snap(),NOW)
            self.assertEqual(d["observations"],1)
            self.assertIsNone(d["matches"][0]["crowd_delta_pp"])
            self.assertIsNone(d["largest_gap_hours"])
    def test_range_and_gap(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);write_json(p/"snapshots/4983/old.json",old(48,"b",[50,30,20]))
            write_json(p/"snapshots/4983/mid.json",old(2,"c",[80,12,8]))
            d=history(p,snap(),NOW)
            self.assertEqual(d["observations"],3);self.assertEqual(d["largest_gap_hours"],46)
            self.assertEqual(d["matches"][0]["crowd_delta_pp"],[17,-10,-7])
            self.assertEqual(d["matches"][0]["crowd_range_pp"][0],30)
    def test_conflicting_time_and_changed_fixture_excluded(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);write_json(p/"snapshots/4983/a.json",old(2,"b",[50,30,20]))
            write_json(p/"snapshots/4983/b.json",old(2,"c",[60,25,15]))
            z=old(3,"d",[60,25,15]);z["matches"][0]["away"]="Different"
            write_json(p/"snapshots/4983/c.json",z)
            d=history(p,snap(),NOW)
            self.assertEqual(d["ambiguous_times_excluded"],1);self.assertEqual(d["observations"],1)
class BriefTests(unittest.TestCase):
    def test_queue_dedup_and_order(self):
        s=snap();q,r,a=docs(s)
        q["matches"][1]["gaps"]=["missing"];r["matches"][1]["gaps"]=["missing"]
        q["matches"][2]["quality_aligned"]=False
        d=queue(s,q,r,NOW)
        self.assertEqual(d["matches"][0]["number"],3)
        self.assertEqual(d["gap_counts"]["missing"],1)
        self.assertEqual(d["matches"][1]["number"],2)
    def test_mismatch_and_closed(self):
        s=snap();q,r,a=docs(s);r["source_snapshot_sha256"]="z"*64
        self.assertTrue(all(x["priority"]=="source_check" for x in queue(s,q,r,NOW)["matches"]))
        self.assertEqual(queue(s,q,r,CLOSE)["matches"],[])
    def test_brief_receipt_and_timing(self):
        s=snap();q,r,a=docs(s)
        with tempfile.TemporaryDirectory() as tmp:
            h=history(Path(tmp),s,NOW);j=queue(s,q,r,NOW)
            d=brief(s,h,j,q,r,a,NOW)
            self.assertEqual(d["status"],"reviewed")
            self.assertTrue(d["all_archive_receipts_before_close"])
            a["families"]["v44"]["remote_checked_at"]=(NOW+timedelta(seconds=1)).isoformat()
            d=brief(s,h,j,q,r,a,NOW)
            self.assertFalse(d["all_archive_receipts_before_close"])
            self.assertEqual(d["status"],"reviewed_with_gaps")
            self.assertEqual(brief(s,h,j,q,r,a,CLOSE)["matches"],[])
            self.assertEqual(brief(s,h,j,{},r,a,NOW)["status"],"blocked")
