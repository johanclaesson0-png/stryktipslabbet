import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from scripts.v35_expert_refresh import phase_for, validate, review, select_review, SCHEMA
from scripts.collect import write_json

class TestV35ExpertRefresh(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,5,10,tzinfo=timezone.utc)
        self.close=self.now+timedelta(hours=5)
        self.start=self.close+timedelta(minutes=1)
        self.matches=[{"number":i,"home":"Home"+str(i),"away":"Away"+str(i)} for i in range(1,14)]
        self.base={"draw_number":4982,"reg_close_time":self.close.isoformat(),
                   "observed_at_utc":self.now.isoformat(),"source_snapshot_sha256":"a"*64,"matches":self.matches}
        self.snap={**self.base,"sha256":"a"*64,"matches":[{**m,"match_start":self.start.isoformat()} for m in self.matches]}
    def test_windows(self):
        self.assertEqual(phase_for(self.close,self.now),"matchday")
        self.assertEqual(phase_for(self.close,self.close-timedelta(hours=24)),"early")
        self.assertIsNone(phase_for(self.close,self.close-timedelta(hours=1)))
        self.assertIsNone(phase_for(self.close,self.close))
    def test_valid(self):
        self.assertEqual(len(validate(self.base,self.snap,self.now)[1]),13)
    def test_old_snapshot_rejected(self):
        with self.assertRaises(ValueError):
            validate(self.base,{**self.snap,"draw_number":4981},self.now)
    def test_hash_rejected(self):
        with self.assertRaises(ValueError):
            validate(self.base,{**self.snap,"sha256":"b"*64},self.now)
    def test_closed_rejected(self):
        with self.assertRaises(ValueError):
            validate(self.base,self.snap,self.close)
    def test_exact_kickoff_required(self):
        class Fake:
            calls=0
            def get(self,url):
                self.calls+=1
                return {"event":{"starts_at":"2026-12-05T16:30:00+00:00"}}
        with patch("scripts.v35_expert_refresh.discover",return_value=([{"number":1,"url":"test"}],[])), patch("scripts.v35_expert_refresh.extract") as ex:
            d=review(self.base,self.snap,Fake(),lambda:self.now)
            self.assertEqual(d["rows"],[])
            self.assertEqual(len(d["errors"]),1)
            ex.assert_not_called()
    def test_current_review_selected_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"v35/experts/4982.json"
            p.parent.mkdir(parents=True)
            legacy={"rows":[]}
            doc={"schema":SCHEMA,"draw_number":4982,"reg_close_time":self.base["reg_close_time"],"covered_positions":[1],"rows":[{"number":1}]}
            write_json(p,{**doc,"draw_number":4981})
            self.assertEqual(select_review(tmp,self.base,legacy),legacy)
            write_json(p,doc)
            self.assertEqual(select_review(tmp,self.base,legacy),doc)
