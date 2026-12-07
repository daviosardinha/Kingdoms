#!/usr/bin/env python3
"""NORTH Climb the Keep: one-shot configuration and reversibility release gate.

Verifies exact 19 LPE fixtures plus separate Topic 20 recovery configuration.
Runs the reversible 19-fixture reset/reapply cycle on an explicit owned instance.
Does not claim interactive attacker execution of each technique.
"""
import argparse
import datetime
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BRANCH = "feature/north-topic20-interactive-system-20261206"
TOPICS = [
    "unattend_credentials",
    "hardcoded_application_credentials",
    "powershell_history_credentials",
    "stored_winlogon_credentials",
    "stored_runas_credentials",
    "weak_service_dacl",
    "weak_service_binary_permissions",
    "unquoted_service_path",
    "writable_program_directory",
    "weak_service_registry_permissions",
    "insecure_service_registry",
    "service_dll_hijacking",
    "path_search_order_hijacking",
    "scheduled_task_binary_permissions",
    "scheduled_task_directory_permissions",
    "writable_startup_folder",
    "registry_run_keys",
    "always_install_elevated",
    "ifeo_hijacking",
]
T20_SCRIPT_MARKERS = [
    "NORTH_TOPIC20_STATE_SCRIPT=ORIGINAL_TWO_LINE",
    "NORTH_TOPIC20_STATE_TRIGGER=ABSENT",
    "NORTH_TOPIC20_STATE_SHELL_PROOF=False",
]
T20_AUTO_MARKERS = [
    "NORTH_TOPIC20_AUTO_READY=PASS",
    "NORTH_TOPIC20_AUTO_TASK_STATE=ENABLED",
    "NORTH_TOPIC20_AUTO_INTERVAL=PT2M",
]
FOOTHOLD_MARKERS = [
    "PHASE04_WS01_NORTH_DOMAIN=PASS",
    "PHASE04_WS01_RICKON_NONADMIN_RDP=PASS",
    "PHASE04_WS01_SECURITY_CONTROLS=PASS",
]
AD_MARKERS = [
    "NORTH_EXERCISE_AD_HEALTH=PASS host=WINTERFELL",
    "NORTH_EXERCISE_AD_HEALTH=PASS host=CASTELBLACK",
    "NORTH_EXERCISE_AD_HEALTH=PASS host=WS01",
]


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def preflight(instance):
    require(re.fullmatch(r"[a-f0-9]{6}-north-vmware", instance), "Invalid NORTH instance ID")
    branch = subprocess.run(["git", "branch", "--show-current"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    require(branch == BRANCH, "Unexpected source branch " + branch)
    provider = ROOT / "workspace" / instance / "provider"
    paths = [
        provider / ".goad-nomad-mode", ROOT / "ad/NORTH/data/inventory",
        ROOT / "workspace" / instance / "inventory", ROOT / "globalsettings.ini",
        ROOT / "workspace" / instance / "instance.json",
    ]
    require(provider.is_dir() and not provider.is_symlink() and provider.resolve() == provider,
            "Missing or noncanonical NORTH provider")
    require(all(p.is_file() and not p.is_symlink() for p in paths), "NORTH metadata/inventory missing or symlinked")
    require(paths[0].read_text().strip() == "exercise", "NORTH must be in exercise mode")
    info = json.loads(paths[-1].read_text())
    require(info.get("id") == instance and info.get("lab") == "NORTH" and
            info.get("provider") == "vmware" and info.get("status") == "installed",
            "Selected instance is not the installed NORTH VMware lab")
    ansible = Path.home() / ".goad/.venv/bin/ansible-playbook"
    require(ansible.is_file() and os.access(ansible, os.X_OK), "Ansible virtualenv not available")
    import yaml
    defaults = yaml.safe_load((ROOT / "ansible/roles/windows_lpe/defaults/main.yml").read_text())
    require(len(TOPICS) == len(set(TOPICS)) == 19, "Unexpected course topic count")
    require(set(TOPICS) == (set(defaults["windows_lpe_catalog"]) - {"seimpersonate_privilege"}),
            "Course-to-role manifest mismatch")
    require(defaults["windows_lpe_candidate_techniques"] == ["ifeo_hijacking"], "IFEO candidate contract changed")
    source = (ROOT / "ansible/ws01-lpe-install.yml").read_text()
    require("windows_lpe_catalog | difference(['seimpersonate_privilege']) | list" in source and
            "windows_lpe_allow_candidate: true" in source and
            "north-topic20-autonomous.yml" in source, "Installed course selection differs")
    return provider, ansible, [
        "-i", str(paths[1]), "-i", str(paths[2]), "-i", str(paths[3])
    ]


def run(stage, command, report, evidence, env, markers=(), ansible=False, timeout=2700):
    print("[RUN]", stage, flush=True)
    logfile = evidence / (stage + ".log")
    with logfile.open("w", encoding="utf-8") as stream:
        try:
            completed = subprocess.run(command, cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT,
                                       timeout=timeout, check=False)
            rc = completed.returncode
        except subprocess.TimeoutExpired:
            rc = 124
            stream.write("\n[FAILED] Command timed out\n")
    output = logfile.read_text(encoding="utf-8", errors="replace")
    missing = [marker for marker in markers if marker not in output]
    if ansible and ("unreachable=0" not in output or "failed=0" not in output):
        missing.append("Ansible recap with zero failures and unreachable hosts")
    status = "PASS" if rc == 0 and not missing else "FAIL"
    report.append({"stage": stage, "status": status, "rc": rc, "log": logfile.name, "missing": missing})
    print("[" + status + "]", stage, flush=True)
    if status != "PASS":
        raise RuntimeError(stage + " failed, check " + str(logfile) +
                           (" | missing " + ", ".join(missing) if missing else ""))
    return output



def validate_reset_receipt(previous, instance, evidence_root):
    """Allow resume only after the exact earlier reset reached successful Ansible clean validation."""
    require(previous is not None, "Resume requires --previous-evidence")
    require(previous.is_dir() and not previous.is_symlink(), "Previous evidence directory is missing or linked")
    require(previous.parent == evidence_root and previous.resolve().parent == evidence_root.resolve(),
            "Previous evidence is not directly inside the protected evidence root")
    require(previous.name.startswith("north-climb20-" + instance + "-"),
            "Previous evidence belongs to another instance")
    summary = previous / "summary.json"
    logfile = previous / "lpe-reset.log"
    require(all(p.is_file() and not p.is_symlink() for p in (summary, logfile)),
            "Previous summary or reset log is unavailable")
    receipt = json.loads(summary.read_text(encoding="utf-8"))
    require(receipt.get("instance") == instance and receipt.get("status") == "FAIL",
            "Previous run is not the expected failed release run")
    stages = receipt.get("stages", [])
    require(any(s.get("stage") == "lpe-vulnerable-before" and s.get("status") == "PASS"
                for s in stages), "Previous vulnerable-state acceptance did not pass")
    reset = [s for s in stages if s.get("stage") == "lpe-reset"]
    require(len(reset) == 1 and reset[0].get("status") == "FAIL" and
            reset[0].get("rc") == 0 and reset[0].get("log") == "lpe-reset.log",
            "Previous reset was not an Ansible-successful marker-only failure")
    expected_wrong_markers = {"WINDOWS_LPE_" + topic.upper() + "=RESET" for topic in TOPICS}
    reported_missing = reset[0].get("missing", [])
    require(isinstance(reported_missing, list) and reported_missing,
            "Previous reset has no missing-marker evidence")
    unexpected_missing = set(reported_missing) - expected_wrong_markers
    require(not unexpected_missing,
            "Previous reset has unexpected failure evidence: " + ", ".join(sorted(unexpected_missing)))
    # Ansible can expose RESET for a subset of tasks. Only the absent RESET markers
    # were the validation bug. The real acceptance contract is rc=0, zero failed/
    # unreachable hosts, and a CLEAN marker for *each* of the 19 owned fixtures.
    require(not any(s.get("stage") in ("lpe-clean", "lpe-apply", "lpe-vulnerable-after")
                    for s in stages), "Previous run continued past reset; refusing ambiguous resume")
    output = logfile.read_text(encoding="utf-8", errors="replace")
    require("unreachable=0" in output and "failed=0" in output,
            "Previous reset lacks a clean Ansible play recap")
    for topic in TOPICS:
        require("WINDOWS_LPE_" + topic.upper() + "=CLEAN" in output,
                "Previous reset did not publish clean-state evidence for " + topic)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instance")
    parser.add_argument("--execute", action="store_true", required=True)
    parser.add_argument("--confirm-transient-right", action="store_true", required=True)
    parser.add_argument("--confirm-reversible-cycle", action="store_true", required=True)
    parser.add_argument("--resume-after-reset", action="store_true")
    parser.add_argument("--previous-evidence", type=Path)
    args = parser.parse_args()
    require(args.resume_after_reset or args.previous_evidence is None,
            "--previous-evidence is only accepted with --resume-after-reset")
    provider, ansible, inventory = preflight(args.instance)
    e_root = Path.home() / "Kingdoms-evidence"
    require(not e_root.is_symlink(), "Evidence root may not be a symlink")
    e_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = provider / ".north-climb20-release.lock"
    require(not lock.is_symlink(), "Release lock may not be a symlink")
    report = []
    evidence = Path(tempfile.mkdtemp(prefix="north-climb20-" + args.instance + "-", dir=e_root))
    os.chmod(evidence, 0o700)
    env = os.environ.copy()
    env["ANSIBLE_CONFIG"] = str(ROOT / "ansible/ansible.cfg")
    env["GOAD_PROVIDER_DIR"] = str(provider)
    env["GOAD_LAB_PROFILE"] = "NORTH"
    base = [str(ansible)] + inventory
    stages = ("none", '{"north_topic20_action":"validate"}', '{"north_t20_interactive_action":"validate"}',
              '{"north_t20_auto_action":"validate"}')
    lpe_vars = {
        "windows_lpe_techniques": TOPICS,
        "windows_lpe_profile": "none",
        "windows_lpe_allow_candidate": True,
    }
    def play(filename, variables):
        return base + [str(ROOT / "ansible" / filename), "-e", variables]
    def lpe(action, state="vulnerable"):
        payload = dict(lpe_vars, windows_lpe_action=action, windows_lpe_validate_state=state)
        return play("windows-lpe.yml", json.dumps(payload))
    def check_lpe(stage, action, state, marker):
        markers = ["WINDOWS_LPE_" + name.upper() + "=" + marker for name in TOPICS]
        run(stage, lpe(action, state), report, evidence, env, markers, True)
    def check_topic20(suffix):
        run("t20-recovery-" + suffix, play("north-topic20-recovery-pilot.yml", stages[1]),
            report, evidence, env, ["NORTH_TOPIC20_SCM_RECOVERY_CONFIG=PASS"], True)
        run("t20-helper-" + suffix, play("north-topic20-interactive-pilot.yml", stages[2]),
            report, evidence, env, ["NORTH_TOPIC20_INTERACTIVE_HELPER_VALID=PASS"], True)
        run("t20-auto-" + suffix, play("north-topic20-autonomous.yml", stages[3]),
            report, evidence, env, T20_AUTO_MARKERS, True)
        run("t20-state-" + suffix, play("north-topic20-failed-arm-readonly.yml", "{}"),
            report, evidence, env, ["NORTH_TOPIC20_STATE_INSPECTION=PASS"] + T20_SCRIPT_MARKERS, True)
    def runtime(suffix):
        run("runtime-" + suffix, ["bash", "./goad.sh", "-t", "validate", "-l", "NORTH",
                                 "-p", "vmware", "-i", args.instance],
            report, evidence, env, ["NORTH_RUNTIME_ACCEPTANCE=PASS"], False)
    def foundation(suffix):
        run("foothold-" + suffix, play("course1-phase04-foothold.yml", "{}"), report,
            evidence, env, FOOTHOLD_MARKERS, True)
        run("ad-" + suffix, play("north-exercise-health-readonly.yml", "{}"), report,
            evidence, env, AD_MARKERS, True)
    rc = 1
    try:
        with lock.open("a+", encoding="utf-8") as handle:
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise RuntimeError("Another Climb20 release run is active") from exc
            print("===== NORTH EXACT 20-TOPIC ACCEPTANCE =====", flush=True)
            print("Instance=" + args.instance + " Evidence=" + str(evidence), flush=True)
            if args.resume_after_reset:
                validate_reset_receipt(args.previous_evidence, args.instance, e_root)
                print("[PASS] Prior reset receipt confirms clean state for all 19 owned fixtures")
                print("[INFO] Resume will validate CLEAN again before reapplying; RESET will NOT rerun")
            else:
                print("Will reset/reapply 19 owned fixtures; stored RunAs temporarily changes/restores SeBatchLogonRight.")
            print("No interactive attacker exploit is performed, and Topic20 is never manually armed/reset.")
            run("source", ["bash", "scripts/verify-test-source.sh"], report, evidence,
                env, ["GOAD KINGDOMS SOURCE GATE: READY"], False)
            run("release-contracts", [sys.executable, "-m", "unittest", "-v",
                                     "tests.test_north_climb20_release_source"],
                report, evidence, env, ["Ran 6 tests"], False)
            run("topic20-source", ["bash", "scripts/check-north-topic20-autonomous-source.sh"],
                report, evidence, env, ["NORTH_TOPIC20_AUTONOMOUS_SOURCE_GATE=PASS"], False)
            runtime("before")
            foundation("before")
            check_topic20("before")
            if not args.resume_after_reset:
                check_lpe("lpe-vulnerable-before", "validate", "vulnerable", "VULNERABLE")
                # Reset and apply tasks do not publish their own operation markers.
                # Their subsequent validate tasks publish CLEAN and VULNERABLE.
                check_lpe("lpe-reset", "reset", "vulnerable", "CLEAN")
            check_lpe("lpe-clean", "validate", "clean", "CLEAN")
            check_lpe("lpe-apply", "apply", "vulnerable", "VULNERABLE")
            check_lpe("lpe-vulnerable-after", "validate", "vulnerable", "VULNERABLE")
            check_topic20("after")
            foundation("after")
            runtime("after")
            print("NORTH_CLIMB20_CONFIG_AND_REVERSIBILITY=PASS")
            rc = 0
    except Exception as exc:
        print("[STOP]", exc, file=sys.stderr, flush=True)
    finally:
        result = {
            "instance": args.instance,
            "status": "PASS" if rc == 0 else "FAIL",
            "commit": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                                     text=True).stdout.strip(),
            "validated_course_topics": 20,
            "lpe_fixture_topics": len(TOPICS),
            "topic20": "SCM / helper / autonomous schedule checked before and after",
            "interactive_attacks": "NOT_TESTED",
            "stages": report,
            "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }
        (evidence / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
        print("NORTH_CLIMB20_CONFIG_ACCEPTANCE=" + result["status"])
        print("NORTH_CLIMB20_INTERACTIVE_EXPLOITS=NOT_TESTED")
        print("EVIDENCE=" + str(evidence))
        if rc:
            print("[STOP] Failed reversible cycle may have left owned fixtures reset. Review evidence before rerunning.")
    return rc


if __name__ == "__main__":
    sys.exit(main())
