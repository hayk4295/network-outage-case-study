import json
import subprocess
import sys
import unittest
from pathlib import Path

from outage import analyze

ROOT = Path(__file__).resolve().parent


class CaseTests(unittest.TestCase):
    def setUp(self):
        self.case = json.loads((ROOT / "example-case.json").read_text())

    def test_overlap_and_initial_unknown(self):
        report = analyze(self.case)
        self.assertEqual(report["services"]["office portal"]["modeled_down_seconds"], 420)
        self.assertEqual(report["services"]["guest sign-in"]["modeled_down_seconds"], 480)
        self.assertEqual(report["services"]["guest sign-in"]["unknown_before_first_check_seconds"], 360)
        self.assertEqual(report["any_service_modeled_down_seconds"], 600)

    def test_unresolved_recovery(self):
        self.case["events"].pop()
        report = analyze(self.case)
        guest = report["services"]["guest sign-in"]
        self.assertTrue(guest["intervals"][0]["still_down_at_window_end"])
        self.assertEqual(guest["modeled_down_seconds"], 720)
        self.assertEqual(report["any_service_modeled_down_seconds"], 840)

    def test_timeline_order_after_normalizing_offsets(self):
        self.case["events"][0]["time"] = "2026-12-12T13:00:00+04:00"
        self.case["events"].reverse()
        self.assertEqual(analyze(self.case)["timeline"][0]["id"], "E01")

    def test_conflicting_observations_fail(self):
        self.case["events"].append(dict(self.case["events"][0], id="duplicate-state", kind="down"))
        with self.assertRaisesRegex(ValueError, "conflicting observations"):
            analyze(self.case)

    def test_no_observation_is_unknown_not_down(self):
        self.case["services"].append("untested")
        untested = analyze(self.case)["services"]["untested"]
        self.assertEqual(untested["unknown_before_first_check_seconds"], 1080)
        self.assertEqual(untested["modeled_down_seconds"], 0)

    def test_duplicate_id_rejected(self):
        self.case["events"].append(self.case["events"][0].copy())
        with self.assertRaisesRegex(ValueError, "duplicate evidence id"):
            analyze(self.case)

    def test_cli_json_and_validation_error(self):
        command = [sys.executable, str(ROOT / "outage.py")]
        output = subprocess.run(command + [str(ROOT / "example-case.json"), "--json"],
                                check=True, text=True, capture_output=True)
        self.assertEqual(json.loads(output.stdout)["any_service_modeled_down_seconds"], 600)
        failed = subprocess.run(command + [str(ROOT / "missing.json")],
                                text=True, capture_output=True)
        self.assertEqual(failed.returncode, 2)
        self.assertIn("Error:", failed.stderr)


if __name__ == "__main__":
    unittest.main()
