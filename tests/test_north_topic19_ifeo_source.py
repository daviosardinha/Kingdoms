"""Static regressions for the NORTH Topic 19 IFEO source-only candidate.

This suite never contacts WS01, changes Windows Registry ACLs, runs tasks,
or claims exploitation. Real Windows acceptance is an independent gate.
"""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
DEFAULTS = ROOT / "ansible/roles/windows_lpe/defaults/main.yml"
TASKS = ROOT / "ansible/roles/windows_lpe/tasks/main.yml"
IFEO = ROOT / "ansible/roles/windows_lpe/tasks/techniques/ifeo_hijacking.yml"
CATALOG = ROOT / "docs/WINDOWS_LPE_CATALOG.md"


def list_section(source: str, key: str) -> list[str]:
    match = re.search(
        rf"(?m)^{re.escape(key)}:\s*\n((?:  - [^\n]+\n)+)", source
    )
    if not match:
        raise AssertionError(f"Missing flat YAML list: {key}")
    return [line.strip()[2:] for line in match.group(1).splitlines()]


class NorthTopic19IfeoSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.defaults = DEFAULTS.read_text(encoding="utf-8")
        cls.tasks = TASKS.read_text(encoding="utf-8")
        cls.ifeo = IFEO.read_text(encoding="utf-8")
        cls.catalog = CATALOG.read_text(encoding="utf-8")

    def test_candidate_exact_only_without_global_profile_rollout(self):
        catalog = list_section(self.defaults, "windows_lpe_catalog")
        implemented = list_section(self.defaults, "windows_lpe_implemented_techniques")
        candidate = list_section(self.defaults, "windows_lpe_candidate_techniques")
        self.assertEqual(len(catalog), 20)
        self.assertEqual(len(implemented), 19)
        self.assertEqual(candidate, ["ifeo_hijacking"])
        self.assertEqual(set(catalog), set(implemented + candidate))
        self.assertNotIn("ifeo_hijacking", implemented)
        self.assertIn("windows_lpe_allow_candidate | bool", self.tasks)
        self.assertIn("windows_lpe_techniques | length > 0", self.tasks)
        self.assertIn("include_tasks: techniques/ifeo_hijacking.yml", self.tasks)
        self.assertIn("windows_lpe_ifeo_expect_exploit: false", self.defaults)
        self.assertIn("**Candidate (source-only)**", self.catalog)

    def test_only_dedicated_registry_basename_not_os_process(self):
        self.assertIn(
            r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options\KingdomInventoryAgent.exe",
            self.defaults,
        )
        self.assertIn(r"C:\Kingdom LPE\Workstation Inventory", self.defaults)
        self.assertIn("RegistryView]::Registry64", self.ifeo)
        self.assertIn("Preexisting IFEO registry key; refusing overwrite", self.ifeo)
        self.assertIn("Unexpected IFEO registry values", self.ifeo)
        self.assertIn("refusing destructive cleanup", self.ifeo)
        self.assertNotIn(r"Image File Execution Options\cmd.exe", self.ifeo)
        self.assertNotIn(r"Image File Execution Options\powershell.exe", self.ifeo)

    def test_learners_can_only_write_scoped_ifeo_registry_value(self):
        self.assertIn("RegistryRights]::SetValue", self.ifeo)
        self.assertIn("RegistryRights]::ReadKey", self.ifeo)
        self.assertIn("SetAccessRuleProtection($true, $false)", self.ifeo)
        self.assertIn("RegistryRights]::ChangePermissions", self.ifeo)
        self.assertIn("RegistryRights]::CreateSubKey", self.ifeo)
        self.assertIn("Debugger points outside the approved proof executable", self.ifeo)

    def test_system_task_is_independent_and_read_only_to_rickon(self):
        self.assertIn("KingdomInventoryHeartbeat", self.defaults)
        self.assertIn("New-ScheduledTaskPrincipal -UserId 'SYSTEM'", self.ifeo)
        self.assertIn("New-TimeSpan -Minutes 1", self.ifeo)
        self.assertIn("0x00120089", self.ifeo)
        self.assertIn("Rickon task permissions are not read-only", self.ifeo)
        self.assertIn("TaskPath '\\'", self.ifeo)
        self.assertNotIn("0x001200A9", self.ifeo)
        self.assertNotIn("Start-ScheduledTask", self.ifeo)
        self.assertNotIn("Start-Process", self.ifeo)

    def test_ifeo_launches_a_scoped_interactive_system_cmd(self):
        for phrase in (
            "WindowsIdentity.GetCurrent().IsSystem",
            'String.Equals(Environment.MachineName, "WS01"',
            r"C:\Kingdom LPE\Workstation Inventory\KingdomSessionHelper.exe",
            '"KingdomInventoryAgent.exe"',
            "RickonSession()",
            "ExistingShell(session)",
            "CreateProcessAsUser",
            r"winsta0\default",
            "NORTH_TOPIC19_IFEO_SYSTEM_CMD",
            "GetOwnerSid",
            "NORTH_TOPIC19_IFEO_SYSTEM_CMD_PROCESS=PASS",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, self.ifeo)
        self.assertIn("-OutputType WindowsApplication", self.ifeo)
        self.assertIn("Get-CimInstance Win32_Process", self.ifeo)
        self.assertNotIn('File.WriteAllText(', self.ifeo)
        self.assertNotIn("TcpListener", self.ifeo)
        self.assertNotIn("System.Net", self.ifeo)

    def test_lifecycle_and_fail_closed_retirement(self):
        for marker in (
            "WINDOWS_LPE_IFEO_HIJACKING=APPLIED",
            "WINDOWS_LPE_IFEO_HIJACKING=VULNERABLE",
            "WINDOWS_LPE_IFEO_HIJACKING=RESET",
            "WINDOWS_LPE_IFEO_HIJACKING=CLEAN",
            "Legacy Topic 19 SeRestorePrivilege fixture still exists",
            "NORTH_T19_BatchTokenProbe",
            "NORTH_T19_BatchDiagnostic",
            "Unexpected files in IFEO fixture",
            "Unexpected IFEO key contents; refusing reset",
            "IFEO ownership marker mismatch",
            "IFEO fixture binary differs from original manifest",
            "Disable-ScheduledTask",
            "Unregister-ScheduledTask",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.ifeo)
        self.assertNotIn("KingdomShell.exe", self.ifeo)
        self.assertNotIn("secedit.exe /configure", self.ifeo)
        self.assertNotIn("LsaAddAccountRights", self.ifeo)
        self.assertNotIn("DisableRealtimeMonitoring", self.ifeo)
        self.assertIn("Close Topic 19 interactive SYSTEM CMD before reset", self.ifeo)

    def test_validate_is_not_interpreted_as_exploit_without_opt_in(self):
        self.assertIn("windows_lpe_ifeo_expect_exploit | bool", self.ifeo)
        self.assertIn("if ($expectExploit)", self.ifeo)
        self.assertIn("Expected exactly one interactive-session SYSTEM CMD with the Topic 19 marker", self.ifeo)
        self.assertIn("IFEO registry ACL inherits unexpected rights", self.ifeo)
        self.assertIn("IFEO fixture directory inherits unsafe ACLs", self.ifeo)


if __name__ == "__main__":
    unittest.main()
