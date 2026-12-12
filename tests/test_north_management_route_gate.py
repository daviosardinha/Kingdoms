"""Offline unit tests for host management route policy."""
import importlib.util
import pathlib
import unittest
from unittest.mock import patch
import subprocess

path = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "north-management-route-gate.py"
spec = importlib.util.spec_from_file_location("north_management_gate", path)
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


class ManagementRouteGateTests(unittest.TestCase):
    def test_management_route(self):
        self.assertTrue(gate.approved_host_route([{"dev": "vmnet99", "prefsrc": "10.4.99.254"}]))

    def test_student_route(self):
        self.assertFalse(gate.approved_host_route([{"dev": "vmnet10", "prefsrc": "10.4.10.254"}]))

    def test_physical_route(self):
        self.assertFalse(gate.approved_host_route([{"dev": "wlan0", "prefsrc": "192.168.1.245"}]))

    def test_wrong_source(self):
        self.assertFalse(gate.approved_host_route([{"dev": "vmnet99", "prefsrc": "10.4.10.254"}]))

    def test_missing_and_ambiguous_routes(self):
        self.assertFalse(gate.approved_host_route([]))
        self.assertFalse(gate.approved_host_route([{}, {}]))
        self.assertFalse(gate.approved_host_route(None))

    def test_non_unicast(self):
        self.assertFalse(gate.approved_host_route([{"type": "blackhole", "dev": "vmnet99", "prefsrc": "10.4.99.254"}]))

    @patch.object(gate.subprocess, "run", side_effect=subprocess.TimeoutExpired("ip", 5))
    def test_timeout_fails_closed(self, mocked):
        self.assertFalse(gate.check_target("dc01"))

    @patch.object(gate.subprocess, "run")
    def test_malformed_json_fails_closed(self, mocked):
        mocked.return_value.stdout = "not json"
        self.assertFalse(gate.check_target("dc01"))


if __name__ == "__main__":
    unittest.main()
