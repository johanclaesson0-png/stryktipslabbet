import tempfile,unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path
from scripts.v41_cycle import phase,build,freeze,SCHEMA,publication_problems
from scripts.collect import write_json
NOW=datetime(2026,12,12,13,tzinfo=timezone.utc)
CLOSE=NOW+timedelta(hours=1)
OBS=NOW-timedelta(minutes=20)
def fixtures():
    return [{"number":i,"home":f"Home {i}","away":f"Away {i}"} for i in range(1,14)]
def docs():
    s={"draw_number":4983,"sha256":"a"*64,"observed_at_utc":OBS.isoformat(),"reg_close_time":CLOSE.isoformat(),"matches":fixtures()}
    common={"draw_number":4983,"source_snapshot_sha256":"a"*64,"observed_at":OBS.isoformat(),
            "reg_close_time":CLOSE.isoformat(),"generated_at":NOW.isoformat(),"mode":"prospective"}
    q={**common,"schema":"v36-v37-match-quality-v1","matches":[{"number":m["number"],"home":{"team":m["home"]},"away":{"team":m["away"]},"state":"complete","issues":[]} for m in fixtures()]}
    r={**common,"schema":"v38-v39-review-v1","matches":[{**m,"gaps":[],"roles":[{}]*9} for m in fixtures()]}
    h={**common,"schema":"v35-data-quality-v1","rows":[{"state":"ok"}]*11}
    return s,q,r,h

class CycleTests(unittest.TestCase):
    def test_phase_boundaries(self):
        for hours,expected in [(100,"foundation"),(72,"gap_review"),(24,"preclose_review"),(2,"final_review"),(.5,"last_check"),(0,"settlement")]:
            self.assertEqual(phase(CLOSE,CLOSE-timedelta(hours=hours)),expected)
        self.assertEqual(phase(CLOSE,CLOSE,True),"learning")
    def test_complete_and_incomplete(self):
        s,q,r,h=docs()
        d=build(s,q,r,h,{},[],NOW)
        self.assertEqual(d["status"],"reviewed")
        self.assertEqual(d["complete_matches"],13)
        q["matches"][0]["issues"]=["xG saknas"];q["matches"][0]["state"]="incomplete"
        d=build(s,q,r,h,{},[],NOW)
        self.assertEqual(d["status"],"reviewed_with_gaps")
        self.assertEqual(d["complete_matches"],12)
    def test_mismatch_and_staleness(self):
        s,q,r,h=docs()
        r["source_snapshot_sha256"]="b"*64
        self.assertEqual(build(s,q,r,h,{},[],NOW)["status"],"blocked")
        s,q,r,h=docs()
        late=NOW+timedelta(minutes=45)
        self.assertEqual(build(s,q,r,h,{},[],late)["status"],"blocked")
    def test_missing_and_closed(self):
        s,q,r,h=docs()
        self.assertEqual(build({},q,r,h,{},[],NOW)["mode"],"unavailable")
        d=build(s,q,r,h,{"schema":"v40-learning-v1","rounds":[{"draw":4983}]},[],CLOSE,True)
        self.assertEqual(d["phase"],"learning")
        self.assertEqual(d["mode"],"postclose")
        self.assertTrue(all(k["state"]=="missed" for k in d["checkpoints"]))
        self.assertEqual(d["tasks"][-1]["state"],"ok")
    def test_freeze_first_and_latest_not_after_cutoff(self):
        s,q,r,h=docs();d=build(s,q,r,h,{},[],NOW)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);write_json(p/"site/v41/latest.json",d)
            self.assertTrue(freeze(p/"site",p/"data",NOW))
            archive=p/"data/v41/archive/4983"
            first=(archive/"final_review-first.json").read_text()
            t=NOW+timedelta(minutes=5)
            d2=build(s,q,r,h,{},[d],t)
            write_json(p/"site/v41/latest.json",d2)
            self.assertTrue(freeze(p/"site",p/"data",t))
            self.assertEqual(first,(archive/"final_review-first.json").read_text())
            self.assertNotEqual(first,(archive/"final_review-latest.json").read_text())
            self.assertFalse(freeze(p/"site",p/"data",CLOSE))
            self.assertEqual(d2["checkpoints"][3]["state"],"recorded")
    def test_archive_cannot_cross_draw(self):
        s,q,r,h=docs();d=build(s,q,r,h,{},[],NOW)
        result=build(s,q,r,h,{},[{**d,"draw_number":4982}],NOW)
        self.assertEqual(result["checkpoints"][3]["state"],"active")

    def test_independent_heartbeat(self):
        s,q,r,h=docs();d=build(s,q,r,h,{},[],NOW)
        self.assertEqual(publication_problems(d,s,NOW),[])
        self.assertTrue(publication_problems(d,{**s,"sha256":"b"*64},NOW))
        self.assertTrue(publication_problems(d,s,NOW+timedelta(minutes=45)))
        self.assertTrue(publication_problems(d,s,CLOSE+timedelta(minutes=61)))
        self.assertTrue(publication_problems(d,s,NOW-timedelta(seconds=1)))
