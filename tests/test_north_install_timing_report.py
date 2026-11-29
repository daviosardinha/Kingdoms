"""Offline timing report regressions; no VMware or network needed."""
import json
from pathlib import Path
import tempfile
import unittest

from goad.course1_install_timing_report import read_receipt, report, duration


class NorthTimingReportTests(unittest.TestCase):
    def setUp(self):
        self.data = {
            "schema_version": 1, "instance_id": "34a864-north-vmware",
            "attempt_id": "20261129T120000Z-123456abcdef",
            "status": "completed", "partial": False,
            "recorded_elapsed": 100, "provider_elapsed": 40,
            "ansible_elapsed": 60,
            "phases": [
                {"label": "outer", "seconds": 40, "outcome": "succeeded"},
                {"label": "inner", "seconds": 30, "outcome": "succeeded"},
            ],
            "ansible_phases": [
                {"label": "Playbook one", "seconds": 50, "outcome": "succeeded", "kind": "phase"},
                {"label": "Playbook attempt one", "seconds": 45, "outcome": "succeeded",
                 "kind": "playbook_attempt"},
                {"label": "Isolation", "seconds": 10, "outcome": "succeeded", "kind": "phase"},
            ],
        }

    def test_receipt_wall_clock_not_sum_of_nested_rows(self):
        output = report(self.data)
        self.assertIn("Recorded invocation wall time: 100.0s", output)
        self.assertIn("Provider observations (may overlap)", output)
        self.assertIn("Nested Ansible attempts", output)
        self.assertLess(output.index("Playbook one"), output.index("Isolation"))
        self.assertLess(output.index("Isolation"), output.index("Playbook attempt one"))

    def test_partial_is_labelled_lower_bound(self):
        self.data["partial"] = True
        self.assertIn("100.0s (lower bound)", report(self.data))

    def test_invalid_durations_fail(self):
        for value in (True, -1, float("nan"), float("inf"), "100"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                duration(value)

    def test_exact_receipt_and_north_identity(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / (self.data["attempt_id"] + ".json")
            path.write_text(json.dumps(self.data))
            self.assertEqual(read_receipt(path), self.data)
            self.data["instance_id"] = "34a864-goad-vmware"
            path.write_text(json.dumps(self.data))
            with self.assertRaises(ValueError):
                read_receipt(path)
