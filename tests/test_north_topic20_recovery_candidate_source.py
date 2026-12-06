"""Static contract for the separate, opt-in NORTH Topic 20 recovery mechanics pilot.

All tests are source-only. No Windows service, registry, token or task is altered.
"""
from pathlib import Path
import unittest
import yaml

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / "ansible/north-topic20-recovery-pilot.yml"
AUDIT = ROOT / "ansible/north-topic20-recovery-readonly-audit.yml"
DEFAULTS = ROOT / "ansible/roles/windows_lpe/defaults/main.yml"
DACL = ROOT / "ansible/roles/windows_lpe/tasks/techniques/weak_service_dacl.yml"


class NorthTopic20RecoveryCandidateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = PILOT.read_text(encoding="utf-8")
        cls.play = yaml.safe_load(cls.src)
        cls.defaults = yaml.safe_load(DEFAULTS.read_text(encoding="utf-8"))

    def test_exact_target_and_independent_opt_in(self):
        self.assertEqual(len(self.play), 1)
        p = self.play[0]
        self.assertEqual(p["hosts"], "ws01")
        self.assertFalse(p["gather_facts"])
        self.assertEqual(p["vars"]["north_topic20_action"], "status")
        self.assertFalse(p["vars"]["north_topic20_allow_changes"])
        self.assertIn("north.sevenkingdoms.local", self.src)
        self.assertIn("north_topic20_allow_changes | bool", self.src)
        self.assertIn("NORTH_TOPIC20_TARGET=PASS", self.src)
        self.assertEqual(
            self.defaults["windows_lpe_candidate_techniques"], ["ifeo_hijacking"]
        )
        self.assertEqual(len(self.defaults["windows_lpe_catalog"]), 20)
        self.assertNotIn("recovery", " ".join(self.defaults["windows_lpe_catalog"]))

    def test_service_is_protected_and_script_is_the_only_weak_object(self):
        for phrase in (
            "KingdomMetricsSvc",
            "C:\\ProgramData\\KingdomMetrics",
            "Bin\\KingdomMetricsSvc.exe",
            "Tasks\\maint.cmd",
            "SCM",
            "'sc.exe failure'",
            "ReadAndExecute, Write",
            "ChangePermissions",
            "NORTH_TOPIC20_SERVICE_DACL_PROTECTED=PASS",
            "NORTH_TOPIC20_RECOVERY_SCRIPT_WRITABLE=PASS",
        ):
            with self.subTest(phrase=phrase):
                if phrase == "'sc.exe failure'":
                    self.assertIn("sc.exe failure $name", self.src)
                else:
                    self.assertIn(phrase, self.src)
        self.assertIn("'run/0/run/0/run/0'", self.src)
        self.assertIn("sc.exe qfailure $name", self.src)
        self.assertIn("sc.exe sdshow $name", self.src)
        self.assertIn("'DC|RP|WP|WD|WO'", self.src)
        self.assertNotIn("KingdomControlSvc", self.src)
        self.assertNotIn("KingdomBinarySvc", self.src)
        self.assertNotIn("KingdomSessionHelper", self.src)
        self.assertIn("SERVICE_CHANGE_CONFIG", DACL.read_text(encoding="utf-8"))

    def test_real_scm_crash_proof_not_falsely_called_interactive(self):
        self.assertIn("Process.GetCurrentProcess().Kill()", self.src)
        self.assertIn("Start-Service -Name $name", self.src)
        self.assertIn("NORTH_TOPIC20_SCM_BASELINE_SYSTEM=PASS", self.src)
        self.assertNotIn("NORTH_TOPIC20_INTERACTIVE_SYSTEM=PASS", self.src)
        self.assertNotIn("NORTH_TOPIC20_LEARNER_EXPLOIT=PASS", self.src)
        self.assertNotIn("CreateProcessAsUser", self.src)
        self.assertNotIn("TcpListener", self.src)
        self.assertNotIn("New-ScheduledTask", self.src)
        self.assertNotIn("Register-ScheduledTask", self.src)

    def test_existing_guest_can_repair_only_maint_cmd_acl(self):
        self.assertIn("repair-script-acl", self.src)
        self.assertIn("NORTH_TOPIC20_SCRIPT_ACL_REPAIR=PASS", self.src)
        self.assertIn("register: north_topic20_script_acl_repair", self.src)
        self.assertIn("var: north_topic20_script_acl_repair.output", self.src)
        self.assertIn("$state.recovery_command -cne $expectedCmd", self.src)
        self.assertIn("Script content differs from original two-line baseline", self.src)
        self.assertIn("Independent trigger already armed", self.src)
        self.assertIn("FileSystemRights]::Synchronize", self.src)
        self.assertIn("SetAccessRule($rule)", self.src)
        self.assertIn("Script-only Write ACL verification failed", self.src)
        self.assertIn("$users[0].FileSystemRights", self.src)
        self.assertIn("[Security.AccessControl.FileSystemRights]::Write", self.src)
        self.assertNotIn("'ReadAndExecute, Modify'", self.src)
        self.assertNotIn("'ReadAndExecute, FullControl'", self.src)

    def test_partial_failure_is_not_silently_removed(self):
        for phrase in (
            "topic20-owner.json",
            "schema=1",
            "Fixture root collision",
            "Existing candidate",
            "schema -ne 1",
            "Unexpected candidate file",
            "ReparsePoint",
            "NORTH_TOPIC20_RECOVERY_CANDIDATE=CLEAN",
        ):
            with self.subTest(phrase=phrase):
                if phrase == "Existing candidate":
                    self.assertIn("Fixture service collision", self.src)
                else:
                    self.assertIn(phrase, self.src)


if __name__ == "__main__":
    unittest.main()
