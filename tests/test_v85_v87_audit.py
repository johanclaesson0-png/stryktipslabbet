import tempfile,unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
from scripts.collect import write_json
from scripts.v85_v87_audit import build
from scripts.v49_v51_experiment import publish as p51
from scripts.v52_v54_profiles import publish as p52
from scripts.v56_v57_match_review import publish as p57
from scripts.v58_v60_review import publish as p58
from scripts.v61_v63_outcomes import publish as p63
from scripts.v64_v66_review import publish as p64

NOW=datetime(2026,12,6,12,tzinfo=timezone.utc)
class AuditTests(unittest.TestCase):
    def test_inventory_does_not_invent_test_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);d=build(p,NOW)
            self.assertEqual(d["present_reports"],0)
            self.assertIsNone(d["evidence"]["verified_settled_draws"])
            self.assertEqual(d["evidence"]["variants_with_adjusted_matches"],0)
            write_json(p/"v66/latest.json",{"schema":"v66-model-register-v1","models":[{"mode":"prospective","matches":13,"adjusted_matches":0}]})
            d=build(p,NOW)
            self.assertEqual(d["present_reports"],1)
            self.assertEqual(d["evidence"]["variants_with_test_matches"],1)
            self.assertEqual(d["evidence"]["variants_with_adjusted_matches"],0)
    def test_shared_empty_research_is_not_recomputed(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            for fn,args in ((p51,([],)),(p52,()),(p57,()),(p58,()),(p63,([],)),(p64,([],))):
                a=p/"a";b=p/"b"
                result=fn(p,a,NOW,*args)
                with patch(fn.__module__+".prior_rows",side_effect=AssertionError("recomputed")):
                    shared=fn(p,b,NOW,*args,research=({},None))
                self.assertEqual(result,shared)
