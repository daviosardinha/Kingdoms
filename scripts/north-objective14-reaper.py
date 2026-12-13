#!/usr/bin/env python3
"""NORTH objective 14: fixed-purpose, out-of-band reaper_svc demo.

Uses only the pinned script and the verified existing NORTH WINTERFELL VMX.
No student-network connection, branch checkout, broad provisioning or prompts.
Requires a one-time operator-owned credential file or pre-set environment secret.
VMware Workstation vmrun exposes the guest password in process arguments.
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

FIXTURE_COMMIT = "db63f221c5e36fffdd753a79264909f131200bea"
FIXTURE_PATH = "ad/NORTH/admin/seed-reaper-svc-demo.ps1"
FIXTURE_BLOB = "548539a01127fd6b3b75f6a60053b1543cebbb9e"


class Blocked(Exception):
    pass


def execute(stage, args, timeout=60):
    try:
        p = subprocess.run(args, text=True, capture_output=True,
                           timeout=timeout, check=False)
    except (OSError, subprocess.SubprocessError):
        raise Blocked(stage + ": execution failed or timed out") from None
    if p.returncode:
        # Never reproduce process arguments or guest diagnostics.
        raise Blocked(stage + ": exit code " + str(p.returncode))
    return p.stdout


def verify_owner(root, given):
    provider = given.resolve(strict=True)
    workspace = (root / "workspace").resolve(strict=True)
    if (provider.name != "provider" or provider.parent.parent != workspace
            or not provider.parent.name.endswith("-north-vmware")):
        raise Blocked("Not an owned NORTH provider")
    mode = provider / ".goad-nomad-mode"
    if mode.is_symlink() or mode.read_text().strip() != "exercise":
        raise Blocked("Existing NORTH exercise mode was not verified")
    execute("NORTH ownership", [
        "sudo", "-n", "bash", str(root / "scripts/setup-vmware-networks.sh"),
        "--north", "verify", "--provider-dir", str(provider)], 60)
    state = provider / ".vagrant/machines/GOAD-DC02/vmware_desktop"
    ident = state / "id"
    if ident.is_symlink() or not ident.is_file():
        raise Blocked("Missing registered WINTERFELL identity")
    vmx = Path(ident.read_text().strip())
    if (not vmx.is_absolute() or not vmx.is_file() or vmx.is_symlink()
            or vmx.suffix.lower() != ".vmx"
            or not vmx.resolve().is_relative_to(state.resolve())):
        raise Blocked("Foreign VMX rejected")
    if str(vmx) not in execute("Running VM inventory", [
            "vmrun", "-T", "ws", "list"]).splitlines():
        raise Blocked("WINTERFELL is not running")
    if execute("VMware Tools readiness", [
            "vmrun", "-T", "ws", "checkToolsState", str(vmx)]).strip().lower() != "running":
        raise Blocked("WINTERFELL VMware Tools not running")
    return vmx


def get_password():
    secret = os.environ.get("KINGDOMS_NORTH_VAGRANT_PASSWORD")
    if secret:
        return secret
    path = Path.home() / ".config/kingdoms/north-vagrant-password"
    try:
        attrs = path.lstat()
        if (not stat.S_ISREG(attrs.st_mode) or
                attrs.st_uid != os.getuid() or
                stat.S_IMODE(attrs.st_mode) != 0o600):
            raise Blocked("NORTH lab credential file must be owned by user and mode 0600")
        secret = path.read_text().rstrip("\r\n")
        if not secret:
            raise Blocked("NORTH lab credential file is empty")
        return secret
    except FileNotFoundError:
        raise Blocked("No local NORTH vagrant secret. Store it once in ~/.config/kingdoms/north-vagrant-password with permissions 0600, or set KINGDOMS_NORTH_VAGRANT_PASSWORD") from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider-dir", required=True, type=Path)
    args = parser.parse_args()
    root = Path.cwd().resolve()
    try:
        # Fixed, Git-pinned script. No arbitrary guest commands.
        if execute("Pinned fixture", [
                "git", "rev-parse", FIXTURE_COMMIT + ":" + FIXTURE_PATH]).strip() != FIXTURE_BLOB:
            raise Blocked("Pinned fixture hash mismatch")
        script = execute("Pinned fixture content", [
            "git", "show", FIXTURE_COMMIT + ":" + FIXTURE_PATH])
        vmx = verify_owner(root, args.provider_dir)
        password = get_password()
        auth = ["vmrun", "-T", "ws", "-gu", "vagrant", "-gp", password]
        nonce = uuid.uuid4().hex
        guest_script = r"C:\Windows\Temp\north-o14-reaper-" + nonce + ".ps1"
        guest_report = r"C:\Windows\Temp\north-o14-reaper-" + nonce + ".json"
        cleanup_ok = True
        report = None
        with tempfile.TemporaryDirectory(prefix="north-objective14-reaper-") as work:
            local_script = Path(work) / "fixture.ps1"
            local_report = Path(work) / "report.json"
            local_script.write_text(script, encoding="utf-8")
            try:
                execute("Upload fixed reaper_svc fixture", auth + [
                    "copyFileFromHostToGuest", str(vmx),
                    str(local_script), guest_script])
                # The PowerShell script returns a sanitized JSON report, including
                # a non-mutating BlockedRecycleBin status when retention is impossible.
                expression = (
                    "& '" + guest_script + "' -Apply | "
                    "Set-Content -LiteralPath '" + guest_report + "' -Encoding UTF8"
                )
                execute("Run fixed reaper_svc fixture", auth + [
                    "runProgramInGuest", str(vmx),
                    r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
                    "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                    "-Command", expression
                ], 120)
                execute("Read bounded fixture report", auth + [
                    "copyFileFromGuestToHost", str(vmx),
                    guest_report, str(local_report)])
                report = json.loads(local_report.read_text(encoding="utf-8-sig"))
                if not isinstance(report, dict):
                    raise Blocked("Invalid fixture report")
                if report.get("Status") == "BlockedRecycleBin":
                    raise Blocked(
                        "AD Recycle Bin disabled. No user created. "
                        "A description cannot survive deletion in this configuration. "
                        "The forest-wide feature is irreversible and was NOT enabled."
                    )
                expected = {
                    "Objective": "14",
                    "Sample": "reaper_svc",
                    "ObjectClass": "user",
                    "Description": "Legacy Pass: Reaper123 Vault!",
                    "DescriptionPreserved": True,
                    "RecycleBin": "Enabled",
                    "IsDeleted": True,
                    "LastKnownParent": "CN=Users,DC=north,DC=sevenkingdoms,DC=local",
                    "AccessControl": "Unchanged"
                }
                if (any(report.get(k) != v for k, v in expected.items()) or
                        report.get("IsDeleted") is not True or
                        report.get("DescriptionPreserved") is not True or
                        report.get("Status") not in ("CreatedAndDeleted", "ExistingFixture")):
                    raise Blocked("Unexpected fixture report; no learner acceptance claimed")
            finally:
                for target in (guest_report, guest_script):
                    try:
                        execute("Clean temporary guest file", auth + [
                            "deleteFileInGuest", str(vmx), target])
                    except Blocked:
                        cleanup_ok = False
                auth.clear()
                del password
        if not cleanup_ok:
            raise Blocked("Guest cleanup incomplete; inspect before retrying")
        print(json.dumps(report, indent=2))
        print("PASS: synthetic reaper_svc is deleted and its description is preserved.")
        print("Next: validate with Rickon's LDAP query from Linux.")
        return 0
    except (Blocked, OSError, ValueError, KeyError, EOFError, KeyboardInterrupt) as exc:
        print("BLOCKED: " + (str(exc) if isinstance(exc, Blocked)
                              else type(exc).__name__), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
