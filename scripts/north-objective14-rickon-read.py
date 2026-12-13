#!/usr/bin/env python3
"""NORTH objective 14: fixed-purpose, out-of-band Rickon reader permission.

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

FIXTURE_COMMIT = "845da754c2300e7f6dd2c6a1d11c74cc6a8694d7"
FIXTURE_PATH = "ad/NORTH/admin/grant-rickon-deleted-objects-read.ps1"
FIXTURE_BLOB = "b54b81ae358ef8a5cf35010a8b37f4dc1065c922"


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
        if execute("Pinned fixture", [
                "git", "rev-parse", FIXTURE_COMMIT + ":" + FIXTURE_PATH]).strip() != FIXTURE_BLOB:
            raise Blocked("Pinned fixture hash mismatch")
        script = execute("Pinned fixture content", [
            "git", "show", FIXTURE_COMMIT + ":" + FIXTURE_PATH])
        vmx = verify_owner(root, args.provider_dir)
        password = get_password()
        auth = ["vmrun", "-T", "ws", "-gu", "vagrant", "-gp", password]
        nonce = uuid.uuid4().hex
        guest_script = r"C:\Windows\Temp\north-o14-acl-" + nonce + ".ps1"
        guest_report = r"C:\Windows\Temp\north-o14-acl-" + nonce + ".json"
        cleanup_ok = True
        report = None
        with tempfile.TemporaryDirectory(prefix="north-objective14-acl-") as work:
            local_script = Path(work) / "fixture.ps1"
            local_report = Path(work) / "report.json"
            local_script.write_text(script, encoding="utf-8")
            try:
                execute("Upload fixed ACL fixture", auth + [
                    "copyFileFromHostToGuest", str(vmx),
                    str(local_script), guest_script])
                try:
                    execute("Run fixed ACL fixture", auth + [
                    "runProgramInGuest", str(vmx),
                    r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
                    "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                    "-File", guest_script, "-Apply", "-ReportPath", guest_report
                    ], 100)
                except Blocked:
                    # The fixed guest script writes only status and a controlled stage.
                    # Never display raw PowerShell errors or VMware diagnostics.
                    try:
                        execute("Retrieve guest failure stage", auth + [
                            "copyFileFromGuestToHost", str(vmx),
                            guest_report, str(local_report)
                        ])
                        diagnostic = json.loads(local_report.read_text(encoding="utf-8-sig"))
                        allowed = {"GuestIdentity", "DirectoryIdentity",
                                   "ReaderIdentity", "SystemIdentity",
                                   "SyntheticFixture", "ReadExistingAcl",
                                   "GrantReaderAcl", "VerifyReaderAcl",
                                   "OperatorScope", "RegisterTask",
                                   "StartTask", "WaitForResult",
                                   "VerifyReport", "Complete"}
                        stage = diagnostic.get("Stage", "")
                        if (isinstance(stage, str) and stage in allowed
                                and diagnostic.get("Objective") == "14"):
                            print("WINDOWS_STAGE=" + stage + " STATUS=" +
                                  str(diagnostic.get("Status", "Unknown"))[:20], file=sys.stderr)
                        else:
                            print("No trusted Windows stage available.", file=sys.stderr)
                    except (Blocked, OSError, ValueError, UnicodeError):
                        print("No guest diagnostic report; failure may precede script execution.",
                              file=sys.stderr)
                    raise
                execute("Read bounded ACL report", auth + [
                    "copyFileFromGuestToHost", str(vmx),
                    guest_report, str(local_report)])
                report = json.loads(local_report.read_text(encoding="utf-8-sig"))
                expected = {
                    "Objective": "14", "Reader": r"NORTH\rickon.stark",
                    "Fixture": "NK-Deleted-Demo", "Status": "GrantAccepted",
                    "Stage": "Complete", "Rights": "List Contents, Read Property",
                }
                if not isinstance(report, dict) or any(
                        report.get(k) != v for k, v in expected.items()):
                    raise Blocked("Unexpected ACL report")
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
        print("PASS: named Rickon LCRP grant accepted by dsacls; learner LDAP verification pending.")
        print("Next: validate visible deleted objects with Rickon's LDAP query from Linux.")
        return 0
    except (Blocked, OSError, ValueError, KeyError, EOFError, KeyboardInterrupt) as exc:
        print("BLOCKED: " + (str(exc) if isinstance(exc, Blocked)
                              else type(exc).__name__), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
