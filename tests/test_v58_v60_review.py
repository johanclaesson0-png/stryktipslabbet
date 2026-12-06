import tempfile,unittest
from datetime import datetime,timezone,date,timedelta
from pathlib import Path
from scripts.collect import write_json
from scripts.v58_dates import correct_dates
from scripts.v37_alternative import SCHEMA as ALT_SCHEMA
from scripts.v55_results import SCHEMA as CAND_SCHEMA,REFERENCE,LICENSE
from scripts.v59_strength import build_strength,expected
from scripts.v58_v60_review import consolidated
NOW=datetime(2026,12,6,12,tzinfo=timezone.utc)

def fixture_docs():
    names=[f"club {i}" for i in range(20)]
    fs=[{"date":"2026-11-28","home":h,"away":a,"score":None} for h in names for a in names if h!=a]
    af=[{**m,"match_id":i+1,"finished":False} for i,m in enumerate(fs)]
    af[0].update(date="2026-11-29",finished=True)
    alt={"schema":ALT_SCHEMA,"source":"OpenLigaDB","league":"en.1","season":"2026-27","source_url":"https://api.openligadb.de/getmatchdata/pl/2026",
        "fetched_at_utc":NOW.isoformat(),"checked_at_utc":NOW.isoformat(),"fixtures":af,
        "matches":[{**af[0],"kickoff_utc":"2026-11-29T15:00:00+00:00","home_goals":2,"away_goals":1}]}
    cand={"schema":CAND_SCHEMA,"source":REFERENCE,"license":LICENSE,"fetched_at":NOW.isoformat(),
          "rows":[{"league":"en.1","date":"2026-11-29","home":fs[0]["home"],"away":fs[0]["away"],"score":[2,1]}]}
    return fs,alt,cand

class DateTests(unittest.TestCase):
    def test_exact_corroboration_and_immutability(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);fs,alt,cand=fixture_docs()
            write_json(p/"form/alternatives/openligadb/2026-27/en.1.json",alt);write_json(p/"v55/candidate.json",cand)
            out,audit=correct_dates(p,NOW,"2026-27","en.1",fs,[],[])
            self.assertEqual(len(audit),1);self.assertEqual(out[0]["date"],"2026-11-29");self.assertEqual(fs[0]["date"],"2026-11-28")
            self.assertEqual(correct_dates(p,NOW-timedelta(seconds=1),"2026-27","en.1",fs,[],[])[1],[])
    def test_conflict_never_corrected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);fs,alt,cand=fixture_docs()
            write_json(p/"form/alternatives/openligadb/2026-27/en.1.json",alt);write_json(p/"v55/candidate.json",cand)
            self.assertEqual(correct_dates(p,NOW,"2026-27","en.1",fs,[{**fs[0],"home_goals":1,"away_goals":1}],[])[1],[])
            cand["rows"][0]["score"]=[1,1];write_json(p/"v55/candidate.json",cand)
            self.assertEqual(correct_dates(p,NOW,"2026-27","en.1",fs,[],[])[1],[])

def league():
    keys=[((NOW.date()-timedelta(days=i)).isoformat(),"a","b") for i in range(1,11)]
    return {"due":dict.fromkeys(keys),"known":{k:(2,1) for k in keys},"conflicts":set(),"teams":{"a","b"}}
class StrengthTests(unittest.TestCase):
    def test_rating_and_adjusted_form(self):
        g=league();r=build_strength(g,NOW.date())
        self.assertTrue(r["rating_eligible"])
        self.assertGreater(r["teams"]["a"]["rating"],1500)
        self.assertGreater(r["teams"]["a"]["recent_adjusted_form"],0)
        self.assertEqual(r["teams"]["a"]["recent_matches"],5)
    def test_missing_data_blocks_rating(self):
        g=league();g["conflicts"].add(next(iter(g["known"])))
        self.assertFalse(build_strength(g,NOW.date())["rating_eligible"])
    def test_future_and_same_day_excluded(self):
        g=league();r=build_strength(g,NOW.date())
        k=(NOW.date().isoformat(),"a","b");g["due"][k]=None;g["known"][k]=(0,20)
        self.assertEqual(build_strength(g,NOW.date()),r)
    def test_same_day_order_independent(self):
        g=league();k=(next(iter(g["due"]))[0],"b","a");g["due"][k]=None;g["known"][k]=(1,0)
        r=build_strength(g,NOW.date())
        g["due"]=dict(reversed(list(g["due"].items())))
        self.assertEqual(build_strength(g,NOW.date()),r)

class ConsolidatedTests(unittest.TestCase):
    def test_missing_sources_and_closed(self):
        b={"draw_number":4983,"source_snapshot_sha256":"a"*64,"observed_at_utc":(NOW-timedelta(minutes=20)).isoformat(),
           "reg_close_time":(NOW+timedelta(hours=1)).isoformat(),
           "matches":[{"number":i,"home":f"Club {i}","away":f"Other {i}","p":[.6,.25,.15],"streck":[70,20,10]} for i in range(1,14)]}
        rows=consolidated(b,{},{},{},NOW)
        self.assertEqual(len(rows),13)
        self.assertIn("review_missing",rows[0]["gaps"])
        self.assertAlmostEqual(rows[0]["market_miss_probability"],.4)
        self.assertEqual(consolidated(b,{},{},{},NOW+timedelta(hours=1)),[])
