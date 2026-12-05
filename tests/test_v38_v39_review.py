import tempfile,unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path
from scripts.v38_v39_review import review,evaluation,freeze,SCHEMA
from scripts.v37_alternative import championship_shortcut
from scripts.collect import write_json
NOW=datetime(2026,12,5,11,tzinfo=timezone.utc)
OBS=NOW-timedelta(minutes=10)
CLOSE=NOW+timedelta(hours=4)

def sample():
    return {"draw_number":4982,"observed_at_utc":OBS.isoformat(),"reg_close_time":CLOSE.isoformat(),
            "source_snapshot_sha256":"a"*64,"matches":[{"number":i,"home":f"Home {i}","away":f"Away {i}","p":[.58,.23,.19],"streck":[68,20,12]} for i in range(1,14)]}

class ReviewTests(unittest.TestCase):
    def test_all_matches_and_roles(self):
        d=review(sample(),{},{},{},{},{},NOW)
        self.assertEqual(len(d["matches"]),13)
        self.assertEqual(len(d["matches"][0]["roles"]),9)
        self.assertEqual(d["model_effect"],0)
        self.assertEqual(d["matches"][0]["market_p"],[.58,.23,.19])
        self.assertEqual({f["code"] for f in d["matches"][0]["flags"]},{"favorite_miss_ge40","crowd_over_5"})
    def test_stale_data_not_draw_flag(self):
        b=sample();m=b["matches"][0]
        i={"draw_number":4982,"source_observed_at_utc":OBS.isoformat(),"source_snapshot_sha256":"a"*64,
           "reg_close_time":CLOSE.isoformat(),"created_at_utc":NOW.isoformat(),
           "matches":[{**m,"home_facts":{"last10_matches":[{"date":"2026-09-01","outcome":"O"}]*5,"days_since_last_match_at_observation":95}}]}
        d=review(b,{},i,{},{},{},NOW)
        self.assertNotIn("recent_draws_home",{f["code"] for f in d["matches"][0]["flags"]})
    def test_fresh_draws_and_late_report(self):
        b=sample();m=b["matches"][0]
        i={"draw_number":4982,"source_observed_at_utc":OBS.isoformat(),"source_snapshot_sha256":"a"*64,
           "reg_close_time":CLOSE.isoformat(),"created_at_utc":NOW.isoformat(),
           "matches":[{**m,"home_facts":{"last10_matches":[{"date":f"2026-11-{day}","outcome":"O"} for day in (29,25,20,15,10)],"days_since_last_match_at_observation":6}}]}
        d=review(b,{},i,{},{},{},NOW)
        self.assertIn("recent_draws_home",{f["code"] for f in d["matches"][0]["flags"]})
        i["created_at_utc"]=(CLOSE+timedelta(minutes=1)).isoformat()
        d=review(b,{},i,{},{},{},CLOSE+timedelta(hours=1))
        self.assertNotIn("recent_draws_home",{f["code"] for f in d["matches"][0]["flags"]})
        self.assertEqual(d["mode"],"retrospective_diagnostic")
    def test_market_movement_requires_matching_hash(self):
        b=sample();m=b["matches"][0]
        moves={"draw_number":4982,"observed_at_utc":OBS.isoformat(),"source_snapshot_sha256":"a"*64,"reg_close_time":CLOSE.isoformat(),
               "created_at_utc":NOW.isoformat(),"matches":[{**m,"market_delta_pp":[1,0,-1],"streck_delta_pp":[20,-10,-10]}]}
        d=review(b,{},{},moves,{},{},NOW)
        self.assertIn("crowd_market_divergence",{f["code"] for f in d["matches"][0]["flags"]})
        moves["source_snapshot_sha256"]="b"*64
        self.assertNotIn("crowd_market_divergence",{f["code"] for f in review(b,{},{},moves,{},{},NOW)["matches"][0]["flags"]})
    def test_freeze_and_evaluation(self):
        d=review(sample(),{},{},{},{},{},NOW)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);write_json(p/"public/v38/latest.json",d)
            freeze(p/"public",p/"source",NOW)
            self.assertTrue((p/"source/v38/archive/4982.json").exists())
            freeze(p/"public",p/"other",CLOSE)
            self.assertFalse((p/"other/v38/archive/4982.json").exists())
        result={4982:{"draw_number":4982,"observed_at_utc":(CLOSE+timedelta(hours=5)).isoformat(),"outcome":"X"*13}}
        e=evaluation([d,d],result)
        self.assertEqual(e["draws"],1)
        self.assertEqual(e["buckets"]["crowd_over_5"]["miss"],13)
        self.assertEqual(evaluation([{**d,"mode":"retrospective_diagnostic"}],result)["draws"],0)
    def test_championship_catalog_exact_unique(self):
        a={"leagueName":"EFL Championship","leagueSeason":"2026","leagueShortcut":"eflc"}
        self.assertEqual(championship_shortcut([a],2026),"eflc")
        for bad in ([a,a],[{**a,"leagueName":"Women's Championship"}],[{**a,"leagueSeason":"2025"}]):
            with self.assertRaises(ValueError):championship_shortcut(bad,2026)
