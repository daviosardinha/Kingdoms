"""Offline regression for NORTH's isolated readiness transport.

No VMware host, running VM, guest credentials or network changes required.
"""
import base64
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from goad import course1_guest_probe as probe


class GuestProbeTests(unittest.TestCase):
    def setUp(self):
        self.vmx = Path("/tmp/owned-north/GOAD-SRV02/WindowsServer2019.vmx")
        self.guest = {"address": "10.4.10.22"}
        self.values = {
            "ethernet0.generatedaddress": "00:0c:29:14:1b:09",
            "ethernet0.startconnected": "false",
        }
        self.paths = iter([r"C:\Windows\Temp\probe1.tmp",
                           r"C:\Windows\Temp\probe2.tmp"])
        self.commands = []
        self.source = None
        self.wrapper = None
        self.report = "KINGDOMS_MEMBER_RUNTIME_READY|domain=north.sevenkingdoms.local\nKINGDOMS_GUEST_OPS_EXIT=0\n"

    def fake_command(self, argv, timeout):
        self.assertGreater(timeout, 0)
        self.assertEqual(argv[8], str(self.vmx))
        name = argv[7]
        self.commands.append(name)
        output = ""
        if name == "createTempfileInGuest":
            output = next(self.paths) + "\n"
        elif name == "copyFileFromHostToGuest":
            self.source = Path(argv[9]).read_text(encoding="utf-8-sig")
        elif name == "runProgramInGuest":
            self.wrapper = base64.b64decode(argv[-1]).decode("utf-16le")
        elif name == "copyFileFromGuestToHost":
            Path(argv[10]).write_text(self.report, encoding="utf-8-sig")
        elif name != "deleteFileInGuest":
            self.fail("unexpected VMware action: " + name)
        return subprocess.CompletedProcess(argv, 0, output, "")

    def capture(self):
        with patch.object(probe, "owned_guest", return_value=(self.vmx, self.guest, self.values)), \
             patch.object(probe, "_command", side_effect=self.fake_command):
            return probe.capture("/tmp/example", "GOAD-SRV02", "Write-Output 'test'", 30, isolated=True)

    def test_isolated_probe_never_uses_network_or_changes_nic(self):
        status, output = self.capture()
        self.assertEqual(status, 0)
        self.assertIn("KINGDOMS_MEMBER_RUNTIME_READY", output)
        self.assertIn("CASTELBLACK", self.source)
        self.assertIn("10.4.10.22", self.source)
        self.assertIn("000C29141B09", self.source)
        self.assertIn("Runtime NAT isolation not proven", self.source)
        self.assertIn("KINGDOMS_GUEST_OPS_EXIT=", self.wrapper)
        self.assertEqual(self.commands, [
            "createTempfileInGuest", "createTempfileInGuest",
            "copyFileFromHostToGuest", "runProgramInGuest",
            "copyFileFromGuestToHost", "deleteFileInGuest", "deleteFileInGuest",
        ])

    def test_nonzero_guest_status_is_not_success(self):
        self.report = "guest error\nKINGDOMS_GUEST_OPS_EXIT=1\n"
        status, _ = self.capture()
        self.assertNotEqual(status, 0)

    def test_missing_exit_marker_fails_closed(self):
        self.report = "KINGDOMS_MEMBER_RUNTIME_READY|untrusted incomplete output\n"
        with self.assertRaises(probe.ProbeError):
            self.capture()
        self.assertEqual(self.commands[-2:], ["deleteFileInGuest", "deleteFileInGuest"])

    def test_persistent_nat_on_blocks_before_guest_execution(self):
        self.values["ethernet0.startconnected"] = "true"
        with self.assertRaises(probe.ProbeError):
            self.capture()
        self.assertEqual(self.commands, [])

    def test_invalid_mac_blocks_before_guest_execution(self):
        self.values["ethernet0.generatedaddress"] = "invalid"
        with self.assertRaises(probe.ProbeError):
            self.capture()
        self.assertEqual(self.commands, [])

    def test_registration_change_blocks_execution(self):
        changed = Path("/tmp/other/WindowsServer2019.vmx")
        with patch.object(probe, "owned_guest", side_effect=[
            (self.vmx, self.guest, self.values), (changed, self.guest, self.values)
        ]), patch.object(probe, "_command", side_effect=self.fake_command):
            with self.assertRaises(probe.ProbeError):
                probe.capture("/tmp/example", "GOAD-SRV02", "test", 30, isolated=True)
        self.assertNotIn("runProgramInGuest", self.commands)

    def test_timeout_error_does_not_expose_command_credentials(self):
        with patch.object(probe.subprocess, "run",
                          side_effect=subprocess.TimeoutExpired(["secret-value"], 1)):
            with self.assertRaises(probe.ProbeError) as err:
                probe._command(["secret-value"], 1)
        self.assertNotIn("secret-value", str(err.exception))


class ModeControllerTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).resolve().parents[1]
        self.shell = (self.root / "scripts/lab-mode.sh").read_text()

    def test_shell_syntax(self):
        subprocess.run(["bash", "-n", str(self.root / "scripts/lab-mode.sh")], check=True)

    def simulate_isolated_probe(self, profile, result):
        start = self.shell.index("prove_isolated_guest_ready() (")
        end = self.shell.index("\nconfigure_windows_nat_exercise()", start)
        function = self.shell[start:end]
        stubs = """
set -euo pipefail
GOAD_LAB_PROFILE="$1"
vmx_for() { echo "/tmp/owned.vmx"; }
get_start_connected() { echo FALSE; }
fail() { echo "$*"; exit 1; }
vmrun() { printf 'VMRUN %s\n' "$*" >> "$TRACE"; }
wait_domain_member_ready() {
    echo "MEMBER $* isolated=${NORTH_ISOLATED_READINESS:-0}"
    if [[ "$2" == fail ]]; then fail "test readiness failure"; fi
}
"""
        # Preserve the second argument inside the mocked member function.
        stubs = stubs.replace('if [[ "$2" == fail ]]', 'if [[ "$PROBE_RESULT" == fail ]]')
        stubs += '\nPROBE_RESULT="$2"\n'
        with tempfile.TemporaryDirectory() as directory:
            trace = Path(directory) / "trace"
            stubs += '\nTRACE="$3"\n'
            process = subprocess.run(
                ["bash", "-c", stubs + function + "\nprove_isolated_guest_ready GOAD-SRV02 member\n",
                 "test", profile, result, str(trace)],
                capture_output=True, text=True, timeout=5,
            )
            if trace.exists():
                process.stdout += trace.read_text()
            return process

    def test_north_does_not_connect_nat(self):
        result = self.simulate_isolated_probe("NORTH", "pass")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("isolated=1", result.stdout)
        self.assertNotIn("VMRUN", result.stdout)
        self.assertIn("readiness proven", result.stdout)

    def test_north_failed_probe_remains_failed(self):
        result = self.simulate_isolated_probe("NORTH", "fail")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("readiness proven", result.stdout)
        self.assertNotIn("VMRUN", result.stdout)

    def test_legacy_goad_still_reconnects(self):
        result = self.simulate_isolated_probe("GOAD", "pass")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("VMRUN -T ws connectNamedDevice", result.stdout)
        self.assertIn("VMRUN -T ws disconnectNamedDevice", result.stdout)

    def test_replication_gate_is_after_isolation_and_before_acceptance(self):
        start = self.shell.index("enter_exercise_mode() {")
        end = self.shell.index("\nenter_provisioning_mode()", start)
        transition = self.shell[start:end]
        self.assertLess(transition.index("configure_windows_nat_exercise"),
                        transition.index("KINGDOMS_NORTH_REPLICATION_READY"))
        self.assertLess(transition.index("KINGDOMS_NORTH_REPLICATION_READY"),
                        transition.index("set_state exercise"))


if __name__ == "__main__":
    unittest.main()
