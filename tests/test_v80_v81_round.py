import tempfile,unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path
from scripts.collect import write_json
from scripts.publish import LIVE
from scripts.analyze import create_analysis
from scripts.v80_v81_round import report,changes,team_summary
NOW=datetime(2026,12,12,13,tzinfo=timezone.utc)
OBS=NOW-timedelta(minutes=20)
CLOSE=NOW+timedelta(hours=1)
def snap():
    return {"schema":LIVE,"draw_number":4983,"sha256":"a"*64,"observed_at_utc":OBS.isoformat(),"reg_close_time":CLOSE.isoformat(),
            "matches":[{"number":i,"home":f"Club {i}","away":f"Other {i}","odds":[1.65,4.,6.],"streck":[67,20,13],
                        "match_start":(CLOSE+timedelta(minutes=1)).isoformat()} for i in range(1,14)]}
def docs(s):
    m=create_analysis(s)["matches"]
    common={"draw_number":4983,"source_snapshot_sha256":s["sha256"],"observed_at":s["observed_at_utc"],
            "reg_close_time":s["reg_close_time"],"generated_at":NOW.isoformat(),"mode":"current_preclose"}
    profile={"windows":{"overall":{"complete":True,"fresh_21d":True,"confirmed":5,"wins":3,"draws":1,"losses":1,"goals_for":8,"goals_against":3,"points_per_match":2.,"xg_matches":5,"xg":1.5,"xga":.8,"trend":.1}}}
    a={**common,"schema":"v57-match-comparison-v1","matches":[{"number":x["number"],"home":x["home"],"away":x["away"],"market_p":x["p"],"league":"en.2","home_profile":profile,"away_profile":profile,"gaps":[]} for x in m]}
    b={**common,"schema":"v60-consolidated-v1","matches":[{"number":x["number"],"home":x["home"],"away":x["away"],"market_p":x["p"],"strength":{"home":{"rating":1540},"away":{"rating":1460}},"gaps":[]} for x in m]}
    return a,b
class RoundTests(unittest.TestCase):
    def test_exact_join_and_closed(self):
        s=snap();a,b=docs(s)
        d=report(s,a,b,NOW)
        self.assertEqual(len(d["matches"]),13)
        self.assertEqual(d["matches"][0]["home_summary"]["elo"],1540)
        self.assertEqual(d["matches"][0]["home_summary"]["xg"]["xg"],1.5)
        self.assertEqual(report(s,a,b,CLOSE)["matches"],[])
    def test_wrong_hash_and_market_rejected(self):
        s=snap();a,b=docs(s);a["source_snapshot_sha256"]="b"*64
        r=report(s,a,b,NOW)["matches"][0]
        self.assertIsNone(r["home_summary"]["form"]);self.assertIsNone(r["home_summary"]["elo"])
        a,b=docs(s);b["matches"][0]["market_p"]=[.4,.4,.2]
        r=report(s,a,b,NOW)["matches"][0]
        self.assertIsNone(r["home_summary"]["elo"]);self.assertIn("critical_review_missing",r["gaps"])
    def test_stale_and_partial_profile(self):
        p={"windows":{"overall":{"complete":True,"fresh_21d":False,"xg_matches":5,"xg":1.5,"xga":.8}}}
        self.assertIsNone(team_summary(p,{})["form"]);self.assertIsNone(team_summary(p,{})["xg"])
    def test_compare_same_coupon_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp);s=snap()
            self.assertEqual(changes(d,s,NOW)["state"],"no_comparable_previous")
            old=snap();old["observed_at_utc"]=(OBS-timedelta(hours=1)).isoformat();old["sha256"]="b"*64
            old["matches"][0]["streck"]=[60,25,15]
            write_json(d/"snapshots/4983/old.json",old)
            r=changes(d,s,NOW);self.assertEqual(r["state"],"comparable");self.assertEqual(r["elapsed_minutes"],60)
            self.assertEqual(r["matches"][0]["crowd_delta_pp"],[7,-5,-2])
            self.assertEqual(r["crowd_moves_ge5"],1)
            old["matches"][0]["home"]="Different"
            write_json(d/"snapshots/4983/old.json",old)
            self.assertEqual(changes(d,s,NOW)["state"],"no_comparable_previous")
    def test_future_and_same_hash_excluded(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp);s=snap();old=snap();old["observed_at_utc"]=(OBS-timedelta(minutes=5)).isoformat()
            write_json(d/"snapshots/4983/old.json",old)
            self.assertEqual(changes(d,s,NOW)["state"],"no_comparable_previous")
