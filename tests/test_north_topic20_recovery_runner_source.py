"""Static contract for the opt-in Kali Topic 20 one-shot mechanics pilot."""
from pathlib import Path
import subprocess
import unittest

ROOT=Path(__file__).resolve().parents[1]
SCRIPT=ROOT/"scripts/run-north-topic20-recovery-pilot.sh"


class NorthTopic20RecoveryRunnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text=SCRIPT.read_text(encoding="utf-8")

    def test_syntax_and_refusal_without_explicit_execution(self):
        syntax=subprocess.run(["bash","-n",str(SCRIPT)],capture_output=True,text=True)
        self.assertEqual(syntax.returncode,0,syntax.stderr)
        refusal=subprocess.run(["bash",str(SCRIPT),"--pilot-cycle"],capture_output=True,text=True)
        self.assertNotEqual(refusal.returncode,0)
        self.assertIn("--pilot-cycle --execute",refusal.stderr)

    def test_script_acl_repair_is_opt_in_and_does_not_restart_the_lab(self):
        self.assertIn('--repair-script-acl', self.text)
        self.assertIn('--repair-script-acl --execute', self.text)
        self.assertIn('north_topic20_action', self.text)
        self.assertIn('repair-script-acl', self.text)
        self.assertIn('NORTH_TOPIC20_SCRIPT_ACL_REPAIR=PASS', self.text)
        self.assertIn('NORTH_TOPIC20_RECOVERY_SCRIPT_WRITABLE=PASS', self.text)
        self.assertIn('NORTH_TOPIC20_SCRIPT_ONLY_WRITE_REPAIR=PASS', self.text)
        self.assertLess(self.text.index('run repair-acl'), self.text.index('run verify-repair'))
        self.assertLess(self.text.index('run verify-repair'), self.text.index('run readonly-audit'))
        refuse = subprocess.run(
            ['bash', str(SCRIPT), '--repair-script-acl'], capture_output=True, text=True
        )
        self.assertNotEqual(refuse.returncode, 0)
        self.assertIn('--repair-script-acl --execute', refuse.stderr)

    def test_no_default_profiles_and_no_previous_topic_mutation(self):
        for phrase in ("seimpersonate_privilege","full-lpe","sc.exe failure","Stop-Service"):
            self.assertNotIn(phrase,self.text.split("pilot() {",1)[-1])
        self.assertIn("north-topic20-recovery-pilot.yml",self.text)
        self.assertIn("north-topic20-recovery-readonly-audit.yml",self.text)

    def test_fail_fast_stage_order_and_private_evidence(self):
        stages=["readonly-audit","clean-before","stage-first","validate-first",
                "scm-identity-probe","owned-reset","clean-after",
                "stage-final","validate-final"]
        last=-1
        for stage in stages:
            ix=self.text.index("run "+stage)
            self.assertGreater(ix,last,stage)
            last=ix
        for phrase in (
            "set -Eeuo pipefail","umask 077","flock -n 9","mktemp -d",
            "git diff --quiet","refs/remotes/origin/$BRANCH",
            "NORTH_TOPIC20_PILOT=","LAST_STAGE=",
            "NORTH_TOPIC20_LEARNER_INTERACTIVE_SYSTEM=NOT_YET_VALIDATED",
        ):
            self.assertIn(phrase,self.text)
        self.assertNotIn("rm -rf",self.text)
        self.assertNotIn("reboot",self.text.lower())


if __name__=="__main__":
    unittest.main()
