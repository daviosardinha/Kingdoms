"""Static contract for NORTH-only automatic Topic20 service recovery.

These tests do not reach Windows or claim a runtime SYSTEM shell.
The existing 20-technique Windows LPE catalog is intentionally unchanged.
"""
from pathlib import Path
import unittest
import yaml

ROOT = Path(__file__).resolve().parents[1]
INSTALL = (ROOT / "ansible/ws01-lpe-install.yml").read_text(encoding="utf-8")
AUTO = (ROOT / "ansible/north-topic20-autonomous.yml").read_text(encoding="utf-8")
SERVICE = (ROOT / "ansible/north-topic20-recovery-pilot.yml").read_text(encoding="utf-8")
HELPER = (ROOT / "ansible/north-topic20-interactive-pilot.yml").read_text(encoding="utf-8")
SOURCE = (ROOT / "assets/north-topic20/KingdomMetricsSessionShell.cs").read_text(encoding="utf-8")
PILOT = (ROOT / "scripts/validate-north-topic20-interactive-full.sh").read_text(encoding="utf-8")
PILOT_WRAPPER = (ROOT / "scripts/run-north-topic20-interactive-pilot.sh").read_text(encoding="utf-8")
AUTONOMOUS_RUNNER = (ROOT / "scripts/validate-north-topic20-autonomous.sh").read_text(encoding="utf-8")
READONLY = (ROOT / "ansible/north-topic20-autonomous-readonly.yml").read_text(encoding="utf-8")
UPGRADE = (ROOT / "scripts/upgrade-north-topic20-replay-helper.sh").read_text(encoding="utf-8")
RESUME = (ROOT / "scripts/resume-north-topic20-replay-upgrade.sh").read_text(encoding="utf-8")
MANIFEST = (ROOT / "playbooks.yml").read_text(encoding="utf-8")


class Topic20AutonomousSource(unittest.TestCase):
    def test_ws01_lpe_conditions_belong_to_roles_not_plays(self):
        plays = yaml.safe_load(INSTALL)
        seeded = [play for play in plays if isinstance(play, dict)
                  and str(play.get("name", "")).startswith("Seed the ")]
        self.assertEqual(len(seeded), 2)
        for play in seeded:
            self.assertNotIn("when", play)
            self.assertEqual(len(play["roles"]), 1)
            self.assertEqual(play["roles"][0]["role"], "windows_lpe")
            self.assertIn("when", play["roles"][0])
        self.assertEqual(seeded[0]["roles"][0]["when"], "domain_name != 'NORTH'")
        self.assertEqual(seeded[1]["roles"][0]["when"], "domain_name == 'NORTH'")
        self.assertEqual(seeded[0]["roles"][0]["vars"]["windows_lpe_profile"], "full-lpe")
        self.assertEqual(seeded[1]["roles"][0]["vars"]["windows_lpe_profile"], "none")
        self.assertTrue(seeded[1]["roles"][0]["vars"]["windows_lpe_allow_candidate"])

    def test_existing_north_manifest_is_preserved(self):
        self.assertIn("  - ws01-lpe-install.yml", MANIFEST)
        self.assertIn("  - kingdoms-health-final.yml", MANIFEST)
        self.assertIn("  - ws01-lpe-install.yml\n", MANIFEST)

    def test_north_only_import_guard(self):
        self.assertIn("domain_name == 'NORTH'", INSTALL)
        self.assertIn("north-topic20-recovery-pilot.yml", INSTALL)
        self.assertIn("north-topic20-interactive-pilot.yml", INSTALL)
        self.assertIn("north-topic20-autonomous.yml", INSTALL)
        self.assertNotIn("north-topic20-autonomous.yml", MANIFEST)

    def test_import_order_and_stage_reentrancy(self):
        order = ["north-topic20-recovery-pilot.yml", "north-topic20-interactive-pilot.yml",
                 "north-topic20-autonomous.yml"]
        positions = [INSTALL.index(name) for name in order]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("north_t20_stage_needed", INSTALL)
        self.assertIn("north_t20_helper_needed", INSTALL)
        self.assertIn("Partial/colliding Topic20 fixture", INSTALL)

    def test_no_normal_install_exploit(self):
        self.assertNotIn("north-topic20-rickon-session-write.yml", INSTALL)
        self.assertNotIn("north-topic20-interactive-learner-write.yml", INSTALL)
        self.assertNotIn("north_t20_interactive_action: arm", INSTALL)
        self.assertNotIn("NORTH_RICKON_PASSWORD", INSTALL)

    def test_auto_ws01_only_and_exact_domain(self):
        self.assertIn("  hosts: ws01", AUTO)
        self.assertIn("north.sevenkingdoms.local", AUTO)
        self.assertIn("$env:COMPUTERNAME -ine 'WS01'", AUTO)

    def test_auto_uses_unchanged_scm_service_and_script(self):
        self.assertIn("Name='KingdomMetricsSvc'", AUTO)
        self.assertIn("'LocalSystem'", AUTO)
        self.assertIn("maint.cmd", AUTO)
        self.assertIn("topic20-owner.json", AUTO)
        self.assertIn("interactive-owner.json", AUTO)
        self.assertIn("RUN PROCESS", AUTO)

    def test_auto_repeats_forever_by_day_without_student_interaction(self):
        self.assertIn("$trigger=$task.Triggers.Create(2)", AUTO)
        self.assertIn("$trigger.DaysInterval=1", AUTO)
        self.assertIn("$trigger.Repetition.Interval='PT2M'", AUTO)
        self.assertIn("$trigger.Repetition.Duration='P1D'", AUTO)
        self.assertIn("$task.Settings.StartWhenAvailable=$true", AUTO)
        self.assertIn("$task.Settings.AllowDemandStart=$false", AUTO)
        self.assertIn("$task.Settings.MultipleInstances=2", AUTO)

    def test_task_runs_only_known_service_as_system(self):
        self.assertIn("$exe='C:\\Windows\\System32\\sc.exe'", AUTO)
        self.assertIn("$args='start KingdomMetricsSvc'", AUTO)
        self.assertIn("$task.Principal.UserId='SYSTEM'", AUTO)
        self.assertIn("$task.Principal.LogonType=5", AUTO)
        self.assertNotIn("runas", AUTO.lower())
        self.assertNotIn("Add-Content", AUTO)

    def test_learner_cannot_modify_or_demand_start(self):
        self.assertIn("D:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;GR;;;BU)", AUTO)
        self.assertIn("$registered.SetSecurityDescriptor($sd,0x10)", AUTO)
        self.assertIn("BLOCKED_LEARNER_TASK_RIGHTS", AUTO)
        self.assertIn("BLOCKED_UNKNOWN_TRUSTEE", AUTO)
        self.assertIn("BLOCKED_DACL_MISSING_REQUIRED_RIGHTS", AUTO)

    def test_new_task_is_disabled_until_acl_and_action_pass(self):
        self.assertIn("$task.Settings.Enabled=$false", AUTO)
        self.assertIn("BLOCKED_TASK_CONTRACT_DRIFT", AUTO)
        self.assertIn("BLOCKED_DACL_MISSING_REQUIRED_RIGHTS", AUTO)
        self.assertIn("BLOCKED_INHERITABLE_DACL", AUTO)
        self.assertIn("if ($operation -eq 'apply' -and -not $registered.Enabled)", AUTO)
        self.assertLess(AUTO.index("$task.Settings.Enabled=$false"),
                        AUTO.index("BLOCKED_DACL_MISSING_REQUIRED_RIGHTS"))
        self.assertLess(AUTO.index("BLOCKED_DACL_MISSING_REQUIRED_RIGHTS"),
                        AUTO.index("if ($operation -eq 'apply' -and -not $registered.Enabled)"))

    def test_acl_comparison_avoids_powershell_enum_bitwise_cast(self):
        self.assertIn("$ace -isnot [Security.AccessControl.CommonAce]", AUTO)
        self.assertIn("$ace.AceType.ToString() -cne 'AccessAllowed'", AUTO)
        self.assertIn("$ace.IsInherited -or [int]$ace.AceFlags -ne 0", AUTO)
        self.assertIn("(([int]$raw.ControlFlags) -band 4096) -eq 0", AUTO)
        self.assertNotIn("$ace.AceFlags -band [Security.AccessControl.AceFlags]", AUTO)
        self.assertNotIn("$ace.AceType -ne [Security.AccessControl.AceType]", AUTO)
        self.assertLess(AUTO.index("BLOCKED_UNEXPECTED_ACE"),
                        AUTO.index("if ($operation -eq 'apply' -and -not $registered.Enabled)"))

    def test_readonly_diagnostic_cannot_modify_task_or_script(self):
        self.assertIn("NORTH_TOPIC20_AUTO_SNAPSHOT_TASK=", READONLY)
        self.assertIn("NORTH_TOPIC20_AUTO_SNAPSHOT_ACE", READONLY)
        self.assertIn("NORTH_TOPIC20_AUTO_SNAPSHOT_DACL_PROTECTED=", READONLY)
        for forbidden in ("Register-ScheduledTask", "Enable-ScheduledTask",
                          "Disable-ScheduledTask", "Unregister-ScheduledTask",
                          "SetSecurityDescriptor(", "Stop-Process", "Set-Content",
                          "Add-Content", "Start-ScheduledTask"):
            self.assertNotIn(forbidden, READONLY)

    def test_no_pilot_collisions_or_silent_replacements(self):
        self.assertIn("Workstation Metrics Automatic Recovery", AUTO)
        self.assertIn("Workstation Metrics Interactive Refresh", AUTO)
        self.assertIn("BLOCKED_ONE_TIME_PILOT_ARMED", AUTO)
        self.assertIn("$folder.RegisterTaskDefinition($name,$task,2", AUTO)
        self.assertIn("BLOCKED_TASK_CONTRACT_DRIFT", AUTO)

    def test_explicit_safe_pause_resume_remove_lifecycle(self):
        for action in ("apply", "validate", "pause", "resume", "remove"):
            self.assertIn("'" + action + "'", AUTO)
        self.assertIn("north_t20_auto_confirm | bool", AUTO)
        self.assertIn("BLOCKED_UNCLEAN_SCRIPT_BASELINE", AUTO)
        self.assertIn("NORTH_TOPIC20_AUTO_READY=PASS", AUTO)

    def test_helper_preserves_actual_system_token_and_rdp_session(self):
        self.assertIn('WindowsIdentity.GetCurrent().User.Value != "S-1-5-18"', SOURCE)
        self.assertIn("ExactActiveSession()", SOURCE)
        self.assertIn("DuplicateTokenEx(source", SOURCE)
        self.assertIn("SetTokenInformation(target, 12, ref session", SOURCE)
        self.assertIn("CreateProcessAsUser(target", SOURCE)
        self.assertIn("if (File.Exists(Proof))", SOURCE)

    def test_observe_auto_uses_recurring_task_not_one_shot(self):
        self.assertIn("north_t20_interactive_action in ['observe','observe-auto']", HELPER)
        self.assertIn("Workstation Metrics Automatic Recovery", HELPER)
        self.assertIn("Workstation Metrics Automatic Recovery", AUTO)
        self.assertIn('"north_t20_interactive_action":"observe-auto"', AUTONOMOUS_RUNNER)
        self.assertNotIn('"north_t20_interactive_action":"arm"', AUTONOMOUS_RUNNER)
        self.assertIn("Repetition.Interval -ne 'PT2M'", HELPER)

    def test_system_helper_allows_safe_reentry_after_shell_exits(self):
        self.assertIn("private static void RetireExitedShellProof()", SOURCE)
        self.assertIn('if (File.Exists(Proof)) RetireExitedShellProof();', SOURCE)
        self.assertIn("Process.GetProcessById(pid)", SOURCE)
        self.assertIn("oldProcessExited = old.HasExited;", SOURCE)
        self.assertIn("catch (ArgumentException)", SOURCE)
        self.assertIn("Previous proof PID still active; refusing duplicate shell", SOURCE)
        self.assertIn("Protected shell proof malformed; refusing automatic reset", SOURCE)
        self.assertIn("if (!oldProcessExited)", SOURCE)
        self.assertIn("File.Delete(Proof);", SOURCE)
        self.assertIn('new Mutex(false, @"Global\\NORTH_T20_SYSTEM_SHELL")', SOURCE)
        self.assertIn("if (gateAcquired) gate.ReleaseMutex()", SOURCE)
        self.assertLess(SOURCE.index('WindowsIdentity.GetCurrent().User.Value != "S-1-5-18"'),
                        SOURCE.index("RetireExitedShellProof();"))
        self.assertLess(SOURCE.index("if (!oldProcessExited)"),
                        SOURCE.index("File.Delete(Proof);"))
        self.assertLess(SOURCE.index("gateAcquired = gate.WaitOne(0, false)"),
                        SOURCE.index("RetireExitedShellProof();"))

    def test_replay_upgrade_requires_clean_owned_baseline(self):
        self.assertIn("NORTH_TOPIC20_STATE_SCRIPT=THREE_LINE_EXACT", UPGRADE)
        self.assertIn("NORTH_TOPIC20_STATE_SHELL_PROOF=True", UPGRADE)
        self.assertIn("NORTH_TOPIC20_AUTO_TASK_STATE=ENABLED", UPGRADE)
        self.assertIn("NORTH_TOPIC20_STATE_SCRIPT=ORIGINAL_TWO_LINE", UPGRADE)
        self.assertIn("NORTH_TOPIC20_STATE_SHELL_PROOF=False", UPGRADE)
        self.assertIn("NORTH_TOPIC20_REPLAY_READY=PASS", UPGRADE)
        self.assertLess(UPGRADE.index("run auto-pause"), UPGRADE.index("run old-shell-restore"))
        self.assertLess(UPGRADE.index("run old-shell-restore"), UPGRADE.index("run old-helper-remove"))
        self.assertLess(UPGRADE.index("run old-helper-remove"), UPGRADE.index("run new-helper-install"))
        self.assertLess(UPGRADE.index("run new-helper-install"), UPGRADE.index("run auto-resume"))
        self.assertNotIn("pilot arm", UPGRADE)
        self.assertNotIn("pilot disarm", UPGRADE)

    def test_upgrade_wrapper_accepts_verified_inner_install_success(self):
        self.assertIn("run new-helper-install NORTH_TOPIC20_PILOT_STAGE=PASS pilot install", UPGRADE)
        self.assertIn("NORTH_TOPIC20_INTERACTIVE_HELPER_INSTALLED=PASS", PILOT_WRAPPER)

    def test_partial_upgrade_resume_is_scoped_and_checks_installed_provenance(self):
        self.assertIn("new-helper-install.log", RESUME)
        self.assertIn("NORTH_TOPIC20_PILOT_STAGE=PASS", RESUME)
        self.assertIn("NORTH_TOPIC20_INTERACTIVE_HELPER_VALID=PASS", RESUME)
        self.assertIn("git diff --quiet", RESUME)
        self.assertIn("KingdomMetricsSessionShell.cs", RESUME)
        self.assertIn("NORTH_TOPIC20_AUTO_SNAPSHOT_TASK=Disabled", RESUME)
        self.assertIn("NORTH_TOPIC20_AUTO_SNAPSHOT_DACL_PROTECTED=True", RESUME)
        self.assertIn("NORTH_TOPIC20_AUTO_SNAPSHOT_ACE_COUNT=3", RESUME)
        self.assertIn("NORTH_TOPIC20_STATE_SCRIPT=ORIGINAL_TWO_LINE", RESUME)
        self.assertIn("NORTH_TOPIC20_STATE_SHELL_PROOF=False", RESUME)
        self.assertIn("NORTH_TOPIC20_STATE_RECOVERY_PROOF=False", RESUME)
        self.assertLess(RESUME.index("run disabled-task"), RESUME.index("run resume"))
        self.assertLess(RESUME.index("run helper"), RESUME.index("run resume"))
        self.assertNotIn("pilot install", RESUME)
        self.assertNotIn("pilot arm", RESUME)
        self.assertIn("NORTH_TOPIC20_REPLAY_READY=PASS", RESUME)

    def test_existing_manual_pilot_is_separate(self):
        self.assertIn("north-topic20-rickon-session-write.yml", PILOT)
        self.assertIn("run independent-arm", PILOT)
        self.assertNotIn("north-topic20-autonomous.yml", PILOT)
        self.assertIn("NORTH_TOPIC20_INTERACTIVE_SYSTEM_CMD=PASS", PILOT)


if __name__ == "__main__":
    unittest.main()
