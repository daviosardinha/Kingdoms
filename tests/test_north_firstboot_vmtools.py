"""NORTH first-boot VMware Tools regression tests.

Purely synthetic inputs. These tests never contact VMware, WinRM or Windows.
"""
from __future__ import annotations

import ast
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from goad.course1_firstboot_vmtools import (
    FIRSTBOOT_INVENTORY,
    NorthFirstbootToolsBlocked,
    classify_firstboot_inventory,
    inspect_firstboot_guest_tools,
)

ROOT = Path(__file__).resolve().parents[1]
PROVIDER_SOURCE = ROOT / "goad/provider/vagrant/vmware_kingdoms.py"
VMWARE_SOURCE = ROOT / "goad/provider/vagrant/vmware.py"


def inventory(*, service=None, binary=False, process=0, product=None,
              installing=False, msi=0):
    return {
        "ToolsService": [] if service is None else [
            {"Name": "VMTools", "State": service}
        ],
        "ToolsExecutableExists": binary,
        "ToolsProcessCount": process,
        "InstalledVmwareTools": [] if product is None else [product],
        "InstallerInProgress": installing,
        "MsiExecProcessCount": msi,
        "Windows": True,
        "Hostname": "WINTERFELL",
        "Adapters": [
            {"Mac": "000C29010203", "IPv4": ["192.168.213.133"]},
            {"Mac": "005056201011", "IPv4": []},
        ],
    }


class FirstbootInventoryTests(unittest.TestCase):
    def test_exact_fully_missing_is_only_installable_state(self):
        self.assertEqual(classify_firstboot_inventory(inventory()), "missing")
        self.assertEqual(
            classify_firstboot_inventory(inventory(
                service="Running", binary=True, process=1)),
            "healthy",
        )
        self.assertEqual(
            classify_firstboot_inventory(inventory(
                service="Stopped", binary=True, process=0)),
            "partial",
        )
        self.assertEqual(
            classify_firstboot_inventory(inventory(binary=True)),
            "partial",
        )
        self.assertEqual(
            classify_firstboot_inventory(inventory(product="VMware Tools")),
            "partial",
        )
        self.assertEqual(
            classify_firstboot_inventory(inventory(installing=True)),
            "partial",
        )
        self.assertEqual(
            classify_firstboot_inventory(inventory(msi=1)),
            "partial",
        )
        self.assertEqual(
            classify_firstboot_inventory(inventory(
                service="Running", binary=True, process=1, msi=1)),
            "partial",
        )
        self.assertEqual(
            classify_firstboot_inventory(inventory(
                service="Running", binary=True, process=1, installing=True)),
            "partial",
        )

    def test_malformed_inventory_fails_closed(self):
        for record in (None, {}, {"ToolsService": [], "ToolsProcessCount": "0"}):
            with self.subTest(record=record), self.assertRaises(
                    NorthFirstbootToolsBlocked):
                classify_firstboot_inventory(record)

    def test_first_boot_proves_two_macs_not_lab_ip(self):
        record = inventory()
        response = SimpleNamespace(
            status_code=0,
            std_out=json.dumps(record).encode(),
            std_err=b"",
        )
        with patch("goad.course1_firstboot_vmtools.owned_guest",
                   return_value=(
                       Path("/exact/GOAD-DC02.vmx"), {},
                       {"ethernet0.generatedaddress": "00:0c:29:01:02:03"},
                   )) as identity:
            vmx, state = inspect_firstboot_guest_tools(
                Path("/owned/abcdef-north-vmware/provider"),
                "GOAD-DC02",
                Mock(run_ps=Mock(return_value=response)),
            )
        self.assertEqual(state, "missing")
        self.assertEqual(vmx, "/exact/GOAD-DC02.vmx")
        identity.assert_called_once()

    def test_wrong_forwarded_endpoint_cannot_authorize_install(self):
        record = inventory()
        record["Adapters"][0]["Mac"] = "DEADBEEF1234"
        response = SimpleNamespace(
            status_code=0,
            std_out=json.dumps(record).encode(),
            std_err=b"",
        )
        with patch("goad.course1_firstboot_vmtools.owned_guest",
                   return_value=(
                       Path("/original/guest.vmx"), {},
                       {"ethernet0.generatedaddress": "00:0c:29:01:02:03"},
                   )), self.assertRaises(NorthFirstbootToolsBlocked):
            inspect_firstboot_guest_tools(
                Path("/original/provider"), "GOAD-DC02",
                Mock(run_ps=Mock(return_value=response)),
            )

    def test_inventory_does_not_change_windows(self):
        script = FIRSTBOOT_INVENTORY.lower()
        for forbidden in (
            "start-process", "remove-item", "set-service", "start-service",
            "restart-service", "shutdown.exe", "set-netadapter",
            "new-netipaddress", "invoke-expression",
        ):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, script)


def isolated_north_bootstrap():
    tree = ast.parse(PROVIDER_SOURCE.read_text())
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef)
               and node.name == "GoadKingdomsVmwareProvider")
    method = next(node for node in cls.body if isinstance(node, ast.FunctionDef)
                  and node.name == "_north_firstboot_ensure_tools")
    namespace = {"Log": Mock(), "os": os, "subprocess": subprocess,
                 "time": __import__("time")}
    exec(compile(ast.Module(body=[method], type_ignores=[]),
                 str(PROVIDER_SOURCE), "exec"), namespace)
    return namespace["_north_firstboot_ensure_tools"]


class OneShotBootstrapTests(unittest.TestCase):
    def make_provider(self, root):
        provider_path = root / "abcdef-north-vmware" / "provider"
        provider_path.mkdir(parents=True)
        return SimpleNamespace(
            lab_name="NORTH",
            path=str(provider_path),
            _winrm_forwarded_port=Mock(return_value=55895),
            _wait_winrm_ready=Mock(return_value=True),
            _winrm_session=Mock(return_value=object()),
            _install_vmware_tools=Mock(return_value=False),
            _authenticated_guest_install_ready=Mock(return_value=True),
        )

    def test_healthy_vm_never_installs_or_marks(self):
        with TemporaryDirectory() as tmp:
            provider = self.make_provider(Path(tmp))
            with patch("goad.course1_firstboot_vmtools.inspect_firstboot_guest_tools",
                       return_value=("/original/dc02.vmx", "healthy")):
                self.assertTrue(isolated_north_bootstrap()(
                    provider, "GOAD-DC02"))
            provider._install_vmware_tools.assert_not_called()
            self.assertFalse(list(Path(tmp).rglob("*.attempted")))

    def test_missing_installs_once_and_rechecks_actual_guest(self):
        with TemporaryDirectory() as tmp:
            provider = self.make_provider(Path(tmp))
            inspect = Mock(side_effect=[
                ("/original/dc02.vmx", "missing"),
                ("/original/dc02.vmx", "healthy"),
                ("/original/dc02.vmx", "missing"),
            ])
            with patch("goad.course1_firstboot_vmtools.inspect_firstboot_guest_tools",
                       inspect):
                bootstrap = isolated_north_bootstrap()
                self.assertTrue(bootstrap(provider, "GOAD-DC02"))
                provider._install_vmware_tools.assert_called_once_with(
                    "GOAD-DC02", "/original/dc02.vmx", 55895
                )
                marker = Path(tmp) / "abcdef-north-vmware" / (
                    ".north-firstboot-vmtools-GOAD-DC02.attempted")
                self.assertTrue(marker.exists())
                self.assertEqual(marker.stat().st_mode & 0o777, 0o600)
                self.assertFalse(bootstrap(provider, "GOAD-DC02"))
            provider._install_vmware_tools.assert_called_once()

    def test_healthy_tools_without_canonical_ip_is_not_install_ready(self):
        with TemporaryDirectory() as tmp:
            provider = self.make_provider(Path(tmp))
            provider._authenticated_guest_install_ready.return_value = False
            with patch("goad.course1_firstboot_vmtools.inspect_firstboot_guest_tools",
                       return_value=("/original/dc02.vmx", "healthy")):
                self.assertFalse(isolated_north_bootstrap()(
                    provider, "GOAD-DC02"))
            provider._install_vmware_tools.assert_not_called()
            self.assertFalse(list(Path(tmp).rglob("*.attempted")))

    def test_successful_tools_install_still_requires_canonical_readiness(self):
        with TemporaryDirectory() as tmp:
            provider = self.make_provider(Path(tmp))
            provider._authenticated_guest_install_ready.return_value = False
            with patch("goad.course1_firstboot_vmtools.inspect_firstboot_guest_tools",
                       side_effect=[
                           ("/original/dc02.vmx", "missing"),
                           ("/original/dc02.vmx", "healthy"),
                       ]):
                self.assertFalse(isolated_north_bootstrap()(
                    provider, "GOAD-DC02"))
            provider._install_vmware_tools.assert_called_once()
            marker = (Path(tmp) / "abcdef-north-vmware" /
                      ".north-firstboot-vmtools-GOAD-DC02.attempted")
            self.assertTrue(marker.exists())

    def test_partial_or_msi_busy_never_installs(self):
        with TemporaryDirectory() as tmp:
            provider = self.make_provider(Path(tmp))
            with patch("goad.course1_firstboot_vmtools.inspect_firstboot_guest_tools",
                       return_value=("/original/dc02.vmx", "partial")):
                self.assertFalse(isolated_north_bootstrap()(
                    provider, "GOAD-DC02"))
            provider._install_vmware_tools.assert_not_called()
            self.assertFalse(list(Path(tmp).rglob("*.attempted")))

    def test_wrong_vm_target_never_contacts_winrm(self):
        with TemporaryDirectory() as tmp:
            provider = self.make_provider(Path(tmp))
            self.assertFalse(isolated_north_bootstrap()(
                provider, "GOAD-DC03"))
            provider._winrm_forwarded_port.assert_not_called()


def isolated_north_policy_gate():
    tree = ast.parse(PROVIDER_SOURCE.read_text())
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef)
               and node.name == "GoadKingdomsVmwareProvider")
    method = next(node for node in cls.body if isinstance(node, ast.FunctionDef)
                  and node.name == "_north_running_vmtools_policy_gate")
    namespace = {"Log": Mock(), "os": os, "re": __import__("re")}
    exec(compile(ast.Module(body=[method], type_ignores=[]),
                 str(PROVIDER_SOURCE), "exec"), namespace)
    return namespace["_north_running_vmtools_policy_gate"]


class ExistingRunningUpgradePolicyTests(unittest.TestCase):
    def make_provider(self, vmx, *, running=None, lab="NORTH"):
        return SimpleNamespace(
            lab_name=lab,
            _running_instance_vms=Mock(return_value=running),
            _vmx_path=Mock(return_value=str(vmx)),
        )

    def test_existing_running_windows_with_manual_policy_passes(self):
        with TemporaryDirectory() as tmp:
            vmx = Path(tmp) / "dc01.vmx"
            vmx.write_text('tools.upgrade.policy = "manual"\n')
            provider = self.make_provider(vmx, running=["GOAD-DC01"])
            self.assertTrue(isolated_north_policy_gate()(provider))

    def test_existing_running_windows_with_auto_upgrade_fails_closed(self):
        with TemporaryDirectory() as tmp:
            vmx = Path(tmp) / "dc01.vmx"
            vmx.write_text('tools.upgrade.policy = "upgradeAtPowerCycle"\n')
            provider = self.make_provider(vmx, running=["GOAD-DC01"])
            self.assertFalse(isolated_north_policy_gate()(provider))
            self.assertEqual(vmx.read_text(),
                             'tools.upgrade.policy = "upgradeAtPowerCycle"\n')

    def test_ambiguous_or_missing_running_policy_fails(self):
        with TemporaryDirectory() as tmp:
            vmx = Path(tmp) / "dc02.vmx"
            provider = self.make_provider(vmx, running=["GOAD-DC02"])
            for state in ('', 'tools.upgrade.policy = "manual"\n'
                          'tools.upgrade.policy = "manual"\n'):
                vmx.write_text(state)
                self.assertFalse(isolated_north_policy_gate()(provider))

    def test_running_vm_without_registered_vmx_fails(self):
        with TemporaryDirectory() as tmp:
            provider = self.make_provider(Path(tmp) / "missing.vmx",
                                          running=["GOAD-WS01"])
            self.assertFalse(isolated_north_policy_gate()(provider))

    def test_vmrun_failure_blocks_but_new_instance_without_running_vms_passes(self):
        with TemporaryDirectory() as tmp:
            provider = self.make_provider(Path(tmp) / "absent.vmx", running=None)
            self.assertFalse(isolated_north_policy_gate()(provider))
            provider._running_instance_vms.return_value = []
            self.assertTrue(isolated_north_policy_gate()(provider))

    def test_other_labs_unchanged(self):
        with TemporaryDirectory() as tmp:
            provider = self.make_provider(Path(tmp) / "absent.vmx",
                                          running=None, lab="GOAD")
            self.assertTrue(isolated_north_policy_gate()(provider))
            provider._running_instance_vms.assert_not_called()

    def test_gate_precedes_router_bringup_and_guest_reboots(self):
        source = PROVIDER_SOURCE.read_text()
        install = source[source.index("    def install(self):"):]
        self.assertLess(
            install.index("self._north_running_vmtools_policy_gate()"),
            install.index("self._bring_up_router()"),
        )


class ProviderSourceContracts(unittest.TestCase):
    def test_existing_provider_override_kept_with_north_only_dispatch(self):
        text = PROVIDER_SOURCE.read_text()
        self.assertEqual(
            text.count("    def _ensure_vmware_tools(self, machine):"), 1)
        self.assertEqual(
            text.count("    def _north_firstboot_ensure_tools(self, machine):"), 1)
        self.assertIn("return self._north_firstboot_ensure_tools(machine)", text)
        self.assertIn("if self.lab_name == 'NORTH':", text)
        self.assertIn("super()._ensure_vmware_tools(machine)", text)
        self.assertIn("GOAD_KINGDOMS_GUEST_READY", text)
        self.assertIn("tools_service=$($toolsService)", text)
        self.assertIn("'Missing'", text)

    def test_north_installer_has_strict_tools_media_selection(self):
        source = VMWARE_SOURCE.read_text()
        self.assertIn("VolumeName -match '(?i)vmware", source)
        self.assertIn("Ambiguous VMware Tools installation media", source)
        self.assertIn("GOAD_VMTOOLS_POST_SETUP|service=", source)
        self.assertIn("REBOOT=ReallySuppress", source)


def isolated_vmware_method(name, namespace):
    """Compile the real provider method without VMware or WinRM imports."""
    tree = ast.parse(VMWARE_SOURCE.read_text())
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef)
               and node.name == "VmwareProvider")
    method = next(node for node in cls.body if isinstance(node, ast.FunctionDef)
                  and node.name == name)
    exec(compile(ast.Module(body=[method], type_ignores=[]),
                 str(VMWARE_SOURCE), "exec"), namespace)
    return namespace[name]


class UpgradePolicyTests(unittest.TestCase):
    def test_template_sets_north_windows_policy_after_box_overrides(self):
        template = (ROOT / "template/provider/vmware/Vagrantfile").read_text()
        policy = 'v.vmx["tools.upgrade.policy"] = "manual"'
        self.assertEqual(template.count(policy), 1)
        self.assertIn(
            """{% if lab_name == 'NORTH' %}
        # Decouple VMware Tools maintenance""", template)
        self.assertGreater(template.index(policy), template.index("box[:vmware_vmx].each"))
        self.assertIn('if box[:os] == "windows"\n          ' + policy, template)

    def test_generated_north_vagrantfile_migration_is_idempotent(self):
        migrate = isolated_vmware_method(
            "_sync_goad_nomad_vagrantfile_compatibility",
            {"os": os, "Log": Mock()},
        )
        with TemporaryDirectory() as tmp:
            provider = SimpleNamespace(lab_name="NORTH", path=tmp)
            vf = Path(tmp) / "Vagrantfile"
            source = (
                "# GOAD-DC01 GOAD-DC02 GOAD-SRV02 GOAD-WS01 GOAD-ROUTER\n"
                "        # GOAD_NOMAD segmented labs may request explicit existing VMware vmnets.\n"
            )
            vf.write_text(source)
            self.assertTrue(migrate(provider))
            updated = vf.read_text()
            self.assertEqual(updated.count('v.vmx["tools.upgrade.policy"] = "manual"'), 1)
            self.assertIn('if box[:os] == "windows"', updated)
            self.assertTrue(migrate(provider))
            self.assertEqual(vf.read_text(), updated)

    def test_migration_refuses_unknown_or_ambiguous_policy(self):
        migrate = isolated_vmware_method(
            "_sync_goad_nomad_vagrantfile_compatibility",
            {"os": os, "Log": Mock()},
        )
        with TemporaryDirectory() as tmp:
            provider = SimpleNamespace(lab_name="NORTH", path=tmp)
            vf = Path(tmp) / "Vagrantfile"
            for value in ("", 'v.vmx["tools.upgrade.policy"] = "upgradeAtPowerCycle"\n'):
                source = "# GOAD-DC01 GOAD-DC02 GOAD-SRV02 GOAD-WS01 GOAD-ROUTER\n" + value
                vf.write_text(source)
                self.assertFalse(migrate(provider))
                self.assertEqual(vf.read_text(), source)


class InstallerRebootTests(unittest.TestCase):
    def make_installer(self, *responses):
        session = Mock()
        session.run_ps.side_effect = list(responses)
        provider = SimpleNamespace(
            lab_name="NORTH",
            _wait_tcp=Mock(return_value=True),
            _wait_winrm_ready=Mock(return_value=True),
            _winrm_session=Mock(return_value=session),
            _guest_tools_healthy=Mock(return_value=True),
            _wait_guest_ip=Mock(return_value=True),
        )
        clock = Mock()
        clock.time.return_value = 0
        process = Mock()
        process.run.return_value = SimpleNamespace(returncode=0)
        process.PIPE = subprocess.PIPE
        process.TimeoutExpired = subprocess.TimeoutExpired
        method = isolated_vmware_method(
            "_install_vmware_tools",
            {"Log": Mock(), "subprocess": process, "time": clock,
             "re": __import__("re")},
        )
        return method, provider, session

    def response(self, code, status=0):
        return SimpleNamespace(
            status_code=status,
            std_out=("GOAD_VMTOOLS_INSTALL_EXIT=%d\n" % code).encode(),
        )

    def test_non_north_keeps_legacy_setup_and_reboot_contract(self):
        for profile in ("GOAD", "PURPLE", "WSLPE"):
            with self.subTest(profile=profile):
                install, provider, session = self.make_installer(
                    self.response(0), SimpleNamespace(status_code=0))
                provider.lab_name = profile
                self.assertTrue(install(provider, "GOAD-WS01", "/original/ws01.vmx", 2207))
                setup = session.run_ps.call_args_list[0].args[0]
                self.assertIn("Select-Object -First 1", setup)
                self.assertNotIn("$northToolsBootstrap", setup)
                self.assertNotIn("GOAD_VMTOOLS_POST_SETUP", setup)
                self.assertNotIn("setup64.exe", setup)
                self.assertEqual(session.run_ps.call_args_list[1].args[0],
                                 "shutdown.exe /r /t 5 /f | Out-Null")

    def test_north_retains_strict_media_selection(self):
        install, provider, session = self.make_installer(self.response(1641))
        self.assertTrue(install(provider, "GOAD-WS01", "/original/ws01.vmx", 2207))
        setup = session.run_ps.call_args_list[0].args[0]
        self.assertIn("VolumeName -match", setup)
        self.assertIn("Ambiguous VMware Tools installation media", setup)
        self.assertIn("setup64.exe", setup)
        self.assertIn("refusing overlapping VMware Tools setup", setup)

    def test_1641_does_not_send_second_restart(self):
        install, provider, session = self.make_installer(self.response(1641))
        self.assertTrue(install(provider, "GOAD-DC02", "/original/dc02.vmx", 2204))
        self.assertEqual(session.run_ps.call_count, 1)
        provider._wait_winrm_ready.assert_called_with(2204, 180)

    def test_acknowledged_success_requests_at_most_one_guarded_restart(self):
        for code in (0, 3010):
            with self.subTest(code=code):
                install, provider, session = self.make_installer(
                    self.response(code), SimpleNamespace(status_code=0))
                self.assertTrue(install(provider, "GOAD-WS01", "/original/ws01.vmx", 2207))
                self.assertEqual(session.run_ps.call_count, 2)
                restart = session.run_ps.call_args.args[0]
                self.assertIn("Installer\\InProgress", restart)
                self.assertIn("shutdown.exe /r /t 5", restart)
                self.assertNotIn("/f |", restart)

    def test_interrupted_setup_is_not_replayed_or_followed_by_blind_restart(self):
        install, provider, session = self.make_installer(RuntimeError("WinRM reset"))
        self.assertFalse(install(provider, "GOAD-WS01", "/original/ws01.vmx", 2207))
        self.assertEqual(session.run_ps.call_count, 1)
        provider._guest_tools_healthy.assert_not_called()

    def test_interrupted_restart_is_not_replayed(self):
        install, provider, session = self.make_installer(
            self.response(3010), RuntimeError("WinRM closed on restart"))
        self.assertFalse(install(provider, "GOAD-WS01", "/original/ws01.vmx", 2207))
        self.assertEqual(session.run_ps.call_count, 2)

    def test_fatal_or_missing_result_never_requests_restart(self):
        for response in (
            self.response(1603, status=1603),
            SimpleNamespace(status_code=0, std_out=b"unconfirmed"),
        ):
            with self.subTest(response=response):
                install, provider, session = self.make_installer(response)
                self.assertFalse(install(provider, "GOAD-WS01", "/original/ws01.vmx", 2207))
                self.assertEqual(session.run_ps.call_count, 1)

    def test_busy_installer_guard_prevents_restart_replay(self):
        install, provider, session = self.make_installer(
            self.response(3010), SimpleNamespace(status_code=1))
        self.assertFalse(install(provider, "GOAD-WS01", "/original/ws01.vmx", 2207))
        self.assertEqual(session.run_ps.call_count, 2)
        self.assertIn("refusing overlapping VMware Tools setup",
                      session.run_ps.call_args_list[0].args[0])
        self.assertIn("MSI activity remains; refusing reboot",
                      session.run_ps.call_args_list[1].args[0])


if __name__ == "__main__":
    unittest.main()
