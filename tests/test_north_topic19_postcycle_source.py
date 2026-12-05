"""Static contract for the one-shot NORTH Topic 19 post-cycle acceptance."""
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "scripts/check-north-topic19-postcycle.sh"


class NorthTopic19PostcycleSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = RUNNER.read_text(encoding="utf-8")

    def test_shell_syntax(self):
        completed = subprocess.run(
            ["bash", "-n", str(RUNNER)], cwd=ROOT, capture_output=True,
            text=True, check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)

    def test_approval_is_required_before_any_guest_calls(self):
        completed = subprocess.run(
            ["bash", str(RUNNER)], cwd=ROOT, capture_output=True,
            text=True, check=False,
        )
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("--confirm-transient-right", completed.stderr)
        self.assertLess(self.src.index("--confirm-transient-right"),
                        self.src.index("run_stage source"))

    def test_only_exact_north_profiles_are_validated(self):
        s = self.src
        for expected in (
            "len(items) == 19", "candidate == ['ifeo_hijacking']",
            "set(items + candidate)", "'sebackup_privilege' not in items",
            "windows_lpe_implemented_techniques",
            'windows_lpe_profile":"full-lpe"',
            'windows_lpe_action":"validate"',
            'windows_lpe_techniques":["ifeo_hijacking"]',
            'windows_lpe_allow_candidate":true',
            'WINDOWS_LPE_${item^^}=VULNERABLE',
        ):
            with self.subTest(expected=expected):
                self.assertIn(expected, s)
        self.assertNotIn('windows_lpe_action":"apply"', s)
        self.assertNotIn('windows_lpe_action":"reset"', s)
        self.assertNotIn("scripts/course1-phase04-acceptance.sh", s)

    def test_checks_security_and_ad_after_all_19(self):
        s = self.src
        markers = (
            "PHASE04_WS01_NORTH_DOMAIN=PASS",
            "PHASE04_WS01_RICKON_NONADMIN_RDP=PASS",
            "PHASE04_WS01_SECURITY_CONTROLS=PASS",
            "NORTH_EXERCISE_AD_HEALTH=PASS host=$host",
            "NORTH_TOPIC19_IMPLEMENTED_FIXTURES=19/19",
            "NORTH_TOPIC19_POSTCYCLE_SCOPE=VALIDATE_ONLY",
        )
        for marker in markers:
            with self.subTest(marker=marker):
                self.assertIn(marker, s)
        self.assertLess(s.index("run_stage implemented-19"),
                        s.index("run_stage ifeo-candidate"))
        self.assertLess(s.index("run_stage ifeo-candidate"),
                        s.index("run_stage ws01-security"))
        self.assertLess(s.index("run_stage ws01-security"),
                        s.index("run_stage ad-health"))

    def test_source_is_fail_closed_and_preserves_private_logs(self):
        s = self.src
        for word in (
            "set -Eeuo pipefail", "umask 077", "git diff --quiet",
            "git ls-files --others", "flock -n 9", "mktemp -d",
            "chmod 700", "stages.tsv", "summary.txt",
            "NORTH_TOPIC19_POSTCYCLE_ACCEPTANCE=",
            "SeBatchLogonRight", "trap on_exit EXIT",
            "return 1", "tail -n 35",
        ):
            with self.subTest(word=word):
                self.assertIn(word, s)


if __name__ == "__main__":
    unittest.main()
