"""NORTH failed-start isolation cleanup. All host commands are mocked."""
import ast
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from goad.course1_direct_winrm import EXPECTED
from goad.kingdoms_topology import load_course1_topology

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
        self.root = Path(self.temp.name) / "abcdef-north-vmware" / "provider"
        self.root.mkdir(parents=True)
        self.obj.path = str(self.root)
        self.obj._course1_unwired.return_value = False
        self.obj._require_cached_sudo.return_value = True
        self.obj._script.return_value = "/project/scripts/provisioning-routes.sh"
        self.obj._apply_router_policy.return_value = True
        self.vmxs = {}
        self.ids = {}
        layout = load_course1_topology()
        for name in [*EXPECTED, "GOAD-ROUTER"]:
            root = self.root / ".vagrant" / "machines" / name / "vmware_desktop"
            p = root / "id-dir" / "guest.vmx"
            p.parent.mkdir(parents=True)
            data = 'ethernet0.startConnected = "FALSE"\n'
            if name in EXPECTED:
                data += (
                    'ethernet0.connectionType = "nat"\n'
                    'ethernet0.present = "TRUE"\n'
                    'ethernet1.connectionType = "custom"\n'
                    'ethernet1.present = "TRUE"\n'
                    f'ethernet1.vnet = "{layout["windows"][name]["vmnet"]}"\n'
                    f'ethernet1.address = "{EXPECTED[name]}"\n'
                )
            p.write_text(data)
            self.ids[name] = root / "id"
            self.ids[name].write_text(str(p))
            self.vmxs[name] = str(p)
        self.running = [self.vmxs[name] for name in
                        ["GOAD-ROUTER", "GOAD-DC01", "GOAD-DC02", "GOAD-SRV02"]]
        self.calls = []
        self.route_rc = 0
        self.inventory_override = None
        self.disconnect_failure = None
        self.method = extract_method(PROVIDER, "_cleanup_failed_north_start")

    def fake_run(self, args, **kwargs):
        self.calls.append(args)
        if args[:4] == ["vmrun", "-T", "ws", "list"]:
            if self.inventory_override is not None:
                return self.inventory_override
            return subprocess.CompletedProcess(args, 0,
                "Total running VMs: %d\n%s\n" % (len(self.running), "\n".join(self.running)), "")
        if args[0] == "sudo" and "disable" in args:
            return subprocess.CompletedProcess(args, self.route_rc, "", "")
        if args[:4] == ["vmrun", "-T", "ws", "disconnectNamedDevice"]:
            if args[4] == self.disconnect_failure:
                return subprocess.CompletedProcess(args, 1, "", "injected failure")
            return subprocess.CompletedProcess(args, 0, "", "")
        raise AssertionError("Unexpected host command: " + repr(args))

    def cleanup(self):
        with patch("subprocess.run", side_effect=self.fake_run):
            return self.method(self.obj)

    def disconnected(self):
        return [c[4] for c in self.calls if c[:4] ==
                ["vmrun", "-T", "ws", "disconnectNamedDevice"]]

    def test_partial_cleanup_never_connects_or_touches_powered_off_guest(self):
        self.assertTrue(self.cleanup())
        self.assertIn("disable", self.calls[0])
        self.obj._apply_router_policy.assert_called_once_with("exercise")
        self.assertEqual(self.disconnected(), [self.vmxs[n] for n in
                         ["GOAD-DC01", "GOAD-DC02", "GOAD-SRV02"]])
        self.assertFalse(any("connectNamedDevice" in c for c in self.calls))

    def test_router_offline_does_not_prevent_route_removal(self):
        self.running = []
        self.assertFalse(self.cleanup())
        self.assertIn("disable", self.calls[0])
        self.obj._apply_router_policy.assert_not_called()
        self.assertEqual(self.disconnected(), [])

    def test_route_failure_still_attempts_other_cleanup(self):
        self.route_rc = 1
        self.assertFalse(self.cleanup())
        self.assertEqual(len(self.disconnected()), 3)
        self.obj._apply_router_policy.assert_called_once_with("exercise")

    def test_unknown_inventory_fails_closed_after_route_removal(self):
        self.inventory_override = subprocess.CompletedProcess([], 1, "", "unavailable")
        self.assertFalse(self.cleanup())
        self.assertIn("disable", self.calls[0])
        self.assertEqual(self.disconnected(), [])
        self.obj._apply_router_policy.assert_not_called()

    def test_ambiguous_inventory_fails_closed(self):
        self.inventory_override = subprocess.CompletedProcess(
            [], 0, "Total running VMs: 2\n" + self.vmxs["GOAD-DC01"] + "\n", "")
        self.assertFalse(self.cleanup())
        self.assertEqual(self.disconnected(), [])

    def test_foreign_vmx_never_modified_or_disconnected(self):
        foreign = Path(self.temp.name) / "foreign.vmx"
        foreign.write_text(Path(self.vmxs["GOAD-SRV02"]).read_text())
        self.ids["GOAD-SRV02"].write_text(str(foreign))
        self.running.append(str(foreign))
        self.assertFalse(self.cleanup())
        self.assertNotIn(str(foreign), self.disconnected())
        self.assertEqual(len(self.disconnected()), 2)

    def test_missing_registration_does_not_prevent_other_guest_cleanup(self):
        self.ids["GOAD-DC01"].unlink()
        self.assertFalse(self.cleanup())
        self.assertEqual(self.disconnected(),
                         [self.vmxs["GOAD-DC02"], self.vmxs["GOAD-SRV02"]])

    def test_linked_registration_never_authorizes_mutation(self):
        ident = self.ids["GOAD-DC01"]
        other = ident.with_name("foreign-id")
        ident.rename(other)
        ident.symlink_to(other)
        self.assertFalse(self.cleanup())
        self.assertNotIn(self.vmxs["GOAD-DC01"], self.disconnected())
        self.assertEqual(len(self.disconnected()), 2)

    def test_wrong_nic_contract_never_authorizes_disconnect(self):
        p = Path(self.vmxs["GOAD-DC02"])
        p.write_text(p.read_text().replace(EXPECTED["GOAD-DC02"], "00:00:00:00:00:00"))
        self.assertFalse(self.cleanup())
        self.assertNotIn(str(p), self.disconnected())
        self.assertEqual(len(self.disconnected()), 2)

    def test_persistent_drift_is_not_rewritten(self):
        p = Path(self.vmxs["GOAD-WS01"])
        p.write_text(p.read_text().replace('startConnected = "FALSE"', 'startConnected = "TRUE"'))
        self.assertFalse(self.cleanup())
        self.assertIn('startConnected = "TRUE"', p.read_text())

    def test_host_attestation_failure_blocks_router_but_not_independent_cleanup(self):
        self.obj._course1_unwired.return_value = True
        self.assertFalse(self.cleanup())
        self.assertIn("disable", self.calls[0])
        self.assertEqual(len(self.disconnected()), 3)
        self.obj._apply_router_policy.assert_not_called()

    def test_sudo_loss_still_permits_exact_local_nic_cleanup(self):
        self.obj._require_cached_sudo.return_value = False
        self.assertFalse(self.cleanup())
        self.assertFalse(any(c[0] == "sudo" for c in self.calls))
        self.assertEqual(len(self.disconnected()), 3)
        self.obj._apply_router_policy.assert_not_called()

    def test_router_exception_does_not_prevent_local_cleanup(self):
        self.obj._apply_router_policy.side_effect = OSError("injected policy read failure")
        self.assertFalse(self.cleanup())
        self.assertEqual(len(self.disconnected()), 3)

    def test_one_disconnect_failure_does_not_prevent_other_guests(self):
        self.disconnect_failure = self.vmxs["GOAD-DC01"]
        self.assertFalse(self.cleanup())
        self.assertEqual(len(self.disconnected()), 3)

    def test_invalid_provider_never_touched(self):
        self.obj.path = self.temp.name
        self.assertFalse(self.cleanup())
        self.assertEqual(self.calls, [])
        self.obj._apply_router_policy.assert_not_called()

    def test_dispatch_preserves_failed_start_result(self):
        source = VAGRANT.read_text()
        self.assertIn("if north and not ready:", source)
        self.assertIn("restored = cleanup_failed_north()", source)
        self.assertIn("if not ready:", source)
        self.assertIn("if not restored:", source)


if __name__ == "__main__":
    unittest.main()
