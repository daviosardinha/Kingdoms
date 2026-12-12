#!/usr/bin/env python3
"""NORTH-only, read-only forest root KDS inventory via local VMware Workstation.

No guest network connection, route changes, directory writes or general-purpose
guest command interface. A temporary report is written and removed in the guest.
The local vmrun CLI requires a guest password in its process arguments.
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
    state = provider / ".vagrant/machines/GOAD-DC01/vmware_desktop"
    ident = state / "id"
    if ident.is_symlink() or not ident.is_file():
        raise Blocked("Missing registered DC01 VMX identity")
    vmx = Path(ident.read_text().strip())
    if (not vmx.is_absolute() or not vmx.is_file() or vmx.is_symlink()
            or vmx.suffix.lower() != ".vmx"
            or not vmx.resolve().is_relative_to(state.resolve())):
        raise Blocked("Foreign or invalid registered DC01 VMX")
    running = run("VMware running inventory", ["vmrun", "-T", "ws", "list"])
    if str(vmx) not in running.splitlines():
        raise Blocked("Registered DC01 is not running")
    tools = run("VMware Tools status", ["vmrun", "-T", "ws", "checkToolsState", str(vmx)])
    if tools.strip().lower() != "running":
        raise Blocked("VMware Tools not reported running on DC01")
    return vmx


def report_script(nonce, guest_path):
    # Fixed administrative query. Never request root-key attributes or values.
    return r"""
$ErrorActionPreference = 'Stop'
$cs = Get-CimInstance Win32_ComputerSystem
if ($env:COMPUTERNAME -ine 'KINGSLANDING' -or
    $cs.Domain -ine 'sevenkingdoms.local' -or
    $cs.DomainRole -notin @(4,5)) { throw 'Unexpected guest identity' }
Import-Module ActiveDirectory
$root = Get-ADRootDSE -Server localhost
if ($root.configurationNamingContext -ine 'CN=Configuration,DC=sevenkingdoms,DC=local') {
    throw 'Unexpected forest configuration partition'
}
$base = 'CN=Master Root Keys,CN=Group Key Distribution Service,CN=Services,' + $root.configurationNamingContext
$count = @(Get-ADObject -Server localhost -SearchBase $base -SearchScope OneLevel -LDAPFilter '(objectClass=msKds-ProvRootKey)' -ErrorAction Stop).Count
@{
    Host = $env:COMPUTERNAME
    Domain = $cs.Domain
    ObservedUtc = [DateTime]::UtcNow.ToString('o')
    LocalConfigurationPartitionKeyCount = $count
    ReportNonce = '__NONCE__'
} | ConvertTo-Json -Compress | Set-Content -LiteralPath '__GUEST_PATH__' -Encoding UTF8
""".replace("__NONCE__", nonce).replace("__GUEST_PATH__", guest_path)


def validate_report(data, nonce):
    if (not isinstance(data, dict) or data.get("ReportNonce") != nonce
            or data.get("Host", "").upper() != "KINGSLANDING"
            or data.get("Domain", "").lower() != "sevenkingdoms.local"
            or type(data.get("LocalConfigurationPartitionKeyCount")) is not int
            or data["LocalConfigurationPartitionKeyCount"] < 0):
        raise Blocked("Invalid or unexpected guest report")
    return {k: data[k] for k in (
        "Host", "Domain", "ObservedUtc", "LocalConfigurationPartitionKeyCount"
    )}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider-dir", required=True, type=Path)
    args = parser.parse_args()
    root = Path.cwd().resolve()
    try:
        vmx = owned_running_vmx(root, args.provider_dir)
        print("PASS: verified existing NORTH owner, running DC01 and VMware Tools.")
        print("Guest authentication uses vmrun. Its password argument may be visible to local processes.")
        print("Use only an authorized lab-only guest account on the trusted Kali host.")
        if input("Type NORTH-KDS-READONLY to continue: ").strip() != "NORTH-KDS-READONLY":
            raise Blocked("Guest operation cancelled")
        user = input("Authorized KINGSLANDING guest username: ").strip()
        password = getpass.getpass("Lab guest password: ")
        if not user or not password:
            raise Blocked("Guest authentication inputs required")
        auth = ["vmrun", "-T", "ws", "-gu", user, "-gp", password]
        nonce = uuid.uuid4().hex
        guest_path = r"C:\Windows\Temp\north-kds-" + nonce + ".json"
        data = None
        cleanup_ok = False
        with tempfile.TemporaryDirectory(prefix="north-kds-") as temp:
            local = Path(temp) / "report.json"
            try:
                run("Authenticated KDS metadata query", auth + [
                    "runProgramInGuest", str(vmx),
                    r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
                    "-NoProfile", "-NonInteractive", "-Command",
                    report_script(nonce, guest_path)
                ], 90)
                run("Retrieve temporary metadata report", auth + [
                    "copyFileFromGuestToHost", str(vmx), guest_path, str(local)
                ])
                data = validate_report(json.loads(local.read_text(encoding="utf-8-sig")), nonce)
            finally:
                try:
                    run("Remove temporary guest report", auth + [
                        "deleteFileInGuest", str(vmx), guest_path
                    ])
                    cleanup_ok = True
                except Blocked:
                    print("WARNING: temporary guest report cleanup not confirmed.", file=sys.stderr)
                auth.clear()
                del password
        if data is None or not cleanup_ok:
            raise Blocked("Report or cleanup incomplete")
        print(json.dumps(data, indent=2))
        print("PASS: authenticated out-of-band metadata check; no directory or network changes.")
        return 0
    except (Blocked, OSError, ValueError, KeyError, EOFError, KeyboardInterrupt) as exc:
        # Do not log subprocess arguments, passwords or guest output.
        print("BLOCKED: " + (str(exc) if isinstance(exc, Blocked) else type(exc).__name__), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
