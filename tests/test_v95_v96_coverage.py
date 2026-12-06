from datetime import datetime, timezone, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from scripts.collect import write_json
from scripts.v95_v96_coverage import championship,squad

NOW=datetime(2026,12,6,20,tzinfo=timezone.utc)

class CoverageTests(unittest.TestCase):
    def test_unknown_schedule_not_zero(self):
        with TemporaryDirectory() as tmp:
            d=Path(tmp)
            write_json(d/"form/leagues/2026-27/en.2.json",{"matches":[{"date":"2026-12-01","home":"Hull","away":"Oxford"}]})
            a=championship(d,NOW)
            self.assertFalse(a["schedule_available"])
            self.assertEqual(len(a["teams"]),2)
            self.assertTrue(all(r["scheduled_before_today"] is None and r["xg_status"]=="unknown" for r in a["teams"]))

    def test_squad_requires_aligned_preclose_evidence(self):
        with TemporaryDirectory() as tmp:
            d=Path(tmp)
            obs=NOW-timedelta(hours=2);close=NOW+timedelta(hours=1)
            ms=[{"number":i,"home":f"Home {i}","away":f"Away {i}"} for i in range(1,14)]
            snap={"draw_number":1,"observed_at_utc":obs.isoformat(),"reg_close_time":close.isoformat(),"matches":ms}
            write_json(d/"latest.json",snap)
            self.assertEqual(squad(d,NOW)["status"],"unknown")
            report={"schema":"v34-team-news-public-v1","draw_number":1,"market_observed_at":obs.isoformat(),"reg_close_time":close.isoformat(),"generated_at":NOW.isoformat(),
                    "matches":[{**m,"sides":{s:{"team":m[s],"lineup":{"status":"provider_listed"} if s=="home" else None,"absences":[]} for s in ("home","away")}} for m in ms]}
            write_json(d/"v34/latest.json",report)
            r=squad(d,NOW)
            self.assertEqual(r["status"],"aligned_preclose")
            self.assertEqual(r["confirmed_teams"],0)
            self.assertEqual(r["provider_listed_teams"],13)
            self.assertEqual(len(r["teams"]),26)
            report["generated_at"]=close.isoformat()
            write_json(d/"v34/latest.json",report)
            self.assertEqual(squad(d,close)["status"],"unknown")
