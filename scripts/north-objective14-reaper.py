#!/usr/bin/env python3
"""Run only the pinned synthetic deleted-user fixture via local VMware Tools.

No network, lifecycle, ACL or learner privilege changes. Authorized directory
administration only. The guest password is passed to the local vmrun process.
"""
import argparse
import getpass
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid


class Blocked(Exception):
    pass


def run(stage, argv, seconds=45):
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=seconds)
    except (OSError, subprocess.SubprocessError):
        raise Blocked(stage + ": execution failed or timed out") from None
    if p.returncode:
        # Never reproduce arguments or guest-tool diagnostics containing secrets.
        raise Blocked(stage + ": exit code " + str(p.returncode))
    return p.stdout


def owned_running_vmx(root, provider):
    provider = provider.resolve(strict=True)
    workspace = (root / "workspace").resolve(strict=True)
    if provider.name != "provider" or provider.parent.parent != workspace:
        raise Blocked("Provider is outside the current NORTH workspace")
    if not provider.parent.name.endswith("-north-vmware"):
        raise Blocked("Expected NORTH instance")
    mode = provider / ".goad-nomad-mode"
    if mode.is_symlink() or mode.read_text().strip() != "exercise":
        raise Blocked("Expected existing exercise-mode instance")
    run("Existing owner verification", [
        "sudo", "-n", "bash", str(root / "scripts/setup-vmware-networks.sh"),
        "--north", "verify", "--provider-dir", str(provider)
    ], 60)
    state = provider / ".vagrant/machines/GOAD-DC02/vmware_desktop"
    ident = state / "id"
    if ident.is_symlink() or not ident.is_file():
        raise Blocked("Missing registered DC02 VMX identity")
    vmx = Path(ident.read_text().strip())
    if (not vmx.is_absolute() or not vmx.is_file() or vmx.is_symlink()
            or vmx.suffix.lower() != ".vmx"
            or not vmx.resolve().is_relative_to(state.resolve())):
        raise Blocked("Foreign or invalid registered DC02 VMX")
    running = run("VMware running inventory", ["vmrun", "-T", "ws", "list"])
    if str(vmx) not in running.splitlines():
        raise Blocked("Registered DC02 is not running")
    tools = run("VMware Tools status", ["vmrun", "-T", "ws", "checkToolsState", str(vmx)])
    if tools.strip().lower() != "running":
        raise Blocked("VMware Tools not reported running on DC02")
    return vmx


FIXTURE_COMMIT = "db63f221c5e36fffdd753a79264909f131200bea"
FIXTURE_PATH = "ad/NORTH/admin/seed-reaper-svc-demo.ps1"
FIXTURE_BLOB = "548539a01127fd6b3b75f6a60053b1543cebbb9e"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider-dir", required=True, type=Path)
    args = parser.parse_args()
    root = Path.cwd().resolve()
    try:
        # The launcher has no arbitrary guest script or command parameter.
        if run("Pinned fixture identity", ["git", "rev-parse",
                FIXTURE_COMMIT + ":" + FIXTURE_PATH]).strip() != FIXTURE_BLOB:
            raise Blocked("Pinned fixture blob mismatch")
        fixture = run("Read pinned fixture", ["git", "show",
                      FIXTURE_COMMIT + ":" + FIXTURE_PATH])
        vmx = owned_running_vmx(root, args.provider_dir)
        print("PASS: existing NORTH owner, running WINTERFELL and VMware Tools.")
        print("This operation creates/deletes only the reserved synthetic disabled account.")
        print("vmrun places the guest password in local process arguments.")
        if input("Type NORTH-14-APPLY to continue: ").strip() != "NORTH-14-APPLY":
            raise Blocked("Cancelled")
        user = input("Authorized WINTERFELL administrative username: ").strip()
        password = getpass.getpass("Lab guest password: ")
        if not user or not password:
            raise Blocked("Guest authentication inputs required")
        auth = ["vmrun", "-T", "ws", "-gu", user, "-gp", password]
        guest_path = r"C:\Windows\Temp\north-objective14-reaper-" + uuid.uuid4().hex + ".json"
        command = (
            "$ErrorActionPreference = 'Stop'; & {\n" + fixture +
            "\n} -Apply | Set-Content -LiteralPath '" + guest_path + "' -Encoding UTF8"
        )
        with tempfile.TemporaryDirectory(prefix="north-objective14-") as temp:
            local = Path(temp) / "report.json"
            cleanup_ok = False
            try:
                run("Synthetic user lifecycle", auth + [
                    "runProgramInGuest", str(vmx),
                    r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
                    "-NoProfile", "-NonInteractive", "-Command", command
                ], 120)
                run("Retrieve report", auth + [
                    "copyFileFromGuestToHost", str(vmx), guest_path, str(local)
                ])
                report = json.loads(local.read_text(encoding="utf-8-sig"))
                if isinstance(report, dict) and report.get("Status") == "BlockedRecycleBin":
                    raise Blocked("AD Recycle Bin is disabled. No user was created. Description retention requires an irreversible forest-wide feature; this script will not enable it.")
                expected = {
                    "Objective": "14", "Sample": "reaper_svc",
                    "ObjectClass": "user", "IsDeleted": True,
                    "LastKnownParent": "CN=Users,DC=north,DC=sevenkingdoms,DC=local",
                    "AccessControl": "Unchanged",
                    "Description": "Legacy Pass: Reaper123 Vault!",
                    "DescriptionPreserved": True,
                    "RecycleBin": "Enabled"
                }
                if (not isinstance(report, dict) or
                        any(report.get(k) != v for k, v in expected.items()) or
                        report.get("IsDeleted") is not True or
                        report.get("Status") not in ("CreatedAndDeleted", "ExistingFixture")):
                    raise Blocked("Unexpected fixture report")
            finally:
                try:
                    run("Remove temporary report", auth + [
                        "deleteFileInGuest", str(vmx), guest_path
                    ])
                    cleanup_ok = True
                except Blocked:
                    print("WARNING: temporary report cleanup not confirmed.", file=sys.stderr)
                auth.clear()
                del password
        if not cleanup_ok:
            raise Blocked("Report cleanup incomplete")
        print(json.dumps({**expected, "Status": report["Status"]}, indent=2))
        print("PASS: reaper_svc is deleted and its fictional description is retained. Rickon LDAP acceptance remains pending.")
        return 0
    except (Blocked, OSError, ValueError, KeyError, EOFError, KeyboardInterrupt) as exc:
        print("BLOCKED: " + (str(exc) if isinstance(exc, Blocked) else type(exc).__name__), file=sys.stderr)
        print("If guest execution started, inspect the fixture before retrying.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
