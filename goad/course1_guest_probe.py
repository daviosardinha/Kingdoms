"""NORTH installed guest probes bound to the exact registered VMware VMX.

No network authentication, forwarding changes, NIC changes or power operations.
Reuse the lab's existing Vagrant guest account; never log the command argv.
"""
from __future__ import annotations

import argparse
import base64
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

from goad.course1_direct_winrm import EXPECTED, owned_guest

HOSTNAMES = {
    "GOAD-DC01": "KINGSLANDING",
    "GOAD-DC02": "WINTERFELL",
    "GOAD-SRV02": "CASTELBLACK",
    "GOAD-WS01": "WS01",
}
PS = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
EXIT_MARKER = "KINGDOMS_GUEST_OPS_EXIT="


class ProbeError(RuntimeError):
    pass


def _quote_ps(value):
    return "'" + value.replace("'", "''") + "'"


def _encode(script):
    return base64.b64encode(script.encode("utf-16le")).decode("ascii")


def _guest_path(value):
    path = value.strip()
    if not re.fullmatch(r"[A-Za-z]:\\[^\r\n\x00]+", path):
        raise ProbeError("VMware did not return a Windows temporary path")
    return path


def _command(argv, timeout):
    if timeout <= 0:
        raise ProbeError("Guest readiness deadline expired")
    try:
        return subprocess.run(argv, capture_output=True, text=True,
                              errors="replace", timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        # TimeoutExpired includes the command (and credentials) in its string.
        raise ProbeError("VMware guest operation unavailable: " + type(exc).__name__) from None


def _identity_prefix(machine, guest, values, isolated):
    nat_mac = values.get("ethernet0.generatedaddress", "").replace(":", "").upper()
    if not re.fullmatch(r"[0-9A-F]{12}", nat_mac):
        raise ProbeError("Owned guest NAT MAC unavailable")
    lab_mac = EXPECTED[machine].replace(":", "").upper()
    if nat_mac == lab_mac:
        raise ProbeError("Owned guest NIC identities overlap")
    expected = HOSTNAMES[machine]
    ip = guest["address"]
    return f"""
$ErrorActionPreference = 'Stop'
if ($env:COMPUTERNAME -ine '{expected}') {{ throw 'Unexpected guest hostname' }}
$lab = @(Get-NetAdapter | Where-Object {{ ($_.MacAddress -replace '[:-]','').ToUpperInvariant() -eq '{lab_mac}' }})
$nat = @(Get-NetAdapter | Where-Object {{ ($_.MacAddress -replace '[:-]','').ToUpperInvariant() -eq '{nat_mac}' }})
if ($lab.Count -ne 1 -or $nat.Count -ne 1 -or $lab[0].Status -ne 'Up') {{ throw 'Guest NIC identity mismatch' }}
$ip = @(Get-NetIPAddress -InterfaceIndex $lab[0].ifIndex -AddressFamily IPv4 -ErrorAction Stop | Where-Object {{ $_.IPAddress -eq '{ip}' -and $_.PrefixLength -eq 24 }})
if ($ip.Count -ne 1) {{ throw 'Guest exercise address mismatch' }}
if ((Get-Service VMTools -ErrorAction Stop).Status -ne 'Running') {{ throw 'VMware Tools not ready' }}
""" + (
        "\nif ($nat[0].Status -ne 'Disconnected') { throw 'Runtime NAT isolation not proven' }\n"
        if isolated else "\n"
    )


def capture(provider, machine, script, timeout, *, isolated=False):
    """Return (PowerShell status, output) only from an exact owned running VM."""
    deadline = time.monotonic() + timeout
    vmx, guest, values = owned_guest(provider, machine)
    if isolated and values.get("ethernet0.startconnected") != "false":
        raise ProbeError("Persistent NAT isolation not proven")
    prefix = _identity_prefix(machine, guest, values, isolated)
    # Same disposable lab credentials as course1_direct_winrm, not host secrets.
    auth = ["vmrun", "-T", "ws", "-gu", "vagrant", "-gp", "vagrant"]
    paths = []

    def op(name, *args):
        remaining = deadline - time.monotonic()
        # The existing one-shot NT5DS repair may legitimately run for 60s.
        limit = remaining if name == "runProgramInGuest" else min(15, remaining)
        return _command(auth + [name, str(vmx), *map(str, args)], limit)

    def checked(name, *args):
        result = op(name, *args)
        if result.returncode:
            raise ProbeError("VMware guest operation failed: " + name)
        return result.stdout

    try:
        with tempfile.TemporaryDirectory(prefix="north-guest-probe-") as directory:
            source = Path(directory) / "probe.ps1"
            report = Path(directory) / "result.txt"
            # UTF-8 BOM is necessary for Windows PowerShell 5.1 script input.
            source.write_text(prefix + "\n" + script, encoding="utf-8-sig")
            script_path = _guest_path(checked("createTempfileInGuest"))
            paths.append(script_path)
            report_path = _guest_path(checked("createTempfileInGuest"))
            if report_path == script_path:
                raise ProbeError("VMware returned duplicate temporary paths")
            paths.append(report_path)
            checked("copyFileFromHostToGuest", source, script_path)
            # Launch a separate PowerShell so probe-level exit statements cannot
            # suppress the wrapper's exit-status marker or output collection.
            child = "& ([scriptblock]::Create([IO.File]::ReadAllText(" + _quote_ps(script_path) + ")))"
            wrapper = (
                "$ErrorActionPreference = 'Continue'\n"
                + "& " + _quote_ps(PS)
                + " -NoProfile -NonInteractive -EncodedCommand " + _encode(child)
                + " *>&1 | Out-File -LiteralPath " + _quote_ps(report_path)
                + " -Encoding UTF8 -Width 4096\n"
                + "$rc = $LASTEXITCODE\n"
                + "Add-Content -LiteralPath " + _quote_ps(report_path)
                + " -Value ('" + EXIT_MARKER + "' + $rc) -Encoding UTF8\n"
                + "exit 0\n"
            )
            # Re-attest exact registration immediately before executing.
            if owned_guest(provider, machine)[0] != vmx:
                raise ProbeError("Owned guest registration changed")
            checked("runProgramInGuest", PS, "-NoProfile", "-NonInteractive",
                    "-EncodedCommand", _encode(wrapper))
            checked("copyFileFromGuestToHost", report_path, report)
            output = report.read_text(encoding="utf-8-sig", errors="replace")
            lines = output.splitlines()
            if not lines or not re.fullmatch(EXIT_MARKER + r"\d+", lines[-1]):
                raise ProbeError("Guest readiness result lacks exit-status marker")
            if isolated:
                _, _, after = owned_guest(provider, machine)
                if after.get("ethernet0.startconnected") != "false":
                    raise ProbeError("Persistent NAT isolation changed during probe")
            return int(lines[-1].split("=", 1)[1]), "\n".join(lines[:-1])
    finally:
        # Only our exact per-probe temporary files, never guest configuration.
        for path in reversed(paths):
            try:
                result = _command(auth + ["deleteFileInGuest", str(vmx), path], 5)
                if result.returncode:
                    print("NORTH: temporary guest probe file cleanup incomplete", file=sys.stderr)
            except ProbeError:
                print("NORTH: temporary guest probe file cleanup incomplete", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", required=True)
    parser.add_argument("--machine", choices=tuple(HOSTNAMES), required=True)
    parser.add_argument("--timeout", type=int, required=True)
    parser.add_argument("--isolated", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.timeout <= 120:
        parser.error("timeout must be between 1 and 120 seconds")
    try:
        status, output = capture(Path(os.path.abspath(args.provider)), args.machine,
                                 sys.stdin.read(), args.timeout, isolated=args.isolated)
    except Exception as exc:
        # Never print arbitrary exception strings that may contain credentials.
        detail = str(exc) if isinstance(exc, ProbeError) else type(exc).__name__
        print("NORTH guest probe blocked: " + detail, file=sys.stderr)
        return 1
    print(output)
    return 0 if status == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
