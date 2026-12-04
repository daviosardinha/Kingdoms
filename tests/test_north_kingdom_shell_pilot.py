"""Source-only pilot regressions. Real SYSTEM/RDP verification requires WS01."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "ansible/roles/settings/north_kingdom_shell/files/KingdomShell.cs"
PLAY = ROOT / "ansible/north-kingdom-shell-pilot.yml"

class ShellPilotTests(unittest.TestCase):
    def test_scope(self):
        s = SRC.read_text(encoding="utf-8")
        for marker in ["WS01", "rickon.stark", "NORTH", "KingdomBinarySvc",
                       "KingdomUpdaterSvc", "KingdomProgramSvc",
                       "CreateProcessAsUser", "OnSessionChange", "ExistingShell"]:
            self.assertIn(marker, s)
        for forbidden in ["System.Net", "TcpClient", "HttpClient", "schtasks",
                          "execution-proof.txt", "Register-ScheduledTask"]:
            self.assertNotIn(forbidden, s)
    def test_scheduled_task_launcher_is_scoped(self):
        src = SRC.read_text(encoding="utf-8")
        self.assertIn('name == "kingdomtaskbinary"', src)
        self.assertIn('name == "kingdomtaskdirectory"', src)
        self.assertIn("RunFromTask();", src)
        self.assertIn("WindowsIdentity.GetCurrent().IsSystem", src)
        self.assertIn("RickonSession()", src)
        self.assertIn("CreateProcessAsUser", src)
        self.assertNotIn("TcpListener", src)
        self.assertNotIn("execution-proof.txt", src)

    def test_build_manifest_recompiles_after_hash_drift(self):
        src = PLAY.read_text(encoding="utf-8")
        for marker in (
            "KingdomShell.build.json",
            "source_sha256",
            "binary_sha256",
            "msi_mode = '--kingdoms-msi-proof'",
            "task_handler",
            "schema_version = 2",
            "NORTH_SHELL_PILOT_REBUILT=PASS",
            "NORTH_SHELL_PILOT_HASHES_MATCH=PASS",
            "Staged NORTH shell does not match its source or build manifest",
            "Get-FileHash -LiteralPath $destination",
            "Get-FileHash -LiteralPath $sourcePath",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, src)
        self.assertNotIn("north_shell_source.changed or not north_shell_existing.stat.exists", src)
        self.assertNotIn("NORTH pilot | detect staged EXE", src)
        self.assertIn("when: inventory_hostname == 'ws01'", src)
        self.assertNotIn("[Text.Encoding]::Unicode.GetString", src)

    def test_task_roles_use_read_execute_without_configuration_rights(self):
        role = ROOT / "ansible/roles/windows_lpe/tasks/techniques"
        for name, marker in (
            ("scheduled_task_binary_permissions", "NORTH_TOPIC14_TASK_READ_RUN_ACCESS=PASS"),
            ("scheduled_task_directory_permissions", "NORTH_TOPIC15_TASK_READ_RUN_ACCESS=PASS"),
        ):
            with self.subTest(name=name):
                content = (role / (name + ".yml")).read_text(encoding="utf-8")
                self.assertIn(marker, content)
                self.assertIn("0x001200A9", content)
                self.assertIn("SetSecurityDescriptor(", content)
                self.assertIn("windows_lpe_action == 'validate'", content)
                self.assertNotIn("sc.exe sdset", content)

    def test_topic15_protected_file_acl_is_really_directory_only(self):
        src = (ROOT / "ansible/roles/windows_lpe/tasks/techniques/scheduled_task_directory_permissions.yml").read_text(encoding="utf-8")
        self.assertIn("SetAccessRuleProtection($true, $false)", src)
        self.assertNotIn("SetAccessRuleProtection($true, $true)", src)
        self.assertIn("windows_lpe_topic15_repair_protected_binary_acl", src)
        self.assertIn("NORTH_TOPIC15_PROTECTED_BINARY_ACL=PASS", src)
        self.assertIn("S-1-5-11", src)
        self.assertIn("task executable must not be directly writable by learner groups", src)

    def test_pilot_is_opt_in(self):
        s = PLAY.read_text(encoding="utf-8")
        self.assertIn("north_kingdom_shell_pilot", s)
        self.assertIn("hosts: ws01", s)
        self.assertIn("north.sevenkingdoms.local", s)
        self.assertIn("NORTH_SHELL_PILOT_TARGET=PASS", s)
        self.assertNotIn("domain_name == 'NORTH'", s)
        self.assertIn("inventory_hostname == 'ws01'", s)
        self.assertIn("NORTH_SHELL_PILOT_READY", s)
        self.assertNotIn("sc.exe start", s)
        self.assertNotIn("Start-Process", s)

if __name__ == "__main__":
    unittest.main()
