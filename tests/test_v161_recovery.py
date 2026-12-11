from datetime import datetime,timezone,timedelta
from pathlib import Path
import unittest
from scripts.v161_recovery import eligible,decision,run

NOW=datetime(2026,12,11,12,tzinfo=timezone.utc)
REPO="johanclaesson0-png/stryktipslabbet"

def event(**kw):
    return {"workflow_run":{"name":"V41 – oberoende driftkontroll","event":"schedule","conclusion":"failure","head_branch":"main","head_repository":{"full_name":REPO},"run_attempt":1,"run_started_at":(NOW-timedelta(minutes=2)).isoformat(),"updated_at":(NOW-timedelta(minutes=1)).isoformat(),**kw}}

def fixture(age=10,built=5,hours=20):
    s={"schema":"stryktipslabbet-live-snapshot-v7","draw_number":9999,"observed_at_utc":(NOW-timedelta(minutes=age)).isoformat(),"reg_close_time":(NOW+timedelta(hours=hours)).isoformat(),"sha256":"test","matches":[{"number":i,"home":f"H{i}","away":f"A{i}","odds":[2,3,4],"streck":[50,25,25]} for i in range(1,14)]}
    r={"schema":"v41-weekly-cycle-v1","draw_number":9999,"source_snapshot_sha256":"test","generated_at":(NOW-timedelta(minutes=built)).isoformat(),"mode":"prospective"}
    return s,r

class RecoveryTests(unittest.TestCase):
    def test_only_first_failed_trusted_scheduled_heartbeat(self):
        self.assertTrue(eligible(event(),REPO,NOW))
        for kw in ({"event":"workflow_dispatch"},{"conclusion":"success"},{"head_branch":"feature"},{"head_repository":{"full_name":"other/repo"}},{"run_attempt":2},{"updated_at":(NOW-timedelta(hours=2)).isoformat()},{"name":"Other"}):
            self.assertFalse(eligible(event(**kw),REPO,NOW))
    def test_current_or_already_fixed(self):
        s,r=fixture()
        self.assertEqual(decision(s,r,NOW),(False,"already_healthy"))
    def test_stale_observation_due(self):
        s,r=fixture(130,100)
        self.assertEqual(decision(s,r,NOW),(True,"scheduled_observation_due"))
    def test_does_not_override_source_throttle(self):
        s,r=fixture(130,5,72)
        self.assertEqual(decision(s,r,NOW),(False,"existing_cadence_not_due"))
    def test_closed_and_unavailable(self):
        s,r=fixture(130,100,-1)
        self.assertEqual(decision(s,r,NOW),(False,"round_closed"))
        self.assertEqual(decision({},r,NOW),(False,"invalid_snapshot"))
        def unavailable(path):raise OSError("no response")
        self.assertEqual(run(event(),REPO,NOW,unavailable),(False,"public_evidence_unavailable"))
    def test_missing_report_recovery_requires_due_valid_open_snapshot(self):
        s,r=fixture(90,5)
        self.assertEqual(decision(s,None,NOW),(True,"scheduled_observation_due_report_unavailable"))
        self.assertEqual(decision(s,{},NOW),(True,"scheduled_observation_due"))
        r["generated_at"]=(NOW+timedelta(minutes=1)).isoformat()
        self.assertEqual(decision(s,r,NOW),(True,"scheduled_observation_due"))
        fresh,_=fixture(10,5)
        self.assertEqual(decision(fresh,None,NOW),(False,"report_unavailable"))
        self.assertEqual(decision(fresh,r,NOW),(False,"report_clock_unknown"))
        def reader(path):
            if path=="latest.json":return s
            raise OSError("report missing")
        self.assertEqual(run(event(),REPO,NOW,reader),(True,"scheduled_observation_due_report_unavailable"))
        self.assertEqual(run(event(run_attempt=2),REPO,NOW,reader),(False,"ineligible_heartbeat"))
    def test_normal_workflow_and_heartbeat_scope_preserved(self):
        root=Path(__file__).resolve().parents[1]
        w=(root/".github/workflows/stryktipslabbet.yml").read_text()
        self.assertIn("workflows: ['V41 – oberoende driftkontroll']",w)
        self.assertIn("github.event.workflow_run.head_repository.full_name == github.repository",w)
        self.assertIn("github.event.workflow_run.run_attempt == 1",w)
        self.assertIn("needs.recovery_gate.outputs.run == 'true'",w)
        self.assertIn("format('stryktipslabbet-noop-{0}', github.run_id)",w)
        self.assertIn("cron: '17,47 * * * *'",w)
        self.assertNotIn("actions: write",w)
        # GitHub propagates a skipped dependency down a chain unless a status
        # condition explicitly handles it. Never deploy a failed/skipped build.
        self.assertIn("needs: build\n    # An intentionally skipped recovery gate must not skip a successful build\u0027s deployment.\n    if: always() && !cancelled() && needs.build.result == \u0027success\u0027",w)
        self.assertIn("needs: deploy\n    if: always() && !cancelled() && needs.deploy.result == \u0027success\u0027",w)
