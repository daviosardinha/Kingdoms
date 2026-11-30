"""Offline regression: the historical release-plan wrapper cannot select apply."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/setup-vmware-networks.sh"


class NorthReleasePlanBoundaryTests(unittest.TestCase):
    def test_plan_rejects_mutation_and_ambiguous_arguments_before_dispatch(self):
        with tempfile.TemporaryDirectory() as temp:
            fake = Path(temp) / "python3"
            fake.write_text("#!/bin/sh\nexit 99\n")
            fake.chmod(0o755)
            env = dict(os.environ, PATH=temp + os.pathsep + os.environ["PATH"])
            for arguments in (
                ["--provider-dir", "/fake/provider", "--apply"],
                ["--apply", "--provider-dir", "/fake/provider"],
                ["--provider-dir", "/fake/provider", "--app"],
                ["--provider-dir", "/fake/provider", "--reviewed-sha256", "a" * 64],
                ["--provider-dir=/fake/provider"],
                ["--provider-dir", "relative/path"],
                ["--provider-dir", "--apply"],
                [],
            ):
                with self.subTest(arguments=arguments):
                    result = subprocess.run(
                        ["bash", str(SCRIPT), "--north", "handoff-release-plan", *arguments],
                        env=env, capture_output=True, text=True, timeout=5,
                    )
                    self.assertEqual(result.returncode, 2)
                    self.assertIn("(read-only)", result.stderr)

    def test_exact_plan_uses_only_read_only_arguments(self):
        with tempfile.TemporaryDirectory() as temp:
            fake = Path(temp) / "python3"
            fake.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n')
            fake.chmod(0o755)
            env = dict(os.environ, PATH=temp + os.pathsep + os.environ["PATH"])
            result = subprocess.run(
                ["bash", str(SCRIPT), "--north", "handoff-release-plan", "--provider-dir", "/fake/provider"],
                env=env, capture_output=True, text=True, timeout=5,
            )
            if os.geteuid() == 0:
                self.assertEqual(result.returncode, 0)
                self.assertEqual(result.stdout.splitlines(),
                                 ["-m", "goad.course1_offline_release", "--provider-dir", "/fake/provider"])
            else:
                self.assertEqual(result.returncode, 1)
                self.assertIn("sudo required", result.stderr)


if __name__ == "__main__":
    unittest.main()
