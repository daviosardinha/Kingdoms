import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
CS = (ROOT / "assets/north-topic20/KingdomMetricsSessionShell.cs").read_text()
PLAYBOOK = (ROOT / "ansible/north-topic20-interactive-pilot.yml").read_text()
RUNNER = (ROOT / "scripts/run-north-topic20-interactive-pilot.sh").read_text()

class InteractiveSourceContracts(unittest.TestCase):
    def test_exact_system_identity_required(self):
        self.assertIn('WindowsIdentity.GetCurrent().User.Value != "S-1-5-18"', CS)
        self.assertIn('"--north-topic20-interactive"', CS)
    def test_exact_active_rdp_user_required(self):
        self.assertIn('TargetUser = "rickon.stark"', CS)
        self.assertIn('TargetDomain = "NORTH"', CS)
        self.assertIn("WtsState.Active", CS)
        self.assertIn('StartsWith("RDP-Tcp"', CS)
        self.assertIn("Multiple Rickon RDP sessions", CS)
    def test_system_token_is_used_in_user_session(self):
        for item in ["DuplicateTokenEx", "SetTokenInformation", "CreateProcessAsUser",
                     "SeTcbPrivilege", "SeAssignPrimaryTokenPrivilege",
                     "SeIncreaseQuotaPrivilege", "winsta0\\default"]:
            self.assertIn(item, CS)
    def test_proof_is_protected_and_mode_is_opt_in(self):
        self.assertIn("interactive-shell.json", CS)
        self.assertIn("Refusing non-SYSTEM caller", CS)
        self.assertNotIn("TcpListener", CS)
        self.assertNotIn("WebClient", CS)
    def test_instructor_controls_and_scope(self):
        for term in ["hosts: ws01", "north_t20_interactive_execute",
                     "NORTH_TOPIC20_INTERACTIVE_HELPER_VALID=PASS",
                     "NORTH_TOPIC20_INTERACTIVE_SYSTEM=PASS",
                     "NORTH_TOPIC20_INTERACTIVE_RESTORED=PASS",
                     "NORTH_TOPIC20_INTERACTIVE_TRIGGER_DISARMED=PASS"]:
            self.assertIn(term, PLAYBOOK)
        self.assertNotIn("hosts: all", PLAYBOOK)
    def test_scheduled_trigger_is_disabled_until_dacl_verified(self):
        self.assertIn('New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 2) -Disable -DisallowDemandStart', PLAYBOOK)
        self.assertIn("$task.SetSecurityDescriptor($locked,0)", PLAYBOOK)
        self.assertIn("$task.GetSecurityDescriptor(4)", PLAYBOOK)
        self.assertIn('NORTH_TOPIC20_INTERACTIVE_TASK_DACL=PASS', PLAYBOOK)
        self.assertLess(PLAYBOOK.index('New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 2) -Disable'),
                        PLAYBOOK.index('Enable-ScheduledTask'))
        self.assertLess(PLAYBOOK.index('$task.GetSecurityDescriptor(4)'),
                        PLAYBOOK.index('Enable-ScheduledTask'))
        self.assertLess(PLAYBOOK.index('NORTH_TOPIC20_INTERACTIVE_TASK_DACL=PASS'),
                        PLAYBOOK.index('Enable-ScheduledTask'))
    def test_kali_requires_action_specific_evidence(self):
        self.assertIn('MARKERS=(NORTH_TOPIC20_INTERACTIVE_TASK_DACL=PASS NORTH_TOPIC20_INTERACTIVE_TRIGGER_ARMED=PASS)', RUNNER)
        self.assertIn('MARKERS=(NORTH_TOPIC20_INTERACTIVE_SYSTEM=PASS)', RUNNER)
        self.assertIn('for marker in "${MARKERS[@]}"; do', RUNNER)
    def test_failed_trigger_can_be_disarmed_and_restored_without_claiming_shell(self):
        self.assertIn("Disable-ScheduledTask -TaskName '{{ t20_trigger }}'", PLAYBOOK)
        self.assertIn('outcome=ABORTED_NO_SHELL_PROOF', PLAYBOOK)
        self.assertIn('Untracked SYSTEM console possible; refuse blind restore', PLAYBOOK)
    def test_no_default_lifecycle_execution(self):
        self.assertIn("BRANCH=", RUNNER)
        self.assertIn("--execute", RUNNER)
        self.assertIn("flock -n", RUNNER)
        self.assertNotIn("--pilot-cycle", RUNNER)

if __name__ == "__main__":
    unittest.main()
