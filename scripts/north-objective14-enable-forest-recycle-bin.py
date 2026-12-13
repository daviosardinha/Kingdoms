#!/usr/bin/env python3
"""NORTH objective 14: forest-root Recycle Bin activation via VMware guest ops.

Uses only the pinned script and the verified existing NORTH KINGSLANDING VMX.
No student-network connection, branch checkout, broad provisioning or prompts.
Uses the existing local NORTH lab configuration for the approved forest-root admin account.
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

FIXTURE_COMMIT = "1e91b85949086665767e4d4e2aa0e3d86e130b93"
FIXTURE_PATH = "ad/NORTH/admin/enable-forest-recycle-bin.ps1"
FIXTURE_BLOB = "2051d8034e23567706a1610342a20069d81b0dc7"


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
    state = provider / ".vagrant/machines/GOAD-DC01/vmware_desktop"
    ident = state / "id"
    if ident.is_symlink() or not ident.is_file():
        raise Blocked("Missing registered KINGSLANDING identity")
    vmx = Path(ident.read_text().strip())
    if (not vmx.is_absolute() or not vmx.is_file() or vmx.is_symlink()
            or vmx.suffix.lower() != ".vmx"
            or not vmx.resolve().is_relative_to(state.resolve())):
        raise Blocked("Foreign VMX rejected")
    if str(vmx) not in execute("Running VM inventory", [
            "vmrun", "-T", "ws", "list"]).splitlines():
        raise Blocked("KINGSLANDING is not running")
    if execute("VMware Tools readiness", [
            "vmrun", "-T", "ws", "checkToolsState", str(vmx)]).strip().lower() != "running":
        raise Blocked("KINGSLANDING VMware Tools not running")
    return vmx


def forest_admin_auth(root):
    # This is the existing lab's declared administrator identity and password.
    # Never print, persist elsewhere or include either value in a report.
    inventory = (root / "ad/NORTH/data/inventory").read_text(encoding="utf-8")
    if not any(line.strip().lower() == "admin_user=administrator"
               for line in inventory.splitlines()):
        raise Blocked("NORTH admin_user schema changed; no guest operation")
    raw = json.loads((root / "ad/NORTH/data/config.json").read_text(encoding="utf-8"))
    domains = raw["lab"]["domains"]
    domain = domains["sevenkingdoms.local"]
    if domain.get("netbios_name") != "SEVENKINGDOMS":
        raise Blocked("Forest root identity mismatch")
    password = domain.get("domain_password")
    if not isinstance(password, str) or not password:
        raise Blocked("No forest-root lab administrator credential configured")
    return ["vmrun", "-T", "ws", "-gu",
            r"SEVENKINGDOMS\administrator", "-gp", password]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider-dir", required=True, type=Path)
    parser.add_argument("--enable", action="store_true", required=True,
                        help="Use the explicitly approved irreversible forest-wide feature")
    args = parser.parse_args()
    root = Path.cwd().resolve()
    try:
        # Fixed, pinned script. No arbitrary guest commands.
        if execute("Pinned forest operation", [
                "git", "rev-parse", FIXTURE_COMMIT + ":" + FIXTURE_PATH]).strip() != FIXTURE_BLOB:
            raise Blocked("Pinned forest operation hash mismatch")
        script = execute("Pinned forest operation", [
            "git", "show", FIXTURE_COMMIT + ":" + FIXTURE_PATH])
        vmx = verify_owner(root, args.provider_dir)
        auth = forest_admin_auth(root)
        nonce = uuid.uuid4().hex
        guest_script = r"C:\Windows\Temp\north-o14-recycle-bin-" + nonce + ".ps1"
        guest_report = r"C:\Windows\Temp\north-o14-recycle-bin-" + nonce + ".json"
        cleanup_ok = True
        report = None
        with tempfile.TemporaryDirectory(prefix="north-objective14-forest-") as work:
            local_script = Path(work) / "fixture.ps1"
            local_report = Path(work) / "report.json"
            local_script.write_text(script, encoding="utf-8")
            try:
                execute("Upload fixed forest operation", auth + [
                    "copyFileFromHostToGuest", str(vmx),
                    str(local_script), guest_script])
                expression = (
                    "& '" + guest_script + "' -Apply | "
                    "Set-Content -LiteralPath '" + guest_report + "' -Encoding UTF8"
                )
                execute("Run forest root Recycle Bin operation", auth + [
                    "runProgramInGuest", str(vmx),
                    r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
                    "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                    "-Command", expression
                ], 120)
                execute("Retrieve forest status", auth + [
                    "copyFileFromGuestToHost", str(vmx),
                    guest_report, str(local_report)])
                report = json.loads(local_report.read_text(encoding="utf-8-sig"))
                if not isinstance(report, dict) or any(
                        report.get(k) != v for k, v in {
                            "Objective": "14",
                            "Feature": "Recycle Bin Feature",
                            "Forest": "sevenkingdoms.local"
                        }.items()):
                    raise Blocked("Unexpected or invalid forest status report")
            finally:
                for target in (guest_report, guest_script):
                    try:
                        execute("Clean temporary guest file", auth + [
                            "deleteFileInGuest", str(vmx), target])
                    except Blocked:
                        cleanup_ok = False
                auth.clear()
        if not cleanup_ok:
            raise Blocked("Guest cleanup incomplete; inspect before retrying")
        status = report.get("Status")
        stage = report.get("Stage")
        if status == "BlockedEnterpriseAdmin":
            raise Blocked(
                "KINGSLANDING authentication succeeded but the current token "
                "is not a forest Enterprise Admin. No change was attempted."
            )
        if status == "Failed":
            allowed = {"GuestIdentity", "ForestIdentity", "FeatureRead",
                       "EnterpriseAdminToken", "EnableFeature", "VerifyFeature"}
            raise Blocked("Forest operation failed at " +
                          (stage if stage in allowed else "UnknownStage"))
        if status not in {"Enabled", "AlreadyEnabled"} or stage != "Complete":
            raise Blocked("Unexpected forest operation result")
        print(json.dumps(report, indent=2))
        print("PASS: Recycle Bin is enabled on forest root. "
              "Wait for AD configuration replication before child-domain demo.")
        return 0
    except (Blocked, OSError, ValueError, KeyError, EOFError, KeyboardInterrupt) as exc:
        print("BLOCKED: " + (str(exc) if isinstance(exc, Blocked)
                              else type(exc).__name__), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
