"""Installed NORTH router time gate: offline, mocked host operations."""
import ast
from pathlib import Path
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

SOURCE = Path(__file__).resolve().parents[1] / "goad/provider/vagrant/vmware_kingdoms.py"


def extract(name, clock):
    method = next(n for n in ast.walk(ast.parse(SOURCE.read_text()))
                  if isinstance(n, ast.FunctionDef) and n.name == name)
    namespace = dict(Log=Mock(), subprocess=subprocess, time=clock)
    exec(compile(ast.Module(body=[method], type_ignores=[]), str(SOURCE), "exec"), namespace)
    return namespace[name]


class InstalledRouterTimeTests(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        self.clock = SimpleNamespace(monotonic=lambda: self.now, sleep=self.advance)
        self.gate = extract("_wait_north_router_time_ready", self.clock)
        self.provider = Mock()
        self.provider.lab_name = "NORTH"
        self.provider._script.return_value = "/project/scripts/router-ssh.sh"
        self.provider._provider_env.return_value = {"GOAD_PROVIDER_DIR": "/owned/provider"}

    def advance(self, seconds):
        self.now += seconds

    def test_waits_until_chrony_contract_passes(self):
        with patch("subprocess.run", side_effect=[
            subprocess.CompletedProcess([], 1, "", "not synchronized"),
            subprocess.CompletedProcess([], 0, "Leap status : Normal", ""),
        ]) as run:
            self.assertTrue(self.gate(self.provider))
        self.assertEqual(run.call_count, 2)
        self.assertEqual(self.now, 3)
        args = run.call_args.args[0]
        self.assertEqual(args[:2], ["bash", "/project/scripts/router-ssh.sh"])
        for token in ("systemctl is-active --quiet chrony", "chronyc waitsync 1 1 0 1",
                      "chronyc tracking", "Normal", r"10\\.4\\.20\\.1:123"):
            self.assertIn(token, args[2])
        for token in ("makestep", "restart", "resync", "vmrun", "vagrant"):
            self.assertNotIn(token, args[2])

    def test_unsynchronized_router_fails_with_bounded_budget(self):
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 1, "", "")) as run:
            self.assertFalse(self.gate(self.provider, timeout=7))
        self.assertEqual(run.call_count, 3)
        self.assertEqual(self.now, 7)
        self.assertEqual(run.call_args.kwargs["timeout"], 1)

    def test_transport_timeout_is_not_readiness(self):
        with patch("subprocess.run", side_effect=subprocess.TimeoutExpired("ssh", 1)):
            self.assertFalse(self.gate(self.provider, timeout=3))

    def test_missing_router_helper_fails_closed(self):
        self.provider._script.return_value = None
        with patch("subprocess.run") as run:
            self.assertFalse(self.gate(self.provider))
        run.assert_not_called()

    def start_provider(self, profile):
        obj = Mock()
        obj.lab_name = profile
        obj.goad_nomad_windows = ["GOAD-DC01", "GOAD-DC02"]
        obj.get_runtime_mode.return_value = "exercise"
        obj._vmx_path.side_effect = lambda name: "/owned/" + name + ".vmx"
        obj._sync_goad_nomad_inventories.return_value = True
        obj._sync_goad_nomad_vagrantfile_compatibility.return_value = True
        obj._bring_up_router.return_value = True
        obj._wait_north_router_time_ready.return_value = False
        obj._apply_router_policy.return_value = False
        return obj

    def test_windows_start_blocks_before_routes_or_poweron(self):
        start = extract("_start_existing_instance", self.clock)
        obj = self.start_provider("NORTH")
        with patch("subprocess.run") as run:
            self.assertFalse(start(obj))
        obj._wait_north_router_time_ready.assert_called_once_with()
        obj._apply_router_policy.assert_not_called()
        obj._enable_provisioning_routes.assert_not_called()
        run.assert_not_called()

    def test_router_only_start_remains_available(self):
        start = extract("_start_existing_instance", self.clock)
        obj = self.start_provider("NORTH")
        self.assertTrue(start(obj, "GOAD-ROUTER"))
        obj._wait_north_router_time_ready.assert_not_called()

    def test_other_profiles_do_not_use_north_time_gate(self):
        start = extract("_start_existing_instance", self.clock)
        obj = self.start_provider("GOAD")
        self.assertFalse(start(obj))
        obj._wait_north_router_time_ready.assert_not_called()
        obj._apply_router_policy.assert_called_once_with("provisioning")


if __name__ == "__main__":
    unittest.main()
