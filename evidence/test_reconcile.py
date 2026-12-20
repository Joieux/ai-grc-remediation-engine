import copy
import json
import subprocess
import sys
import unittest
from pathlib import Path

from reconcile import plan

ROOT = Path(__file__).resolve().parent


class ReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads((ROOT / "examples/report.json").read_text())
        self.ledger = json.loads((ROOT / "examples/previous.json").read_text())

    def test_routes_create_update_hold_and_close(self):
        outcome = plan(self.report, self.ledger)
        self.assertEqual({"hold_missing", "create", "update", "propose_close"},
                         {action["action"] for action in outcome["actions"]})
        self.assertIn("quality-review-prod", {item["asset"] for item in outcome["next_ledger"]["open"]})

    def test_replay_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "stale or replayed"):
            plan(self.report, plan(self.report, self.ledger)["next_ledger"])

    def test_stable_findings_do_not_open_duplicate_tickets(self):
        prior = plan(self.report, self.ledger)["next_ledger"]
        self.report["as_of"] = "2026-12-21T12:00:00Z"
        self.assertEqual(["hold_missing"], [a["action"] for a in plan(self.report, prior)["actions"]])

    def test_duplicate_observation_rejected(self):
        self.report["controls"].append(copy.copy(self.report["controls"][0]))
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            plan(self.report, self.ledger)

    def test_unknown_does_not_close(self):
        self.report["controls"][0]["status"] = "unknown"
        self.assertNotIn("propose_close", {a["action"] for a in plan(self.report, self.ledger)["actions"]})

    def test_metadata_not_forwarded(self):
        self.report["controls"][0]["raw_prompt"] = "synthetic confidential string"
        self.assertNotIn("raw_prompt", json.dumps(plan(self.report, self.ledger)))

    def test_cli_end_to_end(self):
        run = subprocess.run([sys.executable, str(ROOT/"reconcile.py"), str(ROOT/"examples/report.json"),
                              str(ROOT/"examples/previous.json")], capture_output=True, text=True, check=True)
        self.assertEqual("offline_preview_only", json.loads(run.stdout)["mode"])


if __name__ == "__main__":
    unittest.main()
