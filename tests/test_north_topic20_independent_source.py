"""Static contract for bounded SCM recovery learner proof and independent trigger.

No guest writes, service starts or scheduled-task registration occur in tests.
"""
from pathlib import Path
import subprocess
import unittest
import yaml

ROOT = Path(__file__).resolve().parents[1]
PLAY = ROOT / "ansible/north-topic20-independent-trigger.yml"
RUNNER = ROOT / "scripts/check-north-topic20-learner-cycle.sh"
PILOT = ROOT / "ansible/north-topic20-recovery-pilot.yml"
DEFAULTS = ROOT / "ansible/roles/windows_lpe/defaults/main.yml"


class NorthTopic20IndependentSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = PLAY.read_text(encoding="utf-8")
        cls.play = yaml.safe_load(cls.src)
        cls.runner = RUNNER.read_text(encoding="utf-8")
        cls.pilot = PILOT.read_text(encoding="utf-8")
        cls.defaults = yaml.safe_load(DEFAULTS.read_text(encoding="utf-8"))

    def test_exact_ws01_and_no_catalog_promotion(self):
        self.assertEqual(len(self.play), 1)
        self.assertEqual(self.play[0]["hosts"], "ws01")
        self.assertFalse(self.play[0]["gather_facts"])
        self.assertIn("north.sevenkingdoms.local", self.src)
        self.assertIn("NORTH_TOPIC20_TARGET=BLOCKED", self.src)
        self.assertEqual(self.defaults["windows_lpe_candidate_techniques"], ["ifeo_hijacking"])
        self.assertNotIn("service_recovery_command", self.defaults["windows_lpe_catalog"])
        self.assertIn("seimpersonate_privilege", self.defaults["windows_lpe_catalog"])

    def test_independent_task_has_no_learner_trigger_rights(self):
        for phrase in (
            "Workstation Metrics Refresh",
            "New-ScheduledTaskTrigger -Once",
            "New-ScheduledTaskPrincipal -UserId 'SYSTEM'",
            "sc.exe' -Argument 'start KingdomMetricsSvc'",
            "GetSecurityDescriptor(7)", "SetSecurityDescriptor(",
            "NORTH\\rickon.stark",
            "0x00120089",
            "NORTH_TOPIC20_INDEPENDENT_TRIGGER=ARMED",
            "NORTH_TOPIC20_INDEPENDENT_TRIGGER=DISARMED",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, self.src)
        self.assertNotIn("0x001200A9", self.src)
        self.assertNotIn("KingdomControlSvc", self.src)
        self.assertNotIn("KingdomBinarySvc", self.src)
        self.assertNotIn("KingdomSessionHelper.exe", self.src)
        self.assertNotIn("Invoke-Expression", self.src)
        self.assertNotIn("TcpListener", self.src)

    def test_bounded_script_line_only_and_actual_scm_evidence(self):
        expected = (
            "echo NORTH_TOPIC20_RICKON_CONTROLLED > "
            "C:\\ProgramData\\KingdomMetrics\\Evidence\\learner-attestation.txt"
        )
        self.assertIn(expected, self.src)
        self.assertIn("$lines.Count -ne 3", self.src)
        self.assertIn("script_sha256", self.src)
        self.assertIn("Get-ScheduledTaskInfo", self.src)
        self.assertIn("'nt authority\\system'", self.src)
        self.assertIn("NORTH_TOPIC20_INDEPENDENT_SCM_SYSTEM=PASS", self.src)
        self.assertIn("NORTH_TOPIC20_RICKON_SCRIPT_MARKER_EXECUTED=PASS", self.src)
        self.assertNotIn("NORTH_TOPIC20_INTERACTIVE_SYSTEM_CMD=PASS", self.src)

    def test_armed_task_output_and_safe_resume_are_explicit(self):
        names = [task.get("name", "") for task in self.play[0]["tasks"]]
        self.assertEqual(len(names), len(set(names)))
        self.assertIn("Inspect already armed exact task without modifying it", names)
        self.assertIn("Show armed one-shot task marker", names)
        self.assertIn("Show disarmed exact task marker", names)
        self.assertIn("Show restored script baseline marker", names)
        for marker in (
            "register: north_topic20_arm_result",
            "var: north_topic20_arm_result.output",
            "register: north_topic20_inspect_armed",
            "var: north_topic20_inspect_armed.output",
            "NORTH_TOPIC20_EXISTING_TRIGGER=OWNED",
            "script_sha256",
            "Learner recovery script drifted after arming",
            "register: north_topic20_disarm_result",
            "var: north_topic20_disarm_result.output",
            "register: north_topic20_restore_result",
            "var: north_topic20_restore_result.output",
            "- north_topic20_recovery_evidence.output is defined",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.src)
        for forbidden in (
            "Start-ScheduledTask", "Remove-Item -Recurse",
            "Set-ItemProperty",
        ):
            self.assertNotIn(forbidden, self.src)

    def test_runner_resumes_existing_arm_without_creating_second_task(self):
        self.assertIn("--resume-armed --execute", self.runner)
        self.assertIn('MODE=resume', self.runner)
        self.assertIn('NORTH_TOPIC20_EXISTING_TRIGGER=OWNED trigger inspect-armed', self.runner)
        self.assertIn('NORTH_TOPIC20_INDEPENDENT_TRIGGER=ARMED trigger arm', self.runner)
        self.assertIn('if [[ "$MODE" == "resume" ]]', self.runner)
        self.assertLess(self.runner.index('NORTH_TOPIC20_EXISTING_TRIGGER=OWNED'),
                        self.runner.index('NORTH_TOPIC20_INDEPENDENT_TRIGGER=ARMED'))
        self.assertLess(self.runner.index('NORTH_TOPIC20_INDEPENDENT_TRIGGER=ARMED'),
                        self.runner.index("STEP=independent-observe"))
        refusal = subprocess.run(
            ["bash", str(RUNNER), "--resume-armed"],
            capture_output=True, text=True, check=False,
        )
        self.assertNotEqual(refusal.returncode, 0)
        self.assertIn("--resume-armed --execute", refusal.stderr)

    def test_cleanup_refuses_unknown_artifacts_and_restores_exact_script(self):
        for phrase in (
            "Cannot disarm without owned marker",
            "Unexpected task definition",
            "Unexpected evidence artifact",
            "Script content differs from bounded proof",
            "WriteAllLines",
            "NORTH_TOPIC20_SCRIPT_BASELINE_RESTORED=PASS",
        ):
            self.assertIn(phrase, self.src)
        self.assertNotIn("Remove-Item -LiteralPath $root -Recurse", self.src)

    def test_kali_source_runner_and_fail_fast_sequence(self):
        syntax = subprocess.run(
            ["bash", "-n", str(RUNNER)], capture_output=True, text=True, check=False
        )
        self.assertEqual(syntax.returncode, 0, syntax.stderr)
        refuse = subprocess.run(
            ["bash", str(RUNNER)], capture_output=True, text=True, check=False
        )
        self.assertNotEqual(refuse.returncode, 0)
        self.assertIn("--execute", refuse.stderr)
        for marker in (
            "set -Eeuo pipefail", "umask 077", "flock -n 9",
            "NORTH_TOPIC20_BOUNDED_INDEPENDENT_RECOVERY=PASS",
            "NORTH_TOPIC20_RDP_WRITE_PROVENANCE=REVIEW_USER_EVIDENCE",
            "NORTH_TOPIC20_INTERACTIVE_SYSTEM_CMD=NOT_YET_PROVEN",
        ):
            self.assertIn(marker, self.runner)
        order = (
            "candidate-precheck", "independent-arm", "independent-observe",
            "independent-disarm", "bounded-restore", "candidate-restored",
            "candidate-reset", "candidate-clean", "candidate-reapply",
            "candidate-final", "existing-19", "ifeo-19", "ws01-security", "north-ad",
        )
        previous = -1
        for stage in order:
            pos = self.runner.index(stage)
            self.assertGreater(pos, previous, stage)
            previous = pos
        self.assertNotIn("rm -rf", self.runner)
        self.assertNotIn("SeImpersonatePrivilege", self.runner)
        self.assertNotIn("become_method: runas", self.runner.lower())


if __name__ == "__main__":
    unittest.main()
