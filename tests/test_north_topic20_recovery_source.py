"""Static regressions for the NORTH Topic 20 service-recovery feasibility gate.

No guest writes, service creation, crashing, exploit, or cleanup are performed.
The established SeImpersonatePrivilege role and the implemented 19 remain intact.
"""
from pathlib import Path
import subprocess
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "ansible/north-topic20-recovery-readonly-audit.yml"
RUNNER = ROOT / "scripts/check-north-topic20-recovery.sh"
DOC = ROOT / "docs/north-topic20-recovery-pilot.md"
DACL = ROOT / "ansible/roles/windows_lpe/tasks/techniques/weak_service_dacl.yml"
DEFAULTS = ROOT / "ansible/roles/windows_lpe/defaults/main.yml"


class NorthTopic20RecoverySourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit_text = AUDIT.read_text(encoding="utf-8")
        cls.play = yaml.safe_load(cls.audit_text)
        cls.runner = RUNNER.read_text(encoding="utf-8")
        cls.doc = DOC.read_text(encoding="utf-8")
        cls.dacl = DACL.read_text(encoding="utf-8")
        cls.defaults = yaml.safe_load(DEFAULTS.read_text(encoding="utf-8"))

    def test_exact_ws01_target_and_readonly_guest_tasks(self):
        self.assertEqual(len(self.play), 1)
        self.assertEqual(self.play[0]["hosts"], "ws01")
        self.assertFalse(self.play[0]["gather_facts"])
        self.assertIn("north.sevenkingdoms.local", self.audit_text)
        self.assertIn("NORTH_TOPIC20_TARGET=PASS", self.audit_text)
        self.assertIn("$Ansible.Changed = $false", self.audit_text)
        for task in self.play[0]["tasks"]:
            self.assertNotIn("ansible.windows.win_copy", task)
            self.assertNotIn("ansible.windows.win_file", task)
            self.assertNotIn("ansible.windows.win_shell", task)
            self.assertNotIn("ansible.windows.win_command", task)
        for phrase in (
            "New-Service", "Set-Service", "Stop-Service", "Start-Service",
            "Remove-Item", "Set-Acl", "Register-ScheduledTask",
            "Unregister-ScheduledTask", "sc.exe failure",
            "sc.exe config", "sc.exe sdset", "Add-Type",
        ):
            self.assertNotIn(phrase, self.audit_text)

    def test_new_fixture_is_isolated_and_collision_fails_closed(self):
        for value in (
            "KingdomMetricsSvc", "Workstation Metrics Refresh",
            r"C:\ProgramData\KingdomMetrics",
            "Get-Service -Name $newService",
            "Get-ScheduledTask -TaskName $newTask",
            "Test-Path -LiteralPath $root",
            "NORTH_TOPIC20_PREFLIGHT=BLOCKED_COLLISION",
            "NORTH_TOPIC20_NEW_FIXTURE_ABSENT=PASS",
            "NORTH_TOPIC20_PREREQUISITES=PASS",
        ):
            with self.subTest(value=value):
                self.assertIn(value, self.audit_text)

    def test_topic06_is_the_service_config_right_not_recovery_script(self):
        self.assertIn("KingdomControlSvc", self.dacl)
        self.assertIn("SERVICE_CHANGE_CONFIG", self.dacl)
        self.assertIn("KingdomControlSvc", self.audit_text)
        self.assertIn("userAce.Groups[1].Value -notmatch 'DC'", self.audit_text)
        self.assertIn("NORTH_TOPIC20_TOPIC06_CHANGE_CONFIG=OBSERVED", self.audit_text)
        self.assertIn("No learner", self.doc)
        self.assertIn("SERVICE_CHANGE_CONFIG", self.doc)
        self.assertIn("SC_ACTION_RUN_COMMAND", self.doc)
        self.assertIn("maint.cmd", self.doc)
        self.assertIn("Topic 07", self.doc)
        self.assertIn("Topic 11", self.doc)

    def test_preexisting_topic20_is_never_replaced_by_a_source_audit(self):
        catalog = self.defaults["windows_lpe_catalog"]
        implemented = self.defaults["windows_lpe_implemented_techniques"]
        self.assertIn("seimpersonate_privilege", catalog)
        self.assertIn("seimpersonate_privilege", implemented)
        self.assertNotIn("service_recovery_command", catalog)
        self.assertNotIn("service_recovery_command", implemented)
        self.assertEqual(len(catalog), 20)
        self.assertEqual(len(implemented), 19)
        self.assertIn("No full-lpe integration", self.doc)

    def test_kali_runner_is_source_only_or_readonly_audit(self):
        syntax = subprocess.run(
            ["bash", "-n", str(RUNNER)], cwd=ROOT, capture_output=True,
            text=True, check=False,
        )
        self.assertEqual(syntax.returncode, 0, syntax.stderr)
        refusal = subprocess.run(
            ["bash", str(RUNNER), "--apply"], cwd=ROOT,
            capture_output=True, text=True, check=False,
        )
        self.assertNotEqual(refusal.returncode, 0)
        self.assertIn("provisioning is NOT implemented", refusal.stderr)
        self.assertIn("case \"$MODE\"", self.runner)
        self.assertIn("--check|--audit", self.runner)
        self.assertIn("git diff --quiet", self.runner)
        self.assertIn("refs/remotes/origin/$BRANCH", self.runner)
        self.assertIn("NORTH_TOPIC20_RECOVERY_SOURCE=PASS", self.runner)
        self.assertNotIn("windows_lpe_action=apply", self.runner)


if __name__ == "__main__":
    unittest.main()
