import json
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timezone, timedelta
from scripts.v35_quality import build, write

class TestV35(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.data=Path(self.temp.name)
        self.now=datetime(2026,12,5,10,tzinfo=timezone.utc)
        self.obs=self.now-timedelta(minutes=10)
        self.close=self.now+timedelta(hours=5)
        self.n=4982
        self.snapshot={"draw_number":self.n,"observed_at_utc":self.obs.isoformat(),
                       "reg_close_time":self.close.isoformat(),"sha256":"a"*64,
                       "matches":[{"number":i} for i in range(1,14)]}
        self.put("latest.json",self.snapshot)
        self.derived={"draw_number":self.n,"source_snapshot_sha256":"a"*64,
                      "observed_at_utc":self.obs.isoformat(),"reg_close_time":self.close.isoformat()}
        self.put("analysis/4982.json",self.derived)

    def put(self,path,data):
        p=self.data/path
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(json.dumps(data),encoding="utf-8")

    def rows(self,now=None,**kwargs):
        return {r["name"]:r for r in build(self.data,now or self.now,**kwargs)["rows"]}

    def current(self):
        return {"draw_number":self.n,"market_observed_at":self.obs.isoformat(),
                "reg_close_time":self.close.isoformat(),"generated_at":self.now.isoformat()}

    def test_missing_is_visible(self):
        r=self.rows()
        self.assertEqual(r["Grunddata"]["state"],"ok")
        self.assertEqual(r["Grundanalys"]["state"],"ok")
        self.assertEqual(r["Expertunderlag V33"]["state"],"missing")
        self.assertEqual(r["Truppunderlag V34"]["state"],"missing")

    def test_old_experts_rejected(self):
        self.put("v33/latest.json",{**self.current(),"draw_number":4981,"expert_eligible_matches":13})
        self.assertEqual(self.rows()["Expertunderlag V33"]["state"],"missing")

    def test_partial_experts(self):
        self.put("v33/latest.json",{**self.current(),"expert_eligible_matches":4})
        self.assertEqual(self.rows()["Expertunderlag V33"]["state"],"partial")

    def test_mismatch_hash(self):
        self.put("analysis/4982.json",{**self.derived,"source_snapshot_sha256":"b"*64})
        self.assertEqual(self.rows()["Grundanalys"]["state"],"mismatch")

    def test_stale(self):
        self.assertEqual(self.rows(self.now+timedelta(hours=2))["Grunddata"]["state"],"stale")

    def test_after_cutoff(self):
        self.assertEqual(self.rows(self.close)["Grunddata"]["state"],"closed")

    def test_provider_configuration_is_not_success(self):
        self.assertEqual(self.rows(key_configured=True,publication_approved=True)["API-Football"]["state"],"configured")

    def test_unknown_teams_not_counted(self):
        self.put("v34/latest.json",{**self.current(),"matches":[{"sides":{"home":{"lineup":None,"absences":[]},"away":{"lineup":{"status":"predicted"},"absences":[]}}}]})
        r=self.rows()["Truppunderlag V34"]
        self.assertEqual(r["state"],"partial")
        self.assertIn("1/26",r["detail"])
        self.assertIn("0 bekräftade",r["detail"])

    def test_missing_snapshot(self):
        (self.data/"latest.json").unlink()
        self.assertIsNone(build(self.data,self.now)["draw_number"])

    def test_write_public_report(self):
        write(self.data,self.now)
        p=self.data/"v35/latest.json"
        self.assertEqual(json.loads(p.read_text())["schema"],"v35-data-quality-v1")
