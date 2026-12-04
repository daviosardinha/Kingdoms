"""Static regressions for the NORTH Topic 19 SeRestorePrivilege candidate.

These tests do not touch the registry, user rights, the scheduled task or an
interactive user session. Runtime qualification remains a separate gate.
"""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
DEFS = ROOT / "ansible/roles/windows_lpe/defaults/main.yml"
TASKS = ROOT / "ansible/roles/windows_lpe/tasks/main.yml"
RESTORE = ROOT / "ansible/roles/windows_lpe/tasks/techniques/serestore_privilege.yml"
FIXTURE = ROOT / "ansible/roles/windows_lpe/tasks/techniques/serestore_fixture.yml"
HELPER = ROOT / "ansible/roles/windows_lpe/files/KingdomRestoreWrite.cs"
LAUNCHER = ROOT / "ansible/roles/settings/north_kingdom_shell/files/KingdomShell.cs"
RETIRE = ROOT / "ansible/north-topic19-retire-sebackup.yml"


class NorthSeRestoreSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.defaults = DEFS.read_text(encoding="utf-8")
        cls.tasks = TASKS.read_text(encoding="utf-8")
        cls.restore = RESTORE.read_text(encoding="utf-8")
        cls.fixture = FIXTURE.read_text(encoding="utf-8")
        cls.helper = HELPER.read_text(encoding="utf-8")
        cls.launcher = LAUNCHER.read_text(encoding="utf-8")
        cls.retire = RETIRE.read_text(encoding="utf-8")

    def test_exact_candidate_and_profiles(self):
        self.assertIn("windows_lpe_serestore_privilege:", self.defaults)
        self.assertIn("right: SeRestorePrivilege", self.defaults)
        self.assertIn("windows_lpe_candidate_techniques:\n  - serestore_privilege", self.defaults)
        self.assertIn('full-lpe: "{{ windows_lpe_implemented_techniques }}"', self.defaults)
        self.assertNotIn("  - sebackup_privilege\n", self.defaults)
        self.assertIn("techniques/serestore_privilege.yml", self.tasks)
        self.assertNotIn("techniques/sebackup_privilege.yml", self.tasks)

    def test_reversible_lsa_assignment_is_bound_to_rickon(self):
        self.assertIn("target_account: 'NORTH\\rickon.stark'", self.defaults)
        for marker in (
            "LsaAddAccountRights", "LsaRemoveAccountRights",
            "state_file", "preexisting", "SeRestorePrivilege",
            "WINDOWS_LPE_SERESTORE_PRIVILEGE=APPLIED",
            "WINDOWS_LPE_SERESTORE_PRIVILEGE=VULNERABLE",
            "WINDOWS_LPE_SERESTORE_PRIVILEGE=CLEAN",
            "include_tasks: serestore_fixture.yml",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.restore)

    def test_dedicated_nonwritable_target_and_task(self):
        src = self.fixture
        for marker in (
            "KingdomRestoreTask", "Get-ScheduledTask",
            "New-ScheduledTaskTrigger -AtStartup",
            "New-ScheduledTaskPrincipal -UserId 'SYSTEM'",
            "Register-ScheduledTask", "SetSecurityDescriptor(",
            "0x001200A9", "AreAccessRulesProtected",
            "FileSystemRights]::ReadAndExecute", "FileSystemRights]::WriteData",
            "NORTH_SERESTORE_PRIVILEGE_FIXTURE=VULNERABLE",
            "NORTH_SERESTORE_PROTECTED_TASK=RESET",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, src)
        self.assertIn("Get-FileHash -LiteralPath $exe -Algorithm SHA256", src)
        self.assertIn("Unregister-ScheduledTask", src)
        self.assertIn("refusing cleanup", src)
        self.assertNotIn("schtasks.exe /run", src)
        self.assertNotIn("Start-Process", src)

    def test_writer_is_bounded_and_uses_actual_restore_semantics(self):
        src = self.helper
        for marker in (
            "SeRestorePrivilege", "AdjustTokenPrivileges", "LookupPrivilegeValue",
            "FILE_FLAG_BACKUP_SEMANTICS", "CreateFileW", "GENERIC_WRITE",
            "WindowsIdentity.GetCurrent().Name", r"NORTH\rickon.stark",
            "C:\\Kingdom LPE\\User Rights\\SeRestorePrivilege\\Protected\\KingdomRestoreTask.exe",
            "KingdomRestoreTask.original.exe", "KingdomShell.exe",
            "--apply", "--restore", "SHA256",
            "NORTH_SERESTORE_PROTECTED_WRITE=PASS",
            "NORTH_SERESTORE_ORIGINAL_BYTES_RESTORED=PASS",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, src)
        for forbidden in ("TcpClient", "HttpClient", "TcpListener", "WebClient", "Process.Start("):
            self.assertNotIn(forbidden, src)

    def test_system_shell_launcher_has_only_new_specific_task_case(self):
        src = self.launcher
        self.assertIn('name == "kingdomrestoretask"', src)
        self.assertIn("WindowsIdentity.GetCurrent().IsSystem", src)
        self.assertIn("RickonSession()", src)
        self.assertIn("RunFromTask();", src)
        for old in ("kingdomtaskbinary", "kingdomtaskdirectory", "KingdomBinarySvc"):
            self.assertIn(old, src)

    def test_topic19_uses_build_manifest_not_raw_binary_search(self):
        fixture = self.fixture
        for marker in (
            "KingdomShell.build.json",
            "source_sha256",
            "binary_sha256",
            "task_handler",
            "Get-FileHash -LiteralPath $sourcePath",
            "Get-FileHash -LiteralPath $shell",
            "Staged NORTH shell source or PE differs from the verified build manifest",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, fixture)
        self.assertNotIn("[Text.Encoding]::Unicode.GetString($bytes)", fixture)
        self.assertIn('if ($sourceText -notmatch \'name\\s*==\\s*"kingdomrestoretask"\'', fixture)

    def test_retirement_is_separate_and_opt_in(self):
        self.assertIn("north_retire_backup_confirm", self.retire)
        self.assertIn("north.sevenkingdoms.local", self.retire)
        self.assertIn("tasks_from: techniques/sebackup_privilege.yml", self.retire)
        self.assertIn("north_legacy_backup_state.stat.exists", self.retire)


if __name__ == "__main__":
    unittest.main()
