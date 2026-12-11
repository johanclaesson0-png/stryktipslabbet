import tempfile,unittest
from datetime import datetime,timezone,date
from pathlib import Path
from unittest.mock import patch
from scripts.v52_v54_profiles import gaps,window,profile
from scripts.v53_cup_load import discover,parse,cup_load
from scripts.v49_v51_experiment import prior_rows
from scripts.collect import write_json
NOW=datetime(2026,12,6,12,tzinfo=timezone.utc)

def group():
    due={};known={};verified={}
    for i,day in enumerate(("2026-11-18","2026-11-24","2026-11-28","2026-12-01","2026-12-03")):
        k=(day,"norwich","club "+str(i));due[k]={"date":day,"home":k[1],"away":k[2]}
        known[k]=(2,1);verified[k]={"id":str(i),"date":day,"league":"en.2","home":k[1],"away":k[2],"xg_home":1.5,"xg_away":.8}
    return {"due":due,"known":known,"verified":verified,"conflicts":set()}

class ProfilesTests(unittest.TestCase):
    def test_strict_home_away_windows(self):
        g=group();p=profile(g,"norwich",NOW.date(),[])
        self.assertEqual(p["windows"]["overall"]["points_per_match"],3)
        self.assertEqual(p["windows"]["home"]["goals_for"],10)
        self.assertEqual(p["windows"]["home"]["xga"],.8)
        self.assertIsNone(p["windows"]["away"]["points_per_match"])
        self.assertIsNone(p["cup_load"]["actual_rest_days"])
    def test_missing_score_blocks_profile(self):
        g=group();k=max(g["known"]);del g["known"][k];del g["verified"][k]
        w=window(g,sorted(g["due"],reverse=True),"norwich")
        self.assertEqual(w["confirmed"],4)
        self.assertIsNone(w["goals_for"])
        self.assertIsNone(w["xg"])
    def test_distinguish_missing_xg_and_result(self):
        g=group();k=max(g["known"]);g["conflicts"].add(k);del g["verified"][k]
        r=gaps(g,list(g["verified"].values()),"en.2",NOW.date())
        self.assertEqual(len(r),1)
        self.assertIn("result_conflict",r[0]["issues"])
        self.assertIn("xg_record_missing",r[0]["issues"])
    def test_exact_cup_catalog_only(self):
        item={"leagueName":"UEFA Champions League","leagueSeason":"2026","leagueShortcut":"cl26"}
        self.assertEqual(discover([item],2026)["ucl"],"cl26")
        self.assertIsNone(discover([item,item],2026)["ucl"])
        self.assertIsNone(discover([{**item,"leagueName":"Women's Champions League"}],2026)["ucl"])
        self.assertIsNone(discover([item],2025)["ucl"])
    def test_cup_catalog_current_season_and_reviewed_duplicate(self):
        def item(name,shortcut,ident,season="2026"):
            return {"leagueName":name,"leagueSeason":season,"leagueShortcut":shortcut,"leagueId":ident}
        main=item("Champions League 2026/2027","ucl",4946)
        other=item("Champions League 2026/27","ucl2026",5997)
        europa=item("Europa League 2026/27","uel2026",6000)
        conference=item("Conference League 2026/27","uecl2026",6015)
        women=item("UEFA Women's Champions League","WCL",6031)
        got=discover([main,other,europa,conference,women],2026)
        self.assertEqual(got,{"fa_cup":None,"efl_cup":None,"ucl":"ucl","uel":"uel2026","uecl":"uecl2026"})
        self.assertIsNone(discover([main,{**other,"leagueId":123}],2026)["ucl"])
        self.assertIsNone(discover([main,other,item("Champions League","third",44)],2026)["ucl"])
        self.assertIsNone(discover([main,main],2026)["ucl"])
        self.assertIsNone(discover([item("Europa League 2025/26","old",11)],2026)["uel"])
        self.assertIsNone(discover([item("Europa League 2026/27","wrong",12,"2025")],2026)["uel"])
        self.assertIsNone(discover([item("UEFA Women's Champions League 2026/27","women",13)],2026)["ucl"])

    def test_cup_finished_and_cutoff(self):
        m={"matchID":5,"leagueShortcut":"cl26","matchDateTimeUTC":"2026-12-02T20:00:00",
           "team1":{"teamId":1,"teamName":"Norwich"},"team2":{"teamId":2,"teamName":"Arsenal"},
           "matchIsFinished":True,"matchResults":[{"resultTypeID":2,"pointsTeam1":1,"pointsTeam2":2}]}
        r=parse([m],"ucl","cl26",2026,NOW)
        self.assertEqual(len(r["rows"]),1)
        self.assertEqual(cup_load(r["rows"],"norwich",NOW.date())["observed_cup_7d"],1)
        self.assertFalse(cup_load(r["rows"],"norwich",NOW.date())["complete"])
        self.assertEqual(parse([{**m,"matchIsFinished":False}],"ucl","cl26",2026,NOW)["rows"],[])
    def test_cup_duplicates_not_counted(self):
        r={"date":"2026-12-02","home":"norwich","away":"arsenal","competition":"ucl"}
        self.assertEqual(cup_load([r,{**r,"competition":"uel"}],"norwich",NOW.date())["observed_cup_14d"],0)
        self.assertEqual(cup_load([r],"norwich",NOW.date(),[("2026-12-02","norwich","arsenal")])["observed_cup_14d"],0)
    def test_qualified_alternative_reused(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);names=[f"Club {i}" for i in range(20)]
            fixtures=[{"date":"2026-12-02","home":h,"away":a,"score":None} for h in names for a in names if h!=a]
            write_json(p/"v46_v48/en.1-schedule.json",{"schema":"v48-fixtures-v1","season":"2026-27","fetched_at":NOW.isoformat(),"fixtures":fixtures})
            row={"date":"2026-12-02","home":"Club 0","away":"Club 1","home_goals":2,"away_goals":0}
            with patch("scripts.v37_alternative.choose",return_value=([row],{"eligible":True})):
                groups,_=prior_rows(p,NOW)
            self.assertEqual(groups["en.1"]["alternative_added"],1)
            self.assertEqual(groups["en.1"]["known"][("2026-12-02","club 0","club 1")],(2,0))
            with patch("scripts.v37_alternative.choose",return_value=([row],{"eligible":False})):
                groups,_=prior_rows(p,NOW)
            self.assertEqual(groups["en.1"]["alternative_added"],0)

    def test_raw_official_score_and_hash(self):
        import json,hashlib
        from datetime import timedelta
        from scripts.v52_official_scores import extract
        from scripts.publish import LIVE,RESULT
        close=NOW-timedelta(days=1,hours=1)
        kick=close+timedelta(minutes=1)
        seen=close+timedelta(hours=3)
        s={"schema":LIVE,"draw_number":4982,"observed_at_utc":(close-timedelta(hours=1)).isoformat(),"reg_close_time":close.isoformat(),
           "matches":[{"number":i,"home":f"Club {i}","away":f"Other {i}","odds":[2.,3.,4.],"streck":[50,30,20],"match_start":kick.isoformat()} for i in range(1,14)]}
        events=[{"eventNumber":i,"outcome":"1","cancelled":False,"participantType":"Team",
                 "participants":[{"type":"home","name":f"Club {i}"},{"type":"away","name":f"Other {i}"}],
                 "outcomeScore":{"home":2,"away":1},"matchId":i} for i in range(1,14)]
        data={"result":{"drawNumber":4982,"productName":"Stryktipset","cancelled":False,"events":events,
                         "distribution":[{"name":str(i)+" rätt","amount":i} for i in range(10,14)]}}
        raw=json.dumps(data).encode()
        o={"schema":RESULT,"draw_number":4982,"observed_at_utc":seen.isoformat(),"outcome":"1"*13,
           "payouts":{str(i):i for i in range(10,14)},"sha256":hashlib.sha256(raw).hexdigest()}
        self.assertEqual(len(extract(raw,o,s,NOW)),13)
        self.assertEqual(extract(raw,o,s,NOW)[0]["score"],(2,1))
        self.assertEqual(extract(raw+b" ",o,s,NOW),[])
        events[0]["outcomeScore"]={"home":0,"away":1}
        raw=json.dumps(data).encode();o["sha256"]=hashlib.sha256(raw).hexdigest()
        self.assertEqual(len(extract(raw,o,s,NOW)),12)

    def test_previous_qualified_day_not_claimed_current(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);names=[f"Club {i}" for i in range(20)]
            fixtures=[{"date":"2026-12-02","home":h,"away":a,"score":None} for h in names for a in names if h!=a]
            write_json(p/"v46_v48/en.1-schedule.json",{"schema":"v48-fixtures-v1","season":"2026-27","fetched_at":NOW.isoformat(),"fixtures":fixtures})
            write_json(p/"form/alternatives/openligadb/2026-27/en.1.json",{"checked_at_utc":"2026-12-05T22:00:00+00:00","fetched_at_utc":"2026-12-05T22:00:00+00:00","source_url":"https://api.openligadb.de/getmatchdata/pl/2026"})
            row={"date":"2026-12-02","home":"Club 0","away":"Club 1","home_goals":2,"away_goals":0}
            with patch("scripts.v37_alternative.choose",side_effect=[([],{"eligible":False}),([row],{"eligible":True})]) as choose:
                groups,_=prior_rows(p,NOW)
            self.assertEqual(groups["en.1"]["alternative_added"],1)
            self.assertEqual(groups["en.1"]["alternative_source"]["qualified_before_date"],"2026-12-05")
            self.assertEqual(choose.call_args.args[4],"2026-12-05")
