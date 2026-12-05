"""Static checks for the separate, fail-closed Topic 19 neutral-name migration.

No guest operations, Registry writes, task launches or resets happen here.
"""
from pathlib import Path
import subprocess
import unittest
import yaml

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "scripts/migrate-north-topic19-neutral-fixture.sh"
DEFAULTS = ROOT / "ansible/roles/windows_lpe/defaults/main.yml"
TECHNIQUE = ROOT / "ansible/roles/windows_lpe/tasks/techniques/ifeo_hijacking.yml"
OLD_AUDIT = ROOT / "ansible/north-topic19-ifeo-audit.yml"


class NorthTopic19NeutralMigrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.script = RUNNER.read_text(encoding="utf-8")
        cls.defaults = yaml.safe_load(DEFAULTS.read_text(encoding="utf-8"))
        cls.technique = TECHNIQUE.read_text(encoding="utf-8")
        cls.audit = OLD_AUDIT.read_text(encoding="utf-8")

    def test_bash_syntax_and_default_refusal(self):
        syntax = subprocess.run(
            ["bash", "-n", str(RUNNER)], cwd=ROOT, capture_output=True,
            text=True, check=False,
        )
        self.assertEqual(syntax.returncode, 0, syntax.stderr)
        refusal = subprocess.run(
            ["bash", str(RUNNER)], cwd=ROOT, capture_output=True,
            text=True, check=False,
        )
        self.assertNotEqual(refusal.returncode, 0)
        self.assertIn("--execute-neutral-migration", refusal.stderr)

    def test_all_student_visible_fixture_names_are_neutral(self):
        d = self.defaults["windows_lpe_ifeo_hijacking"]
        self.assertEqual(d["task_name"], "KingdomInventoryHeartbeat")
        self.assertEqual(d["root"], r"C:\Kingdom LPE\Workstation Inventory")
        self.assertTrue(d["registry_subkey"].endswith(r"\KingdomInventoryAgent.exe"))
        for value in (d["task_name"], d["root"], d["registry_subkey"]):
            self.assertNotIn("ifeo", value.lower())
            self.assertNotIn("hijack", value.lower())

        for good in (
            "KingdomInventoryHeartbeat", "KingdomInventoryAgent.exe",
            "KingdomSessionHelper.exe", "KingdomSessionProof.txt",
            r"C:\Kingdom LPE\Workstation Inventory",
        ):
            self.assertTrue(good in self.technique or good in str(d), good)
        for old in (
            "KingdomIfeoHeartbeat", "KingdomIfeoTarget.exe",
            "KingdomIfeoProof.exe", "KingdomIfeoProof.txt",
            r"C:\Kingdom LPE\IFEO Hijacking",
        ):
            self.assertNotIn(old, self.technique)

    def test_old_qualified_fixtures_are_checked_as_retired_residue(self):
        # The old installer must reset the old fixture; new code cannot adopt
        # or silently overwrite the previous ownership marker.
        for marker in (
            "KingdomIfeoHeartbeat", "KingdomIfeoTarget.exe",
            r"C:\Kingdom LPE\IFEO Hijacking",
            "NORTH_TOPIC19_PREFLIGHT=FAIL",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.audit)

    def test_order_and_isolation(self):
        s = self.script
        self.assertIn("set -Eeuo pipefail", s)
        self.assertIn("umask 077", s)
        self.assertIn("flock -n 9", s)
        self.assertIn("mktemp -d", s)
        self.assertIn("git -C", s)
        self.assertIn("NORTH_TOPIC19_INTERACTIVE_SHELL=REQUIRES_NEW_OPERATOR_PROOF", s)
        steps = (
            "new-source", "old-source", "new-clean-before", "old-vulnerable",
            "old-scoped-reset", "old-clean", "old-residue-audit", "new-apply",
            "new-validate", "new-postcycle",
        )
        last = -1
        for label in steps:
            index = s.index("step " + label)
            self.assertGreater(index, last, label)
            last = index
        self.assertNotIn("windows_lpe_profile: full-lpe", s)
        self.assertNotIn("lab-mode.sh", s)
        self.assertNotIn("reboot", s.lower())
        self.assertNotIn("rm -rf", s)
        self.assertNotIn("Stop-Process", s)


if __name__ == "__main__":
    unittest.main()
