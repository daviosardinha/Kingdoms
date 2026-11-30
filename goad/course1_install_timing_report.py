"""Read-only NORTH install receipt analysis; no provider or guest calls."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re


INSTANCE = re.compile(r"[a-f0-9]{6}-north-vmware")
ATTEMPT = re.compile(r"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{12}")


def duration(value):
    if (type(value) not in (int, float)
            or not math.isfinite(value) or value < 0):
        raise ValueError("Invalid recorded duration")
    return value


def ranked(rows):
    if not isinstance(rows, list):
        raise ValueError("Invalid phase list")
    result = []
    for row in rows:
        if (not isinstance(row, dict)
                or not isinstance(row.get("label"), str)
                or not isinstance(row.get("outcome"), str)):
            raise ValueError("Invalid recorded phase")
        result.append((duration(row.get("seconds")), row["label"], row["outcome"]))
    return sorted(result, reverse=True)


def read_receipt(path):
    if not path.is_file() or path.is_symlink() or path.stat().st_size > 8 * 1024 * 1024:
        raise ValueError("Receipt absent, linked or too large")
    data = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(data, dict) or data.get("schema_version") != 1
            or not INSTANCE.fullmatch(str(data.get("instance_id")))
            or not ATTEMPT.fullmatch(str(data.get("attempt_id")))
            or path.stem != data.get("attempt_id")
            or type(data.get("partial")) is not bool
            or not isinstance(data.get("status"), str)):
        raise ValueError("Unrecognized NORTH installation receipt")
    return data


def report(data):
    lines = [
        f"Instance: {data['instance_id']} | Attempt: {data['attempt_id']}",
        f"Status: {data['status']} | Partial: {data['partial']}",
        f"Recorded invocation wall time: {duration(data['recorded_elapsed']):.1f}s"
        + (" (lower bound)" if data["partial"] else ""),
    ]
    for field in ("provider_elapsed", "ansible_elapsed"):
        if field in data:
            lines.append(f"{field}: {duration(data[field]):.1f}s")
    ansible = data.get("ansible_phases", [])
    if not isinstance(ansible, list) or not all(isinstance(row, dict) for row in ansible):
        raise ValueError("Invalid Ansible phase list")
    groups = (
        ("Provider observations (may overlap)", data.get("phases", [])),
        ("Ansible top-level stages", [r for r in ansible if r.get("kind") != "playbook_attempt"]),
        ("Nested Ansible attempts (included in parent stages)",
         [r for r in ansible if r.get("kind") == "playbook_attempt"]),
    )
    for title, rows in groups:
        lines.append(title + ":")
        for seconds, label, outcome in ranked(rows)[:10]:
            lines.append(f"  {seconds:8.1f}s  [{outcome}] {label}")
    lines.append("Do not sum nested timings or different attempts. This is not fresh-install proof.")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt_or_directory", type=Path)
    args = parser.parse_args()
    path = args.receipt_or_directory
    try:
        if path.is_symlink():
            raise ValueError("Linked input is not supported")
        paths = sorted(path.glob("*.json")) if path.is_dir() else [path]
        if not paths:
            raise ValueError("No install receipt JSON files found")
        # Validate all inputs before printing an apparently successful report.
        reports = [report(read_receipt(p)) for p in paths]
        print("\n\n".join(reports))
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"[BLOCKED] Timing report: {exc}\n")


if __name__ == "__main__":
    main()
