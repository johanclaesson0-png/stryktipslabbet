from datetime import datetime,timezone,timedelta
from scripts.v181_expert_coverage import coverage
import unittest
class ExpertCoverage(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,12,9,tzinfo=timezone.utc)
        self.close=(self.now+timedelta(hours=5)).isoformat()
        ms=[{"number":i,"home":"Home"+str(i),"away":"Away"+str(i)} for i in range(1,14)]
        self.base={"draw_number":4983,"reg_close_time":self.close,"observed_at_utc":self.now.isoformat(),"source_snapshot_sha256":"a","matches":ms}
        self.snap={**self.base,"sha256":"a","matches":[{**m,"match_start":(self.now+timedelta(hours=6)).isoformat()} for m in ms]}
        self.panel={"a":{"name":"Expert A","kind":"human","group":"x"},"alias":{"name":"expert a","kind":"human","group":"y"},"model":{"name":"Model","kind":"site","group":"z"}}
    def row(self,id,kind="result",**kw):
        return {"id":id,**self.base["matches"][0],"type":kind,"sign":"1","source":"https://example.org/a","source_at":self.now.isoformat(),"observed_at":self.now.isoformat(),"evidence":"direct_preclose",**kw}
    def test_duplicates_and_types(self):
        doc={"schema":"v24-expert-observations-v1","draw_number":4983,"mode":"prospective","reg_close_time":self.close,
             "picks":[self.row("a"),self.row("a","first"),self.row("alias"),self.row("model")]}
        d=coverage(self.base,self.snap,self.panel,doc,self.now)
        self.assertEqual(d["unique_human_observations"],1)
        self.assertEqual(d["matches"][0]["other_sources"],1)
        self.assertEqual(d["complete_matches"],0)
        self.assertFalse(d["coverage_target_met"])
        self.assertEqual(d["total_target"],2600)
    def test_missing_and_retrospective(self):
        self.assertEqual(coverage(self.base,self.snap,self.panel,None,self.now)["unique_human_observations"],0)
        self.assertEqual(coverage(self.base,self.snap,self.panel,{"mode":"retrospective"},self.now)["unique_human_observations"],0)
    def test_cutoff(self):
        with self.assertRaises(ValueError):coverage(self.base,self.snap,self.panel,None,self.now+timedelta(hours=5))
