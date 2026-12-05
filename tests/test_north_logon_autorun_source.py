"""Static regression checks for NORTH Climb the Keep logon autoruns.

The checks inspect source files only. They never access Windows, start autoruns,
modify registry data, or invoke the NORTH shell launcher.
"""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
DEFAULTS = ROOT / "ansible/roles/windows_lpe/defaults/main.yml"
TECHNIQUES = ROOT / "ansible/roles/windows_lpe/tasks/techniques"


class NorthLogonAutorunSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.defaults = DEFAULTS.read_text(encoding="utf-8")
        cls.startup = (TECHNIQUES / "writable_startup_folder.yml").read_text(
            encoding="utf-8"
        )
        cls.registry_run_source = (TECHNIQUES / "registry_run_keys.yml").read_text(
            encoding="utf-8"
        )

    def test_topic16_fixture_paths_and_noop_marker(self):
        self.assertIn(
            r"C:\ProgramData\Microsoft\Windows\Start Menu\Programs\StartUp",
            self.defaults,
        )
        self.assertIn("marker_name: KingdomStartupAgent.cmd", self.defaults)
        self.assertIn("rem GOAD Kingdoms writable Startup folder training marker", self.startup)
        self.assertIn("exit /b 0", self.startup)
        self.assertIn("AddAccessRule", self.startup)
        self.assertIn("[System.Security.AccessControl.FileSystemRights]::Modify", self.startup)

    def test_topic16_validation_requires_full_modify_mask(self):
        expected = (
            "($rule.FileSystemRights -band "
            "[System.Security.AccessControl.FileSystemRights]::Modify) "
            "-eq [System.Security.AccessControl.FileSystemRights]::Modify"
        )
        self.assertIn(expected, self.startup)
        self.assertIn("WINDOWS_LPE_WRITABLE_STARTUP_FOLDER=VULNERABLE", self.startup)
        self.assertIn("acl_sddl", self.startup)
        self.assertIn("marker_existed", self.startup)

    def test_topic17_fixture_matches_existing_64bit_run_value(self):
        self.assertIn(r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run", self.defaults)
        self.assertIn("value_name: KingdomAdminAgent", self.defaults)
        self.assertIn(r"C:\Windows\System32\cmd.exe /d /c exit 0", self.defaults)
        self.assertIn("[Microsoft.Win32.RegistryView]::Registry64", self.registry_run_source)
        self.assertIn("[System.Security.AccessControl.RegistryRights]::SetValue", self.registry_run_source)
        self.assertIn("WINDOWS_LPE_REGISTRY_RUN_KEYS=VULNERABLE", self.registry_run_source)

    def test_topic17_has_reversible_original_state_and_no_other_value_override(self):
        self.assertIn("key_existed = $keyExisted", self.registry_run_source)
        self.assertIn("acl_sddl = $aclSddl", self.registry_run_source)
        self.assertIn("value_exists = $valueExists", self.registry_run_source)
        self.assertIn("$key.DeleteValue($valueName, $false)", self.registry_run_source)
        self.assertIn("$key.SetValue($valueName, [string]$state.value", self.registry_run_source)
        self.assertIn("registry Run scenario value is missing", self.registry_run_source)


if __name__ == "__main__":
    unittest.main()
