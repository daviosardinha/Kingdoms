"""Source-only checks for the non-destructive Topic20 postcycle continuation."""
from pathlib import Path
import subprocess
import unittest
import yaml

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "scripts/check-north-topic20-final-only.sh"
PILOT = ROOT / "ansible/north-topic20-recovery-pilot.yml"
TRIGGER = ROOT / "ansible/north-topic20-independent-trigger.yml"

class NorthTopic20PostcycleSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runner = RUN.read_text(encoding="utf-8")
        cls.pilot = PILOT.read_text(encoding="utf-8")
        cls.trigger = TRIGGER.read_text(encoding="utf-8")
        cls.doc = yaml.safe_load(cls.trigger)[0]

    def test_shell_syntax_and_required_opt_in(self):
        p = subprocess.run(["bash", "-n", str(RUN)], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        p = subprocess.run(["bash", str(RUN)], capture_output=True, text=True)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("--confirm-transient-right", p.stderr)

    def test_exact_guest_read_only_postcycle_gate(self):
        self.assertEqual(self.doc["hosts"], "ws01")
        self.assertIn("north.sevenkingdoms.local", self.trigger)
        for marker in (
            "north_t20_trigger_action == 'postcycle-ready'",
            "NORTH_TOPIC20_POSTCYCLE_READY=PASS",
            "Independent one-shot task still registered",
            "Postcycle recovery script is not restored to two-line baseline",
            "learner-attestation.txt", "autonomous-trigger.json",
            "north_topic20_postcycle_ready.output",
        ):
            self.assertIn(marker, self.trigger)
        self.assertIn("register: north_topic20_apply_result", self.pilot)
        self.assertIn("var: north_topic20_apply_result.output", self.pilot)
        self.assertIn("- north_topic20_clean.output is defined", self.pilot)

    def test_resume_only_read_and_validate_no_rearm_reset_reapply(self):
        for forbidden in ("--resume-armed", "trigger arm", "trigger disarm",
                          "pilot reset", "pilot stage", "Start-ScheduledTask",
                          "north_topic20_action\":\"apply"):
            self.assertNotIn(forbidden, self.runner)
        order = ["restored-script", "candidate-final", "implemented-19",
                 "ifeo-19", "ws01-security", "north-ad"]
        last = -1
        for name in order:
            ix = self.runner.index("check " + name)
            self.assertGreater(ix, last)
            last = ix
        self.assertIn("NORTH_TOPIC20_BOUNDED_POSTCYCLE_ACCEPTANCE=PASS", self.runner)
        self.assertIn("NORTH_TOPIC20_INTERACTIVE_SYSTEM_CMD=NOT_YET_PROVEN", self.runner)
        self.assertIn("windows_lpe_profile", self.runner)
        self.assertIn("flock -n 9", self.runner)
        self.assertIn("git diff --quiet", self.runner)

if __name__ == "__main__":
    unittest.main()
