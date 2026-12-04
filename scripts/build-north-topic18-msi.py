#!/usr/bin/env python3
"""Build and inspect the NORTH-only AlwaysInstallElevated MSI proof on Kali.

Never installs or runs the embedded executable. WiX source plus the staged,
hash-verified NORTH shell are the only inputs. Requires wixl and msiinfo
from Kali's wixl / msitools packages.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

PRODUCT_CODE = "{7C20A4C1-3B68-4C6D-B6A1-E12FCA0418D1}"
ACTION = "LaunchKingdomMsiProof"
PAYLOAD_FILE_KEY = "KingdomMsiPayloadFile"
ARG = "--kingdoms-msi-proof"
EXPECTED_TYPE = 3090  # Installed EXE file (18) + deferred (1024) + no impersonation (2048)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest().upper()


def run(argv):
    proc = subprocess.run(argv, capture_output=True, text=True, check=False)
    if proc.returncode:
        raise RuntimeError(
            "Command failed: " + argv[0] + " (exit " + str(proc.returncode) + ")\n"
            + (proc.stderr or proc.stdout)[-2400:]
        )
    return proc.stdout


def records(msi, table):
    lines = run(["msiinfo", "export", str(msi), table]).splitlines()
    if len(lines) < 3:
        raise RuntimeError("MSI table is empty or malformed: " + table)
    return list(csv.reader(lines[3:], delimiter="\t"))


def require_row(msi, table, expect):
    data = records(msi, table)
    if not any(len(row) > max(expect) and all(row[index] == value for index, value in expect.items())
               for row in data):
        raise RuntimeError("MSI " + table + " missing expected row: "
                           + str(expect) + " | rows=" + repr(data[:12]))


def verify(msi):
    if not Path(msi).is_file() or Path(msi).stat().st_size < 4096:
        raise RuntimeError("Invalid or missing MSI package")
    require_row(msi, "CustomAction", {0: ACTION, 1: str(EXPECTED_TYPE),
                                       2: PAYLOAD_FILE_KEY, 3: ARG})
    require_row(msi, "File", {0: PAYLOAD_FILE_KEY})
    require_row(msi, "Property", {0: "ALLUSERS", 1: "1"})
    require_row(msi, "Property", {0: "ProductCode", 1: PRODUCT_CODE})
    require_row(msi, "InstallExecuteSequence", {0: ACTION,
                                                 1: "NOT Installed AND NOT REMOVE"})
    require_row(msi, "FeatureComponents", {0: "NorthProofFeature",
                                            1: "NorthProofRegistry"})
    require_row(msi, "Registry", {1: "2", 2: "Software\\Kingdoms\\NorthMsiProof",
                                   3: "Installed"})
    return {
        "action": ACTION, "custom_action_type": EXPECTED_TYPE,
        "deferred": True, "no_impersonate": True,
        "product_code": PRODUCT_CODE, "payload_argument": ARG,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--payload", type=Path, required=True)
    parser.add_argument("--build-manifest", type=Path, required=True)
    parser.add_argument("--wxs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    for executable in ("wixl", "msiinfo"):
        if shutil.which(executable) is None:
            raise RuntimeError("Missing Kali build tool " + executable
                               + " (install the wixl and msitools packages)")
    for file in (args.source, args.payload, args.build_manifest, args.wxs):
        if not file.is_file():
            raise RuntimeError("Required source or staged payload missing: " + str(file))

    source = args.source.read_text(encoding="utf-8-sig")
    manifest = json.loads(args.build_manifest.read_text(encoding="utf-8-sig"))
    if (manifest.get("schema_version") != 2 or
        manifest.get("task_handler") != "kingdomrestoretask" or
        manifest.get("msi_mode") != ARG or
        manifest.get("source_sha256", "").upper() != sha(args.source) or
        manifest.get("binary_sha256", "").upper() != sha(args.payload)):
        raise RuntimeError("Payload differs from verified NORTH shell build manifest")
    if (ARG not in source or
        "WindowsIdentity.GetCurrent().IsSystem" not in source or
        '"WS01"' not in source or "RickonSession()" not in source):
        raise RuntimeError("NORTH shell source does not enforce expected lab scope")
    blob = args.payload.read_bytes()
    if len(blob) < 512 or blob[:2] != b"MZ":
        raise RuntimeError("Embedded payload is not a PE executable")
    wxs = args.wxs.read_text(encoding="utf-8")
    for marker in ('Impersonate="no"', 'Execute="deferred"', 'Return="check"',
                   'FileKey="KingdomMsiPayloadFile"', ARG, "perMachine"):
        if marker not in wxs:
            raise RuntimeError("WiX proof source missing: " + marker)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    # A prior stage might have stopped after building but before copying to WS01.
    # Reuse an identical reviewed artifact, never overwrite a mismatched one.
    if args.output.exists() != args.manifest.exists():
        raise RuntimeError("Partial MSI build: package and manifest must both exist or both be absent")
    if args.output.exists():
        old = json.loads(args.manifest.read_text(encoding="utf-8"))
        inspected = verify(args.output)
        if (old.get("schema_version") != 1 or old.get("target") != "NORTH WS01" or
            old.get("msi_sha256") != sha(args.output) or
            old.get("source_sha256") != sha(args.source) or
            old.get("embedded_payload_sha256") != sha(args.payload) or
            old.get("wxs_sha256") != sha(args.wxs) or
            any(old.get(key) != value for key, value in inspected.items())):
            raise RuntimeError("Cached MSI differs from reviewed source, payload or custom-action manifest")
        print("NORTH_TOPIC18_MSI_BUILD=CACHED_PASS")
        print("NORTH_TOPIC18_CUSTOM_ACTION_TYPE=3090")
        print("NORTH_TOPIC18_MSI_SHA256=" + old["msi_sha256"])
        return
    with tempfile.TemporaryDirectory(prefix="north-msi-", dir=str(args.output.parent)) as tmp:
        staged = Path(tmp) / "KingdomProof.msi"
        run(["wixl", "-a", "X64", "-D",
             "KingdomMsiPayload=" + str(args.payload.resolve()),
             "-o", str(staged), str(args.wxs)])
        verified = verify(staged)
        digest = sha(staged)
        staged.rename(args.output)

    final = {
        "schema_version": 1,
        "target": "NORTH WS01",
        "msi_sha256": digest,
        "source_sha256": sha(args.source),
        "embedded_payload_sha256": sha(args.payload),
        "wxs_sha256": sha(args.wxs),
        **verified,
    }
    args.manifest.write_text(json.dumps(final, indent=2) + "\n", encoding="utf-8")
    print("NORTH_TOPIC18_MSI_BUILD=PASS")
    print("NORTH_TOPIC18_CUSTOM_ACTION_TYPE=3090")
    print("NORTH_TOPIC18_MSI_SHA256=" + digest)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("[FAIL] " + str(exc), file=sys.stderr)
        sys.exit(1)
