"""NORTH failed-start isolation cleanup, with no live VMware or network actions."""
import ast
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
PROVIDER = ROOT / "goad/provider/vagrant/vmware_kingdoms.py"
VAGRANT = ROOT / "goad/provider/vagrant/vagrant.py"


def extract_method(path, name):
    tree = ast.parse(path.read_text())
    method = next(n for n in ast.walk(tree)
                  if isinstance(n, ast.FunctionDef) and n.name == name)
    namespace = dict(os=os, re=re, subprocess=subprocess, Log=Mock())
    exec(compile(ast.Module(body=[method], type_ignores=[]),
                 str(path), "exec"), namespace)
    return namespace[name]


class FailedNorthStartTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.obj = Mock()
        self.obj.lab_name = "NORTH"
        self.obj.path = self.temp.name
        self.obj._course1_unwired.return_value = False
        self.obj._require_cached_sudo.return_value = True
        self.obj._script.return_value = "/project/scripts/provisioning-routes.sh"
        self.obj._apply_router_policy.return_value = True
        self.obj.goad_nomad_windows = ["GOAD-DC01", "GOAD-DC02", "GOAD-SRV02", "GOAD-WS01"]
        self.obj._running_instance_vms.return_value = ["GOAD-ROUTER", *self.obj.goad_nomad_windows[:-1]]
        self.vmxs = {}
        for name in self.obj.goad_nomad_windows:
            p = Path(self.temp.name) / ".vagrant" / "machines" / name / "vmware_desktop" / "id-dir" / "guest.vmx"
            p.parent.mkdir(parents=True)
            p.write_text('ethernet0.startConnected = "FALSE"\n')
            self.vmxs[name] = str(p)
        self.obj._vmx_path.side_effect = self.vmxs.get
        self.method = extract_method(PROVIDER, "_cleanup_failed_north_start")

    def test_partial_cleanup_never_connects_or_touches_powered_off_guest(self):
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0, "", "")) as run:
            self.assertTrue(self.method(self.obj))
        calls = [c.args[0] for c in run.call_args_list]
        self.assertIn("disable", calls[0])
        self.obj._apply_router_policy.assert_called_once_with("exercise")
        self.assertEqual(len(calls), 4)
        self.assertEqual([c[4] for c in calls[1:]], [self.vmxs[n] for n in self.obj.goad_nomad_windows[:-1]])
        self.assertTrue(all(c[3] == "disconnectNamedDevice" for c in calls[1:]))
        self.assertFalse(any(self.vmxs["GOAD-WS01"] in c for c in calls))

    def test_router_offline_does_not_prevent_route_removal(self):
        self.obj._running_instance_vms.return_value = []
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0, "", "")) as run:
            self.assertFalse(self.method(self.obj))
        self.assertIn("disable", run.call_args.args[0])
        self.obj._apply_router_policy.assert_not_called()

    def test_route_failure_still_attempts_other_cleanup(self):
        with patch("subprocess.run", side_effect=[
            subprocess.CompletedProcess([], 1, "", "route failure"),
            *[subprocess.CompletedProcess([], 0, "", "") for _ in range(3)]
        ]) as run:
            self.assertFalse(self.method(self.obj))
        self.assertEqual(run.call_count, 4)
        self.obj._apply_router_policy.assert_called_once_with("exercise")

    def test_unknown_inventory_fails_closed_after_route_removal(self):
        self.obj._running_instance_vms.return_value = None
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0, "", "")) as run:
            self.assertFalse(self.method(self.obj))
        self.assertEqual(run.call_count, 1)
        self.assertIn("disable", run.call_args.args[0])

    def test_foreign_vmx_never_modified_or_disconnected(self):
        foreign = Path(self.temp.name) / "foreign.vmx"
        foreign.write_text('ethernet0.startConnected = "FALSE"\n')
        self.vmxs["GOAD-SRV02"] = str(foreign)
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0, "", "")) as run:
            self.assertFalse(self.method(self.obj))
        self.assertFalse(any(str(foreign) in c.args[0] for c in run.call_args_list))

    def test_persistent_drift_is_not_rewritten(self):
        p = Path(self.vmxs["GOAD-WS01"])
        p.write_text('ethernet0.startConnected = "TRUE"\n')
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0, "", "")):
            self.assertFalse(self.method(self.obj))
        self.assertIn('"TRUE"', p.read_text())

    def test_unowned_instance_never_touched(self):
        self.obj._course1_unwired.return_value = True
        with patch("subprocess.run") as run:
            self.assertFalse(self.method(self.obj))
        run.assert_not_called()

    def test_dispatch_preserves_failed_start_result(self):
        source = VAGRANT.read_text()
        self.assertIn("if north and not ready:", source)
        self.assertIn("restored = cleanup_failed_north()", source)
        self.assertIn("if not ready:", source)
        self.assertIn("if not restored:", source)


if __name__ == "__main__":
    unittest.main()
