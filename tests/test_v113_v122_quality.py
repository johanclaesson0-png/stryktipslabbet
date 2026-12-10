from datetime import datetime,timezone,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from scripts.collect import write_json
from scripts.v113_v122_quality import championship,membership,identity,xg_evidence,collection_receipts,aligned_report,build
from scripts.v114_publication_check import verify,REPORTS

NOW=datetime(2026,12,6,20,tzinfo=timezone.utc)

def schedule(root,league="en.2",count=24,rows=None):
    if rows is None:rows=[{"date":"2026-08-01","home":f"Club {h}","away":f"Club {a}","score":None} for h in range(count) for a in range(count) if a!=h]
    write_json(root/"v46_v48"/(league+"-schedule.json"),{"schema":"v48-fixtures-v1","league":league,"season":"2026-27","fetched_at":NOW.isoformat(),"fixtures":rows})

class SourceQualityTests(unittest.TestCase):
    def test_schedule_pairs_and_unplayed(self):
        with TemporaryDirectory() as tmp:
            d=Path(tmp);schedule(d)
            a=championship(d,NOW)
            self.assertEqual(a["status"],"structurally_complete")
            self.assertEqual(a["unique_pairs"],552)
            self.assertEqual(a["due_without_recorded_score"],552)
            self.assertEqual(a["conflicting_results"],0)

    def test_complete_schedule_does_not_imply_current_primary_results(self):
        from scripts.v55_results import SCHEMA,REFERENCE,LICENSE
        with TemporaryDirectory() as tmp:
            d=Path(tmp)
            rows=[{"date":"2026-09-01" if (h+a)%2==0 else "2026-12-01","home":f"Club {h}","away":f"Club {a}","score":None} for h in range(24) for a in range(24) if a!=h]
            schedule(d,rows=rows)
            old=[{**r,"score":[1,0]} for r in rows if r["date"]=="2026-09-01"]
            write_json(d/"form/leagues/2026-27/en.2.json",{"matches":old})
            write_json(d/"v55/candidate.json",{"schema":SCHEMA,"source":REFERENCE,"license":LICENSE,"fetched_at":NOW.isoformat(),"rows":[{**r,"league":"en.2","score":[1,0]} for r in rows]})
            a=championship(d,NOW)
            self.assertEqual(a["status"],"structurally_complete")
            self.assertEqual(a["primary_archive"]["due_with_score"],len(old))
            self.assertEqual(a["primary_archive"]["teams_with_recent_result"],0)
            self.assertEqual(a["primary_archive"]["status"],"stale")
            self.assertEqual(a["alternative_candidate"]["due_with_score"],552)
            self.assertEqual(a["alternative_candidate"]["teams_with_recent_result"],24)
            self.assertFalse(a["alternative_candidate"]["production_eligible"])

    def test_duplicate_pair_does_not_pass(self):
        with TemporaryDirectory() as tmp:
            d=Path(tmp)
            schedule(d,rows=[{"date":"2026-08-01","home":"Hull","away":"Coventry"}]*552)
            a=championship(d,NOW)
            self.assertEqual(a["status"],"incomplete")
            self.assertEqual(a["duplicate_pairs"],551)

    def test_ambiguous_league_and_unknown_identity(self):
        with TemporaryDirectory() as tmp:
            d=Path(tmp);schedule(d);schedule(d,"en.1",20)
            names=membership(d,NOW)
            self.assertEqual(identity("Club 1",names)["status"],"conflict")
            self.assertEqual(identity("Club 23",names)["status"],"matched_schedule_name")
            self.assertFalse(identity("Club 23",names)["official_id_verified"])
            self.assertEqual(identity("Unlisted",names)["status"],"unknown")

    def test_result_disagreement(self):
        with TemporaryDirectory() as tmp:
            d=Path(tmp);r={"date":"2026-08-01","home":"Hull","away":"Coventry","score":[1,0]}
            schedule(d,rows=[r]);write_json(d/"form/leagues/2026-27/en.2.json",{"matches":[{**r,"score":[0,1]}]})
            a=championship(d,NOW)
            self.assertEqual(a["conflicting_results"],1)
            self.assertEqual(a["cross_source_agreement"],0)

    def test_xg_match_date_not_publication_date(self):
        ident={"status":"matched_schedule_name","normalized":"hull","candidate_leagues":["en.2"]}
        d={"fetched_at":NOW.isoformat(),"rows":[{"date":"2026-10-01","home":"Hull","away":"Coventry","league":"en.2","xg_home":1.2,"xg_away":0.5}]}
        x=xg_evidence(d,ident,NOW)
        self.assertEqual(x["status"],"stale")
        self.assertFalse(x["publication_time_known"])
        self.assertFalse(x["preclose_availability_verified"])

    def test_collection_without_receipt_is_unknown(self):
        with TemporaryDirectory() as tmp:
            self.assertIsNone(collection_receipts(Path(tmp),{},NOW)["stryktipset"]["matching_observations"])
            self.assertEqual(build(Path(tmp),Path(tmp),NOW)["status"],"unavailable")

    def test_publication_requires_exact_run_attempt(self):
        def reader(path,run,attempt):return {"schema":REPORTS[path],"run_id":run,"run_attempt":"1"}
        self.assertEqual(verify("42","1",reader,tries=1)["status"],"verified")
        self.assertEqual(verify("42","2",reader,tries=1)["status"],"not_verified")

    def test_squad_requires_same_snapshot(self):
        obs=NOW-timedelta(minutes=20);close=NOW+timedelta(hours=1)
        snap={"draw_number":999,"sha256":"a","observed_at_utc":obs.isoformat(),"reg_close_time":close.isoformat()}
        d={"schema":"v96-squad-evidence-v1","draw_number":999,"source_snapshot_sha256":"b","observed_at":obs.isoformat(),"reg_close_time":close.isoformat(),"generated_at":NOW.isoformat()}
        self.assertFalse(aligned_report(d,snap,NOW,d["schema"]))
        d["source_snapshot_sha256"]="a"
        self.assertTrue(aligned_report(d,snap,NOW,d["schema"]))
