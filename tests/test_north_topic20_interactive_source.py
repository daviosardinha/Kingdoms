import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
CS = (ROOT / "assets/north-topic20/KingdomMetricsSessionShell.cs").read_text()
PLAYBOOK = (ROOT / "ansible/north-topic20-interactive-pilot.yml").read_text()
RUNNER = (ROOT / "scripts/run-north-topic20-interactive-pilot.sh").read_text()
FULL = (ROOT / "scripts/validate-north-topic20-interactive-full.sh").read_text()
LEARNER = (ROOT / "ansible/north-topic20-rickon-session-write.yml").read_text()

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
        self.assertIn("$task.SetSecurityDescriptor($locked,0x10)", PLAYBOOK)
        self.assertNotIn("$task.SetSecurityDescriptor($locked,0)", PLAYBOOK)
        self.assertIn('$got.DiscretionaryAcl.Count -ne 3', PLAYBOOK)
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
    def test_scoped_restoration_of_previously_closed_system_shell(self):
        # A learner might close the verified SYSTEM CMD before cleanup runs.
        # The proof remains, but there is no longer a matching Win32_Process.
        restore = PLAYBOOK.split(
            "    - name: Close only the proven pilot console and restore original maint.cmd", 1
        )[1].split("    - name: Display restore evidence", 1)[0]
        self.assertIn("$exited=$null -eq $p", restore)
        self.assertIn("if ($exited) {", restore)
        self.assertIn("another marked CMD exists; refuse restoration", restore)
        self.assertIn("PID reused or process changed; do not kill", restore)
        self.assertIn("$sid.Sid -cne 'S-1-5-18'", restore)
        self.assertIn("if (-not $exited) {\n            Stop-Process -Id $p.ProcessId", restore)
        self.assertIn("outcome=VERIFIED_SHELL_ALREADY_EXITED", restore)
        self.assertIn("outcome=VERIFIED_SHELL_TERMINATED", restore)
        self.assertIn("Interactive shell proof malformed; refuse restoration", restore)
        self.assertIn("outcome=ABORTED_NO_SHELL_PROOF", restore)
        self.assertLess(restore.index("$exited=$null -eq $p"),
                        restore.index("$o=Invoke-CimMethod -InputObject $p"))
        self.assertLess(restore.index("if ($exited) {"),
                        restore.index("Stop-Process -Id $p.ProcessId"))

    def test_kali_only_rickon_write_provenance(self):
        self.assertIn("-LogonType Interactive -RunLevel Limited", LEARNER)
        self.assertIn("NORTH\\rickon.stark", LEARNER)
        self.assertIn("$label -ne 'S-1-16-8192'", LEARNER)
        self.assertIn('Add-Content -LiteralPath $script -Value $third', LEARNER)
        self.assertIn('NORTH_TOPIC20_RICKON_WRITE=PASS', LEARNER)
        self.assertIn('Unregister-ScheduledTask', LEARNER)
        self.assertNotIn('become_method: runas', LEARNER)
        self.assertNotIn('NORTH_RICKON_PASSWORD', LEARNER)
    def test_system_sid_and_exact_rdp_session(self):
        self.assertIn('GetOwnerSid', PLAYBOOK)
        self.assertIn("$sid.Sid -cne 'S-1-5-18'", PLAYBOOK)
        self.assertIn('[int]$active[0].Groups[1].Value -ne [int]$record.session', PLAYBOOK)
        self.assertIn('NORTH_TOPIC20_INTERACTIVE_SCM_BASELINE_SYSTEM=PASS', PLAYBOOK)
    def test_full_kali_end_to_end_and_regressions(self):
        stages = ['helper-before', 'rickon-medium-write', 'independent-arm',
                  'independent-system-observe', 'independent-disarm',
                  'scoped-shell-and-script-restore', 'restored-script',
                  'recovery-mechanics', 'existing-19', 'ifeo-19',
                  'ws01-security', 'north-ad-health', 'helper-final']
        positions = [FULL.index(s) for s in stages]
        self.assertEqual(positions, sorted(positions))
        self.assertIn('NORTH_TOPIC20_FULL_ACCEPTANCE=PASS', FULL)
        self.assertIn("--confirm-transient-right", FULL)
        self.assertIn('north-topic20-rickon-session-write.yml', FULL)
        self.assertIn('NORTH_TOPIC20_RICKON_SESSION_MEDIUM=PASS', FULL)
        self.assertNotIn('NORTH_RICKON_PASSWORD', FULL)
        self.assertIn('Do not blindly retry', FULL)
        self.assertIn('NORTH_TOPIC20_INTERACTIVE_SYSTEM_CMD=PASS', FULL)
    def test_restoration_of_scm_baseline_evidence(self):
        self.assertIn('Remove-Item -LiteralPath $baseline', PLAYBOOK)
        self.assertIn('NORTH_TOPIC20_POSTCYCLE_READY=PASS', FULL)
    def test_no_default_lifecycle_execution(self):
        self.assertIn("BRANCH=", RUNNER)
        self.assertIn("--execute", RUNNER)
        self.assertIn("flock -n", RUNNER)
        self.assertNotIn("--pilot-cycle", RUNNER)

if __name__ == "__main__":
    unittest.main()
