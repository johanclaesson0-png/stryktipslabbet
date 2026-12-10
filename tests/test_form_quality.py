import unittest
from scripts.form_quality import form_status,fresh_form
class FormQualityTests(unittest.TestCase):
    def test_boundary_and_bad_values(self):
        for day,n,state in [("2026-11-19",5,"current"),("2026-11-18",5,"stale"),("2026-12-10",5,"invalid"),("2026-12-11",5,"invalid"),("2026-12-09",4,"insufficient"),(None,0,"missing"),("2026-12-09",True,"invalid"),("broken",5,"invalid")]:
            with self.subTest(day=day,n=n):
                f={"last_match_date":day,"last5":{"n":n}}
                self.assertEqual(form_status(f,"2026-12-10")["state"],state)
                self.assertEqual(fresh_form(f,"2026-12-10"),state=="current")
