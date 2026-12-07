"""Static and synthetic-runtime checks for the exact NORTH Climb20 release gate."""
import importlib.util
import inspect
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/validate-north-climb20-release.py"


def load():
    spec = importlib.util.spec_from_file_location("climb20_release", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_exact_course_mapping_is_19_plus_separate_topic20():
    m = load()
    assert len(m.TOPICS) == 19 == len(set(m.TOPICS))
    assert m.TOPICS[0] == "unattend_credentials"
    assert m.TOPICS[-1] == "ifeo_hijacking"
    assert "seimpersonate_privilege" not in m.TOPICS
    assert len(m.T20_AUTO_MARKERS) >= 3
    assert "NORTH_TOPIC20_STATE_SCRIPT=ORIGINAL_TWO_LINE" in m.T20_SCRIPT_MARKERS
    assert "NORTH_TOPIC20_STATE_SHELL_PROOF=False" in m.T20_SCRIPT_MARKERS


def test_default_invocation_is_blocked_without_explicit_opt_in():
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "cd34fb-north-vmware"],
        capture_output=True, text=True, timeout=15, check=False,
    )
    assert result.returncode != 0
    assert "--confirm-reversible-cycle" in result.stderr


def test_lpe_lifecycle_and_ad_checks_are_in_order():
    main = inspect.getsource(load().main)
    ordered = [
        'runtime("before")',
        'foundation("before")',
        'check_topic20("before")',
        'check_lpe("lpe-vulnerable-before", "validate"',
        'check_lpe("lpe-reset", "reset"',
        'check_lpe("lpe-clean", "validate", "clean"',
        'check_lpe("lpe-apply", "apply"',
        'check_lpe("lpe-vulnerable-after", "validate"',
        'check_topic20("after")',
        'foundation("after")',
        'runtime("after")',
    ]
    positions = [main.index(s) for s in ordered]
    assert positions == sorted(positions)
    assert "NORTH_CLIMB20_CONFIG_ACCEPTANCE=" in main
    assert "NORTH_CLIMB20_INTERACTIVE_EXPLOITS=NOT_TESTED" in main


def test_synthetic_stage_requires_success_exit_and_evidence(tmp_path):
    m = load()
    report = []
    cmd = [sys.executable, "-c", "print('NORTH_EXAMPLE=PASS')"]
    result = m.run("synthetic-success", cmd, report, tmp_path, None,
                   ["NORTH_EXAMPLE=PASS"], False)
    assert "NORTH_EXAMPLE=PASS" in result
    assert report[0]["status"] == "PASS"
    assert (tmp_path / "synthetic-success.log").exists()
    try:
        m.run("synthetic-no-marker", cmd, report, tmp_path, None,
              ["NORTH_MISSING=PASS"], False)
    except RuntimeError as err:
        assert "synthetic-no-marker" in str(err)
    else:
        raise AssertionError("Missing evidence marker must fail closed")
    assert report[1]["status"] == "FAIL"


def test_failed_stage_never_claims_interactive_execution():
    source = SCRIPT.read_text()
    assert '"interactive_attacks": "NOT_TESTED"' in source
    assert "NORTH_TOPIC20_AUTONOMOUS_SYSTEM_CMD=PASS" not in source
    assert "NORTH_CLIMB20_CONFIG_AND_REVERSIBILITY=PASS" in source
    assert "NORTH_TOPIC20_AUTO_READY=PASS" in source

class Climb20ReleaseSourceTests(unittest.TestCase):
    def test_manifest(self):
        test_exact_course_mapping_is_19_plus_separate_topic20()

    def test_opt_in_required(self):
        test_default_invocation_is_blocked_without_explicit_opt_in()

    def test_lifecycle_order(self):
        test_lpe_lifecycle_and_ad_checks_are_in_order()

    def test_stage_markers(self):
        test_synthetic_stage_requires_success_exit_and_evidence(self._tempdir())

    def _tempdir(self):
        from tempfile import TemporaryDirectory
        # Keep the temporary directory until the test ends.
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        return Path(self._tmp.name)

    def test_no_interactive_claims(self):
        test_failed_stage_never_claims_interactive_execution()

    def test_receipt_requires_complete_prior_clean_evidence(self):
        import tempfile
        module = load()
        instance = "abcdef-north-vmware"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            prior = root / ("north-climb20-" + instance + "-receipt")
            prior.mkdir()
            wrong_markers = ["WINDOWS_LPE_" + topic.upper() + "=RESET"
                             for topic in module.TOPICS]
            receipt = {
                "instance": instance,
                "status": "FAIL",
                "stages": [
                    {"stage": "lpe-vulnerable-before", "status": "PASS"},
                    {"stage": "lpe-reset", "status": "FAIL", "rc": 0,
                     "log": "lpe-reset.log", "missing": wrong_markers},
                ],
            }
            (prior / "summary.json").write_text(json.dumps(receipt), encoding="utf-8")
            clean = "\n".join("WINDOWS_LPE_" + topic.upper() + "=CLEAN"
                              for topic in module.TOPICS)
            log = prior / "lpe-reset.log"
            log.write_text(clean + "\nPLAY RECAP ws01 ok=10 changed=2 unreachable=0 failed=0\n",
                           encoding="utf-8")
            assert module.validate_reset_receipt(prior, instance, root) == receipt
            # A subset may already emit RESET while all 19 publish CLEAN.
            receipt["stages"][1]["missing"] = wrong_markers[2:]
            (prior / "summary.json").write_text(json.dumps(receipt), encoding="utf-8")
            assert module.validate_reset_receipt(prior, instance, root) == receipt
            # A missing non-RESET marker must never be treated as the known defect.
            receipt["stages"][1]["missing"].append("NORTH_UNEXPECTED=PASS")
            (prior / "summary.json").write_text(json.dumps(receipt), encoding="utf-8")
            with self.assertRaises(RuntimeError):
                module.validate_reset_receipt(prior, instance, root)
            receipt["stages"][1]["missing"] = wrong_markers[2:]
            (prior / "summary.json").write_text(json.dumps(receipt), encoding="utf-8")
            # Refuse resume even after a successful reset if any CLEAN proof is absent.
            log.write_text("unreachable=0 failed=0\n", encoding="utf-8")
            with self.assertRaises(RuntimeError):
                module.validate_reset_receipt(prior, instance, root)
