from datetime import datetime,timezone
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from scripts.collect import write_json
from scripts.v123_v150_release import ReportReader,REPORTS,evidence,models,build,manifest
from scripts.v114_publication_check import ASSETS,check_assets,verify,REPORTS as HTTP_REPORTS

NOW=datetime(2026,12,6,20,tzinfo=timezone.utc)

def report(root,name,**kwargs):
    path,schema=REPORTS[name]
    write_json(root/path,{"schema":schema,**kwargs})

class ReleaseTests(unittest.TestCase):
    def test_missing_is_unknown_and_not_pass(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp);d=build(p,p/"data",NOW)
            self.assertIsNone(d["evidence"]["counts"])
            self.assertIsNone(d["models"])
            self.assertFalse(d["release_checks"]["required_reports_present"])
            self.assertFalse(d["release_checks"]["new_model_approved"])
            self.assertIsNone(d["release_checks"]["live_http_verified"])

    def test_cached_reads_are_scoped(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp);report(p,"inventory",draws=[])
            r=ReportReader(p);self.assertEqual(r.get("inventory")["draws"],[])
            report(p,"inventory",draws=[{"draw":1}])
            self.assertEqual(r.get("inventory")["draws"],[])
            self.assertEqual((r.reads,r.hits),(1,1))
            self.assertEqual(len(ReportReader(p).get("inventory")["draws"]),1)

    def test_distinct_cohorts(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp);report(p,"inventory",draws=[{"draw":1,"result_archive":True},
                {"draw":2,"locked_odds_streck":True,"verified_settlement":True}])
            d=evidence(ReportReader(p))
            self.assertEqual(d["draw_cohorts"]["historical_results"],[1])
            self.assertEqual(d["draw_cohorts"]["locked_odds"],[2])
            self.assertEqual(d["draw_cohorts"]["verified_settlements"],[2])

    def test_duplicate_draw_rejected(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp);report(p,"inventory",draws=[{"draw":1},{"draw":1}])
            self.assertIsNone(evidence(ReportReader(p))["counts"])

    def test_models_never_automatically_promoted(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp);base={"mode":"prospective","matches":500,"adjusted_matches":300,"adjusted_draws":30,"state":"manual_review_only"}
            report(p,"models",models=[base,{**base,"adjusted_draws":29},{**base,"mode":"retrospective"},{**base,"matches":10}])
            rows=models(ReportReader(p))
            self.assertEqual([x["state"] for x in rows],["manual_review_only","insufficient_evidence","separate_retrospective","unknown"])
            self.assertTrue(all(not x["automatic_promotion"] for x in rows))

    def test_manifest_exact_bytes(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)
            for path in ASSETS:
                f=p/path;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(path.encode())
            d={"files":manifest(p)}
            self.assertTrue(all(v=="verified" for v in check_assets(d,lambda path:(p/path).read_bytes()).values()))
            (p/ASSETS[0]).write_bytes(b"changed")
            self.assertEqual(check_assets(d,lambda path:(p/path).read_bytes())[ASSETS[0]],"hash_mismatch")

    def test_http_success_requires_asset_integrity(self):
        files={path:{"bytes":1,"sha256":sha256(b"x").hexdigest()} for path in ASSETS}
        def reader(path,run,attempt):
            return {"schema":HTTP_REPORTS[path],"run_id":run,"run_attempt":attempt,"files":files}
        self.assertEqual(verify("1","1",reader,tries=1,asset_reader=lambda path:b"x")["status"],"verified")
        self.assertEqual(verify("1","1",reader,tries=1,asset_reader=lambda path:b"y")["status"],"not_verified")
