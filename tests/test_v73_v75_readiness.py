import tempfile,unittest,subprocess
from datetime import datetime,timezone,timedelta
from pathlib import Path
from scripts.collect import write_json
from scripts.publish import LIVE,RESULT
from scripts.v44_experiment import make as make44
from scripts.v49_v51_experiment import make as make51
from scripts.v61_v63_outcomes import make as make63
from scripts.v73_v75_readiness import archive_status,verify_remote,readiness,weekly,week

NOW=datetime(2026,12,12,13,tzinfo=timezone.utc)
OBS=NOW-timedelta(minutes=20)
CLOSE=NOW+timedelta(hours=1)
def snap(n=4983):
    return {"schema":LIVE,"draw_number":n,"sha256":"a"*64,"observed_at_utc":OBS.isoformat(),"reg_close_time":CLOSE.isoformat(),
            "matches":[{"number":i,"home":f"Club {i}","away":f"Other {i}","odds":[1.65,4.,6.],"streck":[67,20,13]} for i in range(1,14)]}
def setup(root,all_families=True):
    s=snap();d=root/"data";p=root/"site"
    write_json(p/"latest.json",s);write_json(d/"snapshots/4983/s.json",s)
    write_json(d/"v44/archive/4983.json",make44(s,{},{},[],NOW))
    if all_families:
        write_json(d/"v51/archive/4983.json",make51(s,{},None,{},{},[],NOW))
        write_json(d/"v63/archive/4983.json",make63(s,{},NOW))
    return s,d,p

class ArchiveTests(unittest.TestCase):
    def test_deadline_and_legacy(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            for t,expect in ((NOW,"due"),(CLOSE-timedelta(minutes=29),"missed_window"),(CLOSE,"missed_window")):
                self.assertEqual(archive_status(d,snap(),t)["families"]["v44"]["state"],expect)
            self.assertEqual(archive_status(d,snap(4982),CLOSE)["families"]["v44"]["state"],"not_applicable")
    def test_all_three_actual_validators(self):
        with tempfile.TemporaryDirectory() as tmp:
            s,d,p=setup(Path(tmp))
            a=archive_status(d,s,NOW)
            self.assertTrue(all(v["state"]=="valid" for v in a["families"].values()))
            self.assertEqual(sum(len(v["adjusted"]) for v in a["families"].values()),8)
            (d/"v44/archive/4983.json").write_text("{}")
            self.assertEqual(archive_status(d,s,NOW)["families"]["v44"]["state"],"invalid")
    def test_actual_git_readback_and_cutoff(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);s,d,p=setup(root,False)
            subprocess.run(["git","init","-q"],cwd=root,check=True)
            subprocess.run(["git","add","data"],cwd=root,check=True)
            subprocess.run(["git","-c","user.name=Test","-c","user.email=test@example.com","commit","-qm","fixture"],cwd=root,check=True)
            commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=root,text=True).strip()
            a=verify_remote(root,p,NOW,clock=lambda:NOW,commit=commit)
            self.assertEqual(a["families"]["v44"]["remote"],"verified_before_close")
            a=verify_remote(root,p,CLOSE,clock=lambda:CLOSE,commit=commit)
            self.assertEqual(a["families"]["v44"]["remote"],"verified_after_close")
            a=verify_remote(root,p,NOW,clock=lambda:NOW,commit=commit,reader=lambda f:b"different")
            self.assertEqual(a["families"]["v44"]["remote"],"mismatch")
    def test_snapshot_is_required_remotely(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);s,d,p=setup(root,False)
            def reader(f):
                if "snapshots" in str(f):raise OSError("missing")
                return f.read_bytes()
            a=verify_remote(root,p,NOW,clock=lambda:NOW,commit="a"*40,reader=reader)
            self.assertEqual(a["families"]["v44"]["remote"],"not_found_or_unavailable")
    def test_weekly_waiting_then_settled_same_cohort(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);s,d,p=setup(root)
            a=weekly(d,NOW,set());self.assertEqual(a["pending_family_archives"],3);self.assertEqual(a["weeks"],[])
            write_json(d/"results/4983.json",{"schema":RESULT,"draw_number":4983,"observed_at_utc":(CLOSE+timedelta(hours=3)).isoformat(),
                        "outcome":"1"*13,"payouts":{"10":1,"11":2,"12":3,"13":4}})
            a=weekly(d,CLOSE+timedelta(hours=4),{4983})
            w=a["weeks"][0];self.assertEqual(w["shared_snapshot_draws"],1)
            self.assertEqual(len(w["metrics"]),8)
            self.assertTrue(all(m["all"]["matches"]==13 and m["adjusted_only"] is None for m in w["metrics"].values()))
    def test_iso_week_local_time(self):
        self.assertEqual(week(datetime(2026,12,6,23,30,tzinfo=timezone.utc)),"2026-W50")
class ReadinessTests(unittest.TestCase):
    def test_missing_is_blocked_and_closed_not_rebuilt(self):
        a=readiness(snap(),{},{},{},NOW)
        self.assertEqual(a["status"],"blocked");self.assertEqual(len(a["matches"]),13)
        self.assertFalse(a["market_ready"])
        self.assertEqual(readiness(snap(),{},{},{},CLOSE)["matches"],[])
    def test_complete_requires_alignment_and_actual_coverage(self):
        s=snap()
        common={"draw_number":4983,"source_snapshot_sha256":s["sha256"],"observed_at":s["observed_at_utc"],
                "reg_close_time":s["reg_close_time"],"generated_at":NOW.isoformat(),"mode":"prospective"}
        q={**common,"schema":"v36-v37-match-quality-v1","matches":[{"number":m["number"],"home":{"team":m["home"]},"away":{"team":m["away"]},"state":"complete","issues":[]} for m in s["matches"]]}
        r={**common,"schema":"v38-v39-review-v1","matches":[{"number":m["number"],"home":m["home"],"away":m["away"],"roles":[{}]*9,"gaps":[]} for m in s["matches"]]}
        h={**common,"schema":"v35-data-quality-v1","rows":[{"name":k,"state":"ok"} for k in ("Grunddata","Grundanalys")]}
        self.assertEqual(readiness(s,q,r,h,NOW)["status"],"reviewed")
        r["matches"][0]["gaps"]=["missing"]
        self.assertEqual(readiness(s,q,r,h,NOW)["status"],"reviewed_with_gaps")
        r["source_snapshot_sha256"]="b"*64
        self.assertEqual(readiness(s,q,r,h,NOW)["status"],"blocked")
