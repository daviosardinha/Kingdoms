"""NORTH Topic 19 Kali-only operator flow: source checks, no guest execution."""
from pathlib import Path
import subprocess
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/check-north-topic19-ifeo.sh"
PLAY = ROOT / "ansible/north-topic19-ifeo-kali-proof.yml"


class NorthTopic19KaliExerciseSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.script = SCRIPT.read_text(encoding="utf-8")
        cls.source = PLAY.read_text(encoding="utf-8")
        cls.play = yaml.safe_load(cls.source)

    def test_shell_syntax(self):
        result = subprocess.run(
            ["bash", "-n", str(SCRIPT)], capture_output=True, text=True, check=False
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_ansible_yaml_is_scoped_to_ws01(self):
        self.assertEqual(len(self.play), 1)
        self.assertEqual(self.play[0]["hosts"], "ws01")
        self.assertFalse(self.play[0]["gather_facts"])
        self.assertIn("north.sevenkingdoms.local", self.source)
        self.assertIn("NORTH\\rickon.stark", self.source)

    def test_rickon_impersonation_is_required_on_scoped_operation(self):
        tasks = self.play[0]["tasks"]
        named = [t for t in tasks if "Rickon" in t.get("name", "") and "Debugger" in t.get("name", "")]
        self.assertEqual(len(named), 1)
        writer = named[0]
        self.assertTrue(writer["become"])
        self.assertEqual(writer["become_method"], "runas")
        self.assertEqual(writer["become_user"], "NORTH\\rickon.stark")
        self.assertIn("logon_type=interactive", writer["become_flags"])
        self.assertIn("WindowsBuiltInRole]::Administrator", writer["ansible.windows.win_powershell"]["script"])
        self.assertIn("WindowsIdentity]::GetCurrent()", writer["ansible.windows.win_powershell"]["script"])
        self.assertIn("RegistryRights]::SetValue", writer["ansible.windows.win_powershell"]["script"])
        self.assertNotIn("Start-ScheduledTask", self.source)

    def test_native_rickon_token_inspection_precedes_registry_mutation(self):
        self.assertIn("ansible.windows.win_whoami:", self.source)
        self.assertIn("NORTH_TOPIC19_TOKEN_INTEGRITY_SID=", self.source)
        self.assertIn("north_topic19_token.label.sid | default('') == 'S-1-16-8192'", self.source)
        self.assertIn("Do not continue with a higher-integrity or unverified learner token", self.source)
        tasks = self.play[0]["tasks"]
        inspect = next(i for i, t in enumerate(tasks) if "ansible.windows.win_whoami" in t)
        validate = next(i for i, t in enumerate(tasks) if "Fail closed unless Rickon" in t.get("name", ""))
        writer = next(i for i, t in enumerate(tasks) if "Test exact IFEO Debugger weakness" in t.get("name", ""))
        self.assertLess(inspect, validate)
        self.assertLess(validate, writer)
        self.assertNotIn("$tokenGroups", self.source)
    def test_fixed_target_and_stale_report_rejection(self):
        for phrase in (
            "KingdomIfeoTarget.exe",
            "KingdomIfeoProof.exe",
            "KingdomIfeoProof.txt",
            "refusing stale attempt",
            "NORTH_TOPIC19_RICKON_MEDIUM_INTEGRITY=PASS",
            "NORTH_TOPIC19_RICKON_NONADMIN=PASS",
            "NORTH_TOPIC19_RICKON_IFEO_WRITE=PASS",
            "NORTH_TOPIC19_KALI_SYSTEM_OUTPUT=OBSERVED",
            "NORTH_TOPIC19_IFEO_EXECUTION=SYSTEM",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, self.source)
        self.assertNotIn("SeDebugPrivilege", self.source)
        self.assertNotIn("cmd.exe", self.source)

    def test_token_diagnostic_is_read_only_and_kali_invokable(self):
        audit = (ROOT / "ansible/north-topic19-token-audit.yml").read_text(encoding="utf-8")
        play = yaml.safe_load(audit)
        self.assertEqual(len(play), 1)
        self.assertEqual(play[0]["hosts"], "ws01")
        self.assertIn("ansible.windows.win_whoami", audit)
        self.assertIn("NORTH_TOPIC19_TOKEN_ADMINISTRATORS=", audit)
        self.assertIn("NORTH_TOPIC19_TOKEN_DIAGNOSTIC=PASS", audit)
        self.assertIn("--diagnose-token", self.script)
        self.assertIn("north-topic19-token-audit.yml", self.script)
        for forbidden in ("SetValue(", "Start-ScheduledTask", "Register-ScheduledTask", "Unregister-ScheduledTask", "Remove-Item", "SeDebugPrivilege=enabled", "LsaAddAccountRights"):
            self.assertNotIn(forbidden, audit)
    def test_runner_performs_verification_before_cleanup(self):
        expected = (
            "--exercise",
            "north-topic19-ifeo-kali-proof.yml",
            "NORTH_RICKON_PASSWORD",
            "verify-exploit reset clean apply validate",
            "NORTH_TOPIC19_KALI_EXERCISE=PASS",
        )
        for phrase in expected:
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, self.script)
        self.assertLess(self.script.index("verify-exploit reset clean apply validate"),
                        self.script.index("NORTH_TOPIC19_KALI_EXERCISE=PASS"))


if __name__ == "__main__":
    unittest.main()
