from datetime import datetime,timezone,timedelta
from pathlib import Path
import tempfile,unittest
from scripts.v178_expert_measurements import phase_for,due,month_reserved,summarize_fixture,SCHEMA
from scripts.collect import write_json
from scripts.v25_forecastrecord_api import discover,ENGLAND_CATALOG
class ExpertMeasurementTests(unittest.TestCase):
    def setUp(self):
        self.close=datetime(2026,12,12,14,59,tzinfo=timezone.utc)
    def test_regional_catalog_exact_scope(self):
        base={"draw_number":4983,"reg_close_time":self.close.isoformat(),"matches":[{"number":1,"home":"Manchester City","away":"Chelsea"}]}
        doc={"schema_version":"2.0","canonical":ENGLAND_CATALOG,"page_type":"catalog","catalog":{"groups":[{"items":[{"url":"/football/matches/manchester-city-vs-chelsea-2026-12-12/","name":"Manchester City vs Chelsea"}]}]}}
        found,missing=discover(doc,base,ENGLAND_CATALOG)
        self.assertEqual(len(found),1)
        self.assertEqual(missing,[])
        with self.assertRaises(ValueError):discover(doc,base)
        with self.assertRaises(ValueError):discover(doc,base,"/unknown/")
    def test_windows_no_gap(self):
        for hours,name in [(30,"early"),(18,"eve"),(10,"morning"),(5,"midday"),(2,"late"),(.1,"late")]:
            self.assertEqual(phase_for(self.close,self.close-timedelta(hours=hours)),name)
        self.assertIsNone(phase_for(self.close,self.close-timedelta(minutes=4)))
        self.assertIsNone(phase_for(self.close,self.close))
    def test_bounded_retries(self):
        now=self.close-timedelta(hours=4)
        attempt={"phase":"midday","started_at":(now-timedelta(hours=1)).isoformat(),"status":"partial"}
        self.assertTrue(due({"attempts":[attempt]},"midday",now))
        self.assertFalse(due({"attempts":[attempt,attempt]},"midday",now))
        self.assertFalse(due({"attempts":[dict(attempt,status="access_blocked")]},"late",now))
        self.assertFalse(due({"attempts":[dict(attempt,status="catalog_retired")]},"late",now))
        self.assertFalse(due({"attempts":[dict(attempt,status="reviewed_all",positive_positions=13,observations=200)]},"midday",now))
        self.assertTrue(due({"attempts":[dict(attempt,status="reviewed_all",positive_positions=13,observations=100)]},"midday",now))
        self.assertFalse(due({"attempts":[dict(attempt,started_at=now.isoformat())]},"late",now))
    def test_aggregate_only(self):
        spec={"number":1,"url":"https://forecastrecord.com/football/matches/a-b-2026-12-12/"}
        row={"external_id":"/authors/example/","sign":"1","publisher":"Example Publisher","kind":"human","name":"Example Person","quote_text":"Never persist"}
        result=summarize_fixture([row],spec,self.close-timedelta(hours=2))
        self.assertEqual(result["observations"],1)
        self.assertEqual(result["counts"],{"1":1,"X":0,"2":0})
        self.assertNotIn("Example",str(result))
        self.assertNotIn("Never persist",str(result))
        with self.assertRaises(ValueError):summarize_fixture([row,row],spec,self.close)
    def test_month_budget_reservations(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            write_json(p/"1.json",{"schema":SCHEMA,"attempts":[{"started_at":"2026-12-01T10:00:00+00:00"},{"started_at":"2026-11-30T10:00:00+00:00"}]})
            self.assertEqual(month_reserved(p,self.close),14)
