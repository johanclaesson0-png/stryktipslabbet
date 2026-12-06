from datetime import datetime, timezone
import unittest
from scripts.v91_actions_evidence import summarize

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

    def test_empty_is_not_failure(self):
        d=summarize({"workflow_runs":[]},datetime.now(timezone.utc))
        self.assertIsNone(d["max_observed_schedule_gap_minutes"])
        self.assertEqual(d["runs"],[])

if __name__=="__main__":
    unittest.main()
