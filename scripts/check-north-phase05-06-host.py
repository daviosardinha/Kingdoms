#!/usr/bin/env python3
"""Read-only local VMware and source preflight. No guest or directory queries."""

import argparse
import json
import shutil
import subprocess
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instance", default="cd34fb-north-vmware")
    parser.add_argument("--check-owner-with-sudo", action="store_true",
                        help="Allow sudo to read the protected VMware owner record only")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    expected = {"GOAD-ROUTER", "GOAD-DC01", "GOAD-DC02", "GOAD-SRV02", "GOAD-WS01"}
    results = []

    def report(name, state, detail):
        results.append(state)
        print(f"[{state}] {name}: {detail}", flush=True)

    def run(*cmd):
        return subprocess.check_output(cmd, cwd=root, text=True, stderr=subprocess.STDOUT, timeout=30).strip()

    if Path(args.instance).name != args.instance or not args.instance.endswith("-north-vmware"):
        parser.error("Expected a NORTH VMware instance ID")
    instance = root / "workspace" / args.instance
    provider = instance / "provider"
    try:
        actual = Path(run("git", "rev-parse", "--show-toplevel")).resolve()
        head = run("git", "rev-parse", "HEAD")
        dirty = run("git", "status", "--porcelain", "--untracked-files=normal")
        report("source", "PASS" if actual == root and not dirty else "FAIL", f"HEAD={head}; clean={not dirty}")
    except (OSError, subprocess.SubprocessError) as exc:
        report("source", "FAIL", type(exc).__name__)

    try:
        data = json.loads((instance / "instance.json").read_text())
        ok = data.get("id") == args.instance and data.get("lab") == "NORTH" and data.get("provider") == "vmware" and data.get("status") == "installed"
        report("instance", "PASS" if ok else "FAIL", f"id={args.instance}; status={data.get('status')}")
    except (OSError, ValueError, AttributeError) as exc:
        report("instance", "FAIL", type(exc).__name__)

    try:
        owner_path = Path("/etc/vmware/kingdoms-course1-owner.json")
        try:
            raw_owner = owner_path.read_text()
        except PermissionError:
            if not args.check_owner_with_sudo:
                raise
            raw_owner = subprocess.check_output(
                ["sudo", "--", "/usr/bin/cat", "--", str(owner_path)],
                text=True, timeout=120
            )
        owner = json.loads(raw_owner)
        ok = Path(owner["provider"]).resolve() == provider.resolve()
        report("network owner", "PASS" if ok else "FAIL", "matches selected provider" if ok else "owner mismatch")
    except PermissionError:
        report("network owner", "REVIEW", "owner record not readable by current user")
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        report("network owner", "FAIL", type(exc).__name__)

    try:
        output = run("vmrun", "-T", "ws", "list")
        lines = output.splitlines()
        if not lines or not lines[0].startswith("Total running VMs:"):
            raise ValueError("unexpected vmrun output")
        if int(lines[0].split(":")[-1]) != len(lines[1:]):
            raise ValueError("inconsistent vmrun count")
        prefix = (provider / ".vagrant" / "machines").resolve()
        active = []
        for line in lines[1:]:
            path = Path(line).resolve()
            if path.is_relative_to(prefix):
                active.append(path.relative_to(prefix).parts[0])
        ok = len(active) == len(expected) and set(active) == expected
        report("NORTH VMs", "PASS" if ok else "FAIL", f"running={len(active)}/5; missing={','.join(sorted(expected - set(active))) or 'none'}")
        print(f"Other running VMs: {len(lines[1:]) - len(active)} (not inspected)")
    except (OSError, ValueError, IndexError, subprocess.SubprocessError) as exc:
        report("NORTH VMs", "FAIL", type(exc).__name__)

    try:
        free = shutil.disk_usage(root).free / (1024 ** 3)
        print(f"[INFO] Host free space: {free:.1f} GiB")
    except OSError as exc:
        report("host storage", "REVIEW", type(exc).__name__)

    state = "FAIL" if "FAIL" in results else "REVIEW" if "REVIEW" in results else "PASS"
    print(f"NORTH_PHASE05_06_HOST_PREFLIGHT={state}")
    print("SCOPE=HOST_ONLY; TOPIC_LEVEL_VALIDATION=NOT_RUN")
    return {"PASS": 0, "REVIEW": 2, "FAIL": 1}[state]


if __name__ == "__main__":
    raise SystemExit(main())
