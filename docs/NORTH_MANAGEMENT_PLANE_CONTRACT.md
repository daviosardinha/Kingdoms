# NORTH management-plane contract

## Required behavior

Operator decision, 2026-12-12: all administrative configuration, provisioning and administrative validation must use the dedicated MANAGEMENT network. Student-network traffic is reserved for explicitly selected learner-perspective exercise tests. An administrative operation must fail closed if its approved management transport is unavailable; it must not silently fall back to an exercise interface, temporary NAT, or the physical network.

This document is a design/acceptance contract, not an implemented network change. NORTH scope only; preserve other lab deployments.

## Confirmed current behavior

At reviewed preflight checkpoint:
- `ad/NORTH/providers/vmware/Vagrantfile` (be7adb4733c1416c73ce815150535357e700ceb0): the router alone has vmnet99 attached; Windows guests have their exercise network interfaces.
- `ad/NORTH/providers/vmware/inventory` (f6d7570d88729e3e19d1115dfa648c12d7249afb): current ansible_host values are exercise addresses, not independent administrative endpoints. These variables are also consumed by GOAD domain/DNS provisioning; do not globally substitute management addresses.
- `scripts/check-vmware-networks.sh` (ee1c3ee8798e046c1bea6e8f36a958ec2bf75e03): host interfaces are expected on NORTH and MANAGEMENT; protected segments do not expose host interfaces.
- `scripts/lab-mode.sh` (3cc4c938a3ad0c156e1f257b4311b9b317f0e9cf): exercise transition removes protected-zone provisioning routes, disconnects Windows provisioning NAT and applies deny-by-default forwarding.

Operator route output at 21:39 Lisbon: MANAGEMENT router destination uses vmnet99, child-domain controller destination uses vmnet10, root-domain controller destination selects physical WLAN default gateway. These are routing decisions, not packet captures or evidence of successful connections. A prior direct root-controller WinRM attempt timed out; no remote task ran. Therefore MANAGEMENT currently provides router management but does not establish a permanent independent Windows administrative plane. The current child-domain administration also uses the student-side interface and does not meet the new contract.

## Design constraints

- Separate guest identity/DNS/service addresses from authenticated administrative transport configuration. Evaluate management options before changing topology or connection variables.
- Preserve the exercise network, directory DNS, time hierarchy, host identities, existing policies and per-instance isolation. Administrative endpoints must be inaccessible to learners, including from compromised exercise guests. A host-only virtual network alone is not an authorization boundary.
- Administrative privileges and credentials remain confined to the management plane. Deny by default; no general cross-zone forwarding, no student access to management endpoints, no fallback to the physical network. Explicitly approve any bootstrap or maintenance exception.
- Independent per-instance management identity, routing and authorization; no cross-instance access. Consider concurrent learners and future OpenStack implementation without changing course addressing.
- One-command administrative checks from Kali using the established authorized management workflow; no routine manual guest console steps.
- Keep student-view tests distinct and explicitly selected, with no administrator credentials supplied to the student plane.

## Acceptance matrix

| Check | Expected | Status |
|---|---|---|
| Administrative transport to each NORTH Windows guest and router | Authenticated through approved management plane | Pending implementation |
| Configuration and administrative validation | Management path only, proven by route/interface and transport evidence | Pending |
| Exercise mode and cold restart | Management remains available; student policy unchanged | Pending |
| Management unavailable | Fail closed, bounded error; no student or WLAN fallback | Pending |
| Student isolation | Management endpoints inaccessible from learner context; existing segmentation preserved | Pending |
| Directory infrastructure | DNS registrations, domain membership, time and replication preserved | Pending |
| Parallel lab operation | No changes or cross-instance management access to other labs | Pending |
| Course regression | Existing approved release/administrative evidence reviewed; learner-view tests kept separate | Pending |

## Open decisions

The permanent management transport design, bootstrap workflow and migration approach have not been selected. Do not add a blanket route, broadly allow forwarding, attach unrestricted shared management adapters, or repurpose exercise-mode provisioning credentials merely to resolve the root-controller timeout. Review a narrowly authorized design and its isolation tests before implementation.

The gMSA forest-root verification and any further directory modifications remain blocked on approved administrative access; record this separately from curriculum acceptance in PR #126. No infrastructure, firewall, routes, inventory, guest or Notion modifications are included in this contract.
