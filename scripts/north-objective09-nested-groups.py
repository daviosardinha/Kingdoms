#!/usr/bin/env python3
"""NORTH Objective 09: apply two fixed nested groups on the owned WINTERFELL VM.

Operator-side utility only, independent from general NORTH provisioning.
Requires an already running verified NORTH exercise instance, VMware Tools,
and the existing operator-owned 0600 guest credential file.
VMware Workstation vmrun may expose guest credentials in local process args.
The fixture is pinned by both Git commit and exact Git blob identity.
"""

import argparse
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import uuid

FIXTURE_COMMIT = "34cc174796cf50025fdff9cd7e70dc72637fb00a"
FIXTURE_PATH = "ad/NORTH/admin/apply-nested-groups-objective09.ps1"
FIXTURE_BLOB = "20b961c8dcdd7803e50256d9b015748d54ee09c3"


class Blocked(Exception):
    pass


def execute(stage, argv, timeout=60):
    try:
        process = subprocess.run(argv, capture_output=True, text=True,
                                 timeout=timeout, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        raise Blocked(stage + ": launch failed or timed out (" +
                      type(exc).__name__ + ")") from None
    if process.returncode:
        # Never output argv, since vmrun includes the guest password.
        raise Blocked(stage + ": exit code " + str(process.returncode))
    return process.stdout


def owned_winterfell(root, requested):
    provider = requested.resolve(strict=True)
    workspace = (root / "workspace").resolve(strict=True)
    if (provider.name != "provider" or provider.parent.parent != workspace
            or not provider.parent.name.endswith("-north-vmware")):
        raise Blocked("Provider is not an owned NORTH VMware instance")
    marker = provider / ".goad-nomad-mode"
    if marker.is_symlink() or marker.read_text().strip() != "exercise":
        raise Blocked("NORTH exercise mode could not be verified")
    execute("NORTH provider ownership", [
        "sudo", "-n", "bash", str(root / "scripts/setup-vmware-networks.sh"),
        "--north", "verify", "--provider-dir", str(provider)
    ], 60)
    state = provider / ".vagrant/machines/GOAD-DC02/vmware_desktop"
    identity = state / "id"
    if identity.is_symlink() or not identity.is_file():
        raise Blocked("WINTERFELL Vagrant registration is missing")
    vmx = Path(identity.read_text().strip())
    if (not vmx.is_absolute() or not vmx.is_file() or vmx.is_symlink()
            or vmx.suffix.lower() != ".vmx"
            or not vmx.resolve().is_relative_to(state.resolve())):
        raise Blocked("WINTERFELL VMX registration does not match owned instance")
    if str(vmx) not in execute("VMware running guests", [
            "vmrun", "-T", "ws", "list"]).splitlines():
        raise Blocked("WINTERFELL is not running")
    if execute("WINTERFELL VMware Tools", [
            "vmrun", "-T", "ws", "checkToolsState",
            str(vmx)]).strip().lower() != "running":
        raise Blocked("WINTERFELL VMware Tools is not ready")
    return vmx


def guest_password():
    secret = os.environ.get("KINGDOMS_NORTH_VAGRANT_PASSWORD")
    if secret:
        return secret
    path = Path.home() / ".config/kingdoms/north-vagrant-password"
    try:
        data = path.lstat()
        if (not stat.S_ISREG(data.st_mode) or data.st_uid != os.getuid()
                or stat.S_IMODE(data.st_mode) != 0o600):
            raise Blocked("Guest credential file must be owned by user and mode 0600")
        secret = path.read_text().rstrip("\r\n")
        if not secret:
            raise Blocked("NORTH guest credential file is empty")
        return secret
    except FileNotFoundError:
        raise Blocked("Existing NORTH guest credential file is missing") from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider-dir", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if not args.apply:
        print("BLOCKED: --apply is required", file=sys.stderr)
        return 2
    root = Path.cwd().resolve()
    try:
        if execute("Pinned fixture blob", [
                "git", "rev-parse", FIXTURE_COMMIT + ":" + FIXTURE_PATH
                ]).strip() != FIXTURE_BLOB:
            raise Blocked("Pinned Objective 09 fixture hash mismatch")
        fixture = execute("Pinned Objective 09 fixture", [
            "git", "show", FIXTURE_COMMIT + ":" + FIXTURE_PATH])
        vmx = owned_winterfell(root, args.provider_dir)
        password = guest_password()
        auth = ["vmrun", "-T", "ws", "-gu", "vagrant", "-gp", password]
        token = uuid.uuid4().hex
        guest_script = r"C:\Windows\Temp\north-o09-nesting-" + token + ".ps1"
        guest_report = r"C:\Windows\Temp\north-o09-nesting-" + token + ".json"
        cleanup_ok = True
        report = None
        with tempfile.TemporaryDirectory(prefix="north-objective09-nesting-") as directory:
            local_script = Path(directory) / "fixture.ps1"
            local_report = Path(directory) / "result.json"
            local_script.write_text(fixture, encoding="utf-8")
            try:
                execute("Upload fixed Objective 09 fixture", auth + [
                    "copyFileFromHostToGuest", str(vmx),
                    str(local_script), guest_script])
                expression = ("& '" + guest_script + "' -Apply | " +
                              "Set-Content -LiteralPath '" + guest_report +
                              "' -Encoding UTF8")
                execute("Apply fixed Objective 09 nesting", auth + [
                    "runProgramInGuest", str(vmx),
                    r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
                    "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                    "-Command", expression], 120)
                execute("Read bounded Objective 09 report", auth + [
                    "copyFileFromGuestToHost", str(vmx),
                    guest_report, str(local_report)])
                report = json.loads(local_report.read_text(encoding="utf-8-sig"))
                expected = {
                    "Objective": "09",
                    "Status": "NestedGroupsVerified",
                    "Domain": "north.sevenkingdoms.local",
                    "User": "rickon.stark",
                    "DirectGroup": "Stark",
                    "FirstParent": "Winterfell Household",
                    "SecondParent": "North Loyalists",
                    "MemberChainVerified": True,
                    "AccessControl": "Unchanged",
                }
                if (not isinstance(report, dict) or
                        any(report.get(key) != value
                            for key, value in expected.items()) or
                        not isinstance(report.get("Created"), list) or
                        any(name not in ("Winterfell Household", "North Loyalists")
                            for name in report["Created"])):
                    raise Blocked("Unexpected fixture report; no learner PASS claimed")
            finally:
                for target in (guest_report, guest_script):
                    try:
                        execute("Clean Objective 09 guest file", auth + [
                            "deleteFileInGuest", str(vmx), target])
                    except Blocked:
                        cleanup_ok = False
                auth.clear()
                password = None
        if not cleanup_ok:
            raise Blocked("Guest file cleanup incomplete; inspect before retrying")
        print(json.dumps(report, indent=2))
        print("[PASS] NORTH Objective 09 groups and nested links verified on WINTERFELL.")
        print("NEXT: validate inherited membership as Rickon using LDAP.")
        return 0
    except (Blocked, OSError, ValueError, KeyError, EOFError, KeyboardInterrupt) as error:
        print("BLOCKED: " + (str(error) if isinstance(error, Blocked)
                              else type(error).__name__), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
