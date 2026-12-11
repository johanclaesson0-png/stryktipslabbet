from datetime import datetime, timezone
import unittest
from scripts.v91_actions_evidence import summarize, collect_evidence, URL

class ActionsEvidenceTests(unittest.TestCase):
    def test_schedule_gap_and_push_are_separate(self):
        now=datetime(2026,12,6,20,tzinfo=timezone.utc)
        def run(i,event,minute,status="completed"):
            return {"id":i,"event":event,"status":status,"conclusion":"success" if status=="completed" else None,
                    "created_at":f"2026-12-06T19:{minute}:00Z"}
        rows=[run(1,"schedule","00"),run(2,"push","10"),run(3,"schedule","47","in_progress"),run(1,"schedule","00")]
        d=summarize({"workflow_runs":rows},now)
        self.assertEqual(d["scheduled_runs"],2)
        self.assertEqual(d["max_observed_schedule_gap_minutes"],47)
        self.assertEqual(len(d["runs"]),3)
        self.assertIsNone(d["runs"][0]["conclusion"])
        self.assertEqual(d["model_effect"],0)
        self.assertEqual(d["latest_scheduled_age_minutes"],13)
        self.assertEqual(d["schedule_evidence_state"],"recent_creation_observed")
        self.assertEqual(d["latest_successful_scheduled_created_at"],"2026-12-06T19:00:00+00:00")

    def test_recent_manual_push_does_not_hide_schedule_gap(self):
        now=datetime(2026,12,6,20,tzinfo=timezone.utc)
        rows=[{"id":1,"event":"schedule","status":"completed","conclusion":"success","created_at":"2026-12-06T17:00:00Z"},{"id":2,"event":"push","status":"completed","conclusion":"success","created_at":"2026-12-06T19:59:00Z"}]
        d=summarize({"workflow_runs":rows},now)
        self.assertEqual(d["latest_scheduled_age_minutes"],180)
        self.assertEqual(d["schedule_evidence_state"],"no_recent_scheduled_run")
        self.assertEqual(summarize({"workflow_runs":rows[1:]},now)["schedule_evidence_state"],"unknown")

    def test_empty_is_not_failure(self):
        d=summarize({"workflow_runs":[]},datetime.now(timezone.utc))
        self.assertIsNone(d["max_observed_schedule_gap_minutes"])
        self.assertEqual(d["runs"],[])

    def test_scheduled_query_recovers_schedule_hidden_by_pushes(self):
        now=datetime(2026,12,6,20,tzinfo=timezone.utc)
        mixed=[{"id":i,"event":"push","created_at":"2026-12-06T19:59:00Z"} for i in range(1,51)]
        scheduled=[{"id":51,"event":"schedule","created_at":"2026-12-06T19:47:00Z","status":"completed","conclusion":"success"}]
        requests=[]
        def reader(url,headers):
            requests.append(url)
            return scheduled if url.endswith("event=schedule") else mixed
        d=collect_evidence({},reader,lambda:now)
        self.assertEqual(requests,[URL,URL+"&event=schedule"])
        self.assertEqual(d["scheduled_query_status"],"observed")
        self.assertEqual(d["latest_scheduled_age_minutes"],13)
        self.assertEqual(d["scheduled_runs"],1)
        self.assertEqual(len(d["runs"]),51)

    def test_failed_schedule_query_does_not_invent_evidence(self):
        now=datetime(2026,12,6,20,tzinfo=timezone.utc)
        def reader(url,headers):
            if url.endswith("event=schedule"):raise OSError("unavailable")
            return [{"id":1,"event":"push","created_at":"2026-12-06T19:59:00Z"}]
        d=collect_evidence({},reader,lambda:now)
        self.assertEqual(d["scheduled_query_status"],"unavailable")
        self.assertEqual(d["schedule_evidence_state"],"unknown")
        self.assertIsNone(d["latest_scheduled_created_at"])

if __name__=="__main__":
    unittest.main()
