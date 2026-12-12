#!/usr/bin/env python3
"""Read-only NORTH management route gate.

Checks host-side route selection only. A passing result is not proof of
end-to-end isolation, authentication, or guest management reachability.
Does not change routes or open a connection to any guest.
"""
import argparse
import json
import subprocess
import sys

MANAGEMENT_DEVICE = "vmnet99"
MANAGEMENT_SOURCE = "10.4.99.254"
TARGETS = {
    "router": "10.4.99.1",
    "dc01": "10.4.20.10",
    "dc02": "10.4.10.11",
    "srv02": "10.4.10.22",
    "ws01": "10.4.10.31",
}


def approved_host_route(routes):
    if not isinstance(routes, list) or len(routes) != 1:
        return False
    route = routes[0]
    if not isinstance(route, dict):
        return False
    if route.get("type", "unicast") != "unicast":
        return False
    source = route.get("prefsrc") or route.get("src")
    return route.get("dev") == MANAGEMENT_DEVICE and source == MANAGEMENT_SOURCE


def check_target(name):
    try:
        result = subprocess.run(
            ["ip", "-4", "-j", "route", "get", TARGETS[name]],
            capture_output=True, text=True, timeout=5, check=True,
        )
        routes = json.loads(result.stdout)
        return approved_host_route(routes)
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("targets", nargs="*", metavar="TARGET")
    args = parser.parse_args()
    targets = args.targets or list(TARGETS)
    if any(target not in TARGETS for target in targets):
        parser.error("unknown NORTH target")
    all_pass = True
    for target in targets:
        passed = check_target(target)
        print(f"{target}: {'PASS (host route only)' if passed else 'BLOCKED (no approved host management route)'}")
        all_pass = all_pass and passed
    if not all_pass:
        print("BLOCKED: do not start administrative operations through these paths.", file=sys.stderr)
        return 2
    print("Host route checks passed; separate authenticated transport and isolation checks are required.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
