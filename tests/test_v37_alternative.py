import unittest
from datetime import datetime,timezone
from scripts.v37_alternative import parse, assess, SCHEMA, LEAGUES
NOW=datetime(2026,12,5,20,tzinfo=timezone.utc)

def fixture(i,h,a,day="2026-11-28",finished=True,score=(1,0)):
    return {"matchID":i,"leagueShortcut":"pl","matchDateTimeUTC":day+"T15:00:00",
            "team1":{"teamId":h,"teamName":"Club "+str(h)},
            "team2":{"teamId":a,"teamName":"Club "+str(a)},
            "matchIsFinished":finished,
            "matchResults":[{"resultTypeID":2,"pointsTeam1":score[0],"pointsTeam2":score[1]}]}

def sample():
    # 20 teams, full ordered schedule, five finished fixtures per team.
    rows=[];i=0
    for h in range(1,21):
        for a in range(1,21):
            if h==a:continue
            i+=1
            done=(a-h)%20 in (1,2,3)
            rows.append(fixture(i,h,a,"2026-11-28" if done else "2027-01-10",done))
    return rows

class AlternativeTests(unittest.TestCase):
    def test_explicit_provider_aliases(self):
        from scripts.v37_alternative import canonical
        for a,b in (("FC Arsenal","Arsenal"),("FC Liverpool","Liverpool"),("Brentford F.C.","Brentford"),("TSG Hoffenheim","TSG 1899 Hoffenheim")):
            self.assertEqual(canonical(a),canonical(b))
        self.assertNotEqual(canonical("FC Liverpool"),canonical("Everton"))
    def test_explicit_final_and_kickoff(self):
        d=parse([fixture(5,1,2)],"en.1",2026,NOW)
        self.assertEqual(d["matches"][0]["match_id"],5)
        self.assertEqual(d["matches"][0]["kickoff_utc"],"2026-11-28T15:00:00+00:00")
        self.assertEqual(d["license"],"ODbL-1.0")
    def test_not_finished_excluded(self):
        self.assertFalse(parse([fixture(5,1,2,finished=False)],"en.1",2026,NOW)["matches"])
    def test_wrong_league(self):
        m=fixture(5,1,2);m["leagueShortcut"]="wrong"
        with self.assertRaises(ValueError):parse([m],"en.1",2026,NOW)
    def test_duplicate_identity(self):
        with self.assertRaises(ValueError):parse([fixture(5,1,2),fixture(5,2,1)],"en.1",2026,NOW)
    def test_incomplete_fixture_list_rejected(self):
        d=parse([fixture(5,1,2)],"en.1",2026,NOW)
        self.assertFalse(assess(d,[],"2026-12-05",NOW)["eligible"])
    def test_complete_comparable_source(self):
        d=parse(sample(),"en.1",2026,NOW)
        primary=d["matches"][:20]
        # Both sets use the same scores and dates, but the original is older.
        # Move only non-overlapping candidate fixtures to a later date.
        ids={m["match_id"] for m in d["matches"][20:]}
        for m in d["matches"]+d["fixtures"]:
            if m["match_id"] in ids:
                m["date"]="2026-12-01"
                m["kickoff_utc"]="2026-12-01T15:00:00+00:00"
        self.assertTrue(assess(d,primary,"2026-12-05",NOW)["eligible"])
    def test_historical_gap_rejected(self):
        d=parse(sample(),"en.1",2026,NOW)
        d["matches"].pop()
        self.assertFalse(assess(d,[],"2026-12-05",NOW)["eligible"])
    def test_conflicting_primary_rejected(self):
        d=parse(sample(),"en.1",2026,NOW)
        p=[{**m} for m in d["matches"][:20]]
        p[0]["home_goals"]=9
        self.assertFalse(assess(d,p,"2026-12-05",NOW)["eligible"])
    def test_future_cache_rejected(self):
        d=parse(sample(),"en.1",2026,NOW)
        d["checked_at_utc"]="2026-12-06T00:00:00+00:00"
        self.assertFalse(assess(d,[],"2026-12-05",NOW)["eligible"])

class UpstreamTests(unittest.TestCase):
    def test_txt_preserves_dates_and_ignores_unplayed(self):
        from scripts.v37_upstream import parse_txt, improvement
        txt="= English Premier League 2026/27\n▪ Matchday 1\n  Sat Nov 28 2026\n"
        txt+="".join(f"    15:00  Club {i} FC v Rival {i} FC 2-1 (1-0)\n" for i in range(1,21))
        txt+="  Tue Dec 1\n    20:00  Hull City AFC v Coventry City FC 1-0\n"
        txt+="  Sat Dec 5\n    15:00  Arsenal FC v Chelsea FC 4-0\n"
        rows=parse_txt(txt,2026,"en.1",NOW)
        self.assertEqual(len(rows),21)
        self.assertTrue(improvement(rows[:20],rows))
        self.assertFalse(improvement(rows[:20],[{**m,"away_goals":8} for m in rows]))
        self.assertEqual(rows[-1]["home"],"hull")
    def test_upstream_same_latest_date_fills_missing_results(self):
        from scripts.v37_upstream import improvement
        old=[{"date":"2026-09-20","home":"West Ham","away":"Bristol City","home_goals":1,"away_goals":0}]
        added={"date":"2026-09-19","home":"Hull","away":"Coventry","home_goals":2,"away_goals":1}
        new=[{**old[0],"home":"west ham united","away":"bristol city"},added]
        self.assertTrue(improvement(old,new))
        self.assertFalse(improvement(old,[{**new[0],"home_goals":2},added]))
        self.assertFalse(improvement(old,[added]))
        self.assertFalse(improvement(old,new+[dict(added,date="2026-09-18")]))
        self.assertFalse(improvement(old,new+[new[0]]))
        self.assertFalse(improvement(old+old,new))

    def test_txt_reject_wrong_league(self):
        from scripts.v37_upstream import parse_txt
        with self.assertRaises(ValueError):
            parse_txt("= English Premier League 2026/27\n",2026,"en.2",NOW)

    def test_txt_reject_wrong_season(self):
        from scripts.v37_upstream import parse_txt
        with self.assertRaises(ValueError):
            parse_txt("= English Premier League 2025/26\n",2026,"en.1",NOW)

class OfficialLinkTests(unittest.TestCase):
    def test_exact_pair_and_preobservation_result(self):
        from scripts.v36_v37_quality import link_official_fixtures
        rows=[{"draw":4981,"date":"2026-11-28","home":"hull city","away":"coventry city","hg":1,"ag":0}]
        snaps={4981:{"observed_at_utc":"2026-11-28T10:00:00+00:00","matches":[{"number":1,"home":"Hull","away":"Coventry","match_start":"2026-11-28T15:00:00+00:00"}]}}
        results={4981:{"draw_number":4981,"observed_at_utc":"2026-11-28T20:00:00+00:00","outcome":"1"*13}}
        d=link_official_fixtures(rows,snaps,results,NOW)
        self.assertEqual(d[0]["official_scheduled_kickoff"],"2026-11-28T15:00:00+00:00")
        results[4981]["outcome"]="2"*13
        self.assertNotIn("official_scheduled_kickoff",link_official_fixtures(rows,snaps,results,NOW)[0])
    def test_late_facit_rejected(self):
        from scripts.v36_v37_quality import link_official_fixtures
        rows=[{"draw":4981,"date":"2026-11-28","home":"hull city","away":"coventry city","hg":1,"ag":0}]
        snaps={4981:{"observed_at_utc":"2026-11-28T10:00:00+00:00","matches":[{"number":1,"home":"Hull","away":"Coventry","match_start":"2026-11-28T15:00:00+00:00"}]}}
        results={4981:{"draw_number":4981,"observed_at_utc":"2026-12-06T20:00:00+00:00","outcome":"1"*13}}
        self.assertNotIn("official_scheduled_kickoff",link_official_fixtures(rows,snaps,results,NOW)[0])

class ReviewedCorrectionTests(unittest.TestCase):
    def test_only_exact_verified_match_is_corrected(self):
        from scripts.v37_alternative import reviewed_rows
        row={"match_id":11,"date":"2026-09-12","home":"bournemouth","away":"brentford","home_goals":2,"away_goals":1}
        doc={"league":"en.1","season":"2026-27","matches":[row,{**row,"match_id":12,"date":"2026-09-13"}]}
        primary=[{**row,"away_goals":2}]
        rows,corrections=reviewed_rows(doc,primary,NOW)
        self.assertEqual((rows[0]["home_goals"],rows[0]["away_goals"]),(2,2))
        self.assertEqual(rows[1]["away_goals"],1)
        self.assertEqual(row["away_goals"],1)
        self.assertEqual(len(corrections),1)
        self.assertEqual(len(corrections[0]["sources"]),2)
        self.assertEqual(reviewed_rows(doc,[],NOW)[1],[])
