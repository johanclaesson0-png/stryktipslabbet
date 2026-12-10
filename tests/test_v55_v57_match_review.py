import tempfile,unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path
from scripts.v55_results import parse,reconcile
from scripts.v56_v57_match_review import player_report,compare_window,cards
from scripts.collect import write_json
NOW=datetime(2026,12,6,12,tzinfo=timezone.utc)
HEADER="Date,Season,HomeTeam,AwayTeam,Score,hGoal,aGoal,Division,Tier,Result,Expunged\n"
def source_rows(n=21):
    return [f"2026-12-05,2026/2027,Club {i},Other {i},2-1,2,1,EFL Championship,2,H,0\n" for i in range(n)]
def candidate():
    return parse((HEADER+"".join(source_rows())).encode(),NOW)
def fixtures():
    return [{"number":i,"home":f"Club {i}","away":f"Other {i}","p":[.5,.3,.2]} for i in range(1,14)]
def base():
    return {"draw_number":4983,"source_snapshot_sha256":"a"*64,"observed_at_utc":(NOW-timedelta(minutes=20)).isoformat(),
            "reg_close_time":(NOW+timedelta(hours=1)).isoformat(),"matches":fixtures()}
class ResultTests(unittest.TestCase):
    def test_lower_tier_audit_is_separate_and_fails_closed(self):
        from scripts.v55_results import lower_league_inventory,lower_league_report
        tier3=[r.replace("Championship,2","League One,3") for r in source_rows(21)]
        tier4=[r.replace("Championship,2","League Two,4") for r in source_rows(21)]
        raw=(HEADER+"".join(source_rows()+tier3+tier4+[tier4[0]])).encode()
        d=parse(raw,NOW)
        self.assertEqual(len(d["rows"]),21)
        inv=lower_league_inventory(raw,NOW)
        self.assertEqual(inv["en.3"]["results"],21)
        self.assertEqual(inv["en.4"]["status"],"unavailable")
        self.assertNotIn("rows",inv["en.3"])
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);d["lower_league_inventory"]=inv
            write_json(p/"v55/candidate.json",d)
            # Fixture names are synthetic and exceed the real 24-team bound.
            self.assertEqual(lower_league_report(p,NOW)["leagues"]["en.3"]["status"],"unavailable")
            d["lower_league_inventory"]["en.3"]["teams"]=24
            write_json(p/"v55/candidate.json",d)
            report=lower_league_report(p,NOW)
            self.assertEqual(report["leagues"]["en.3"]["results"],21)
            self.assertFalse(report["leagues"]["en.3"]["production_eligible"])
            self.assertEqual(lower_league_report(p,NOW+timedelta(days=4))["status"],"unavailable")

    def test_candidate_duplicate_and_future(self):
        rows=source_rows()
        d=parse((HEADER+"".join(rows)+rows[0].replace("2026-12-05","2026-12-06")).encode(),NOW)
        self.assertEqual(len(d["rows"]),21)
        with self.assertRaises(ValueError):parse((HEADER+"".join(rows)+rows[0]).encode(),NOW)
    def test_reconcile_requires_overlap_and_exact_fixture(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);d=candidate();write_json(p/"v55/candidate.json",d)
            keys=[(r["date"],r["home"],r["away"]) for r in d["rows"]]
            known={k:(2,1) for k in keys[:20]}
            status=reconcile(p,NOW,"en.2",dict.fromkeys(keys),known,set())
            self.assertEqual(status["added"],1);self.assertEqual(len(known),21)
            known={k:(2,1) for k in keys[:19]}
            self.assertEqual(reconcile(p,NOW,"en.2",dict.fromkeys(keys),known,set())["added"],0)
    def test_conflict_blocks_and_future_cache_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);d=candidate();write_json(p/"v55/candidate.json",d)
            keys=[(r["date"],r["home"],r["away"]) for r in d["rows"]]
            known={k:(2,1) for k in keys[:20]};known[keys[0]]=(1,2);conflicts=set()
            st=reconcile(p,NOW,"en.2",dict.fromkeys(keys),known,conflicts)
            self.assertEqual(st["added"],0);self.assertIn(keys[0],conflicts)
            self.assertEqual(known[keys[0]],(1,2))
            self.assertEqual(reconcile(p,NOW-timedelta(seconds=1),"en.2",dict.fromkeys(keys),known,set())["state"],"missing_or_stale")
class ReviewTests(unittest.TestCase):
    def test_unknown_not_healthy(self):
        p=player_report(base(),{},{},NOW)
        self.assertEqual(len(p),13)
        self.assertIsNone(p[0]["sides"]["home"]["squad_strength"])
        self.assertEqual(p[0]["sides"]["home"]["availability"],"unknown")
    def test_ranked_only_exact_source(self):
        b=base();d={"schema":"stryktipslabbet-player-impact-v17","draw_number":4983,
            "source_snapshot_sha256":b["source_snapshot_sha256"],"source_observed_at_utc":b["observed_at_utc"],
            "reg_close_time":b["reg_close_time"],"created_at_utc":NOW.isoformat(),
            "matches":[{**m,"market_p":m["p"],"top_players_home":[{"name":"Player","minutes":900}]} for m in b["matches"]]}
        self.assertEqual(player_report(b,d,{},NOW)[0]["sides"]["home"]["key_players"][0]["minutes"],900)
        d["source_snapshot_sha256"]="b"*64
        self.assertEqual(player_report(b,d,{},NOW)[0]["sides"]["home"]["key_players"],[])
    def test_window_comparison_only_complete_fresh(self):
        h={"complete":True,"fresh_21d":True,"points_per_match":2,"xg":1.5}
        a={"complete":True,"fresh_21d":True,"points_per_match":1,"xg":None}
        self.assertEqual(compare_window(h,a)["differences"],{"points_per_match":1})
        self.assertIsNone(compare_window(h,{**a,"complete":False})["differences"])
        self.assertIsNone(compare_window(h,{**a,"fresh_21d":False})["differences"])
    def test_no_guess_league(self):
        b=base();s={"matches":[{**m,"match_start":(NOW+timedelta(hours=2)).isoformat()} for m in b["matches"]]}
        p=player_report(b,{},{},NOW)
        rows=cards(s,b,{},[],p,NOW)
        self.assertEqual(len(rows),13)
        self.assertIn("exact_league_fixture_missing",rows[0]["gaps"])
        self.assertIn("player_stats_missing",rows[0]["gaps"])
