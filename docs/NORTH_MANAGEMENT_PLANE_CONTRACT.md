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

## Historical architecture reconciliation (2026-12-12)

The operator explicitly directed preservation of the already developed NORTH architecture and no changes to upstream GOAD or the other KINGDOMS labs. The original project decision established vmnet99 as a non-playable management/control network, with router address .1 and host address .254. The existing `scripts/router-ssh.sh` (ef23498473a5f59ad0f7ef46a1d7a01a9865f0ce) implements direct installed-router management over that network. The original `scripts/provisioning-routes.sh` (96afef4a87bd5a82991c768eb7e700cc8dbc34de) explicitly describes the protected-zone routes as provisioning-only. The accepted fresh-install documentation, `docs/NORTH_ONE_COMMAND_FRESH_INSTALL_ACCEPTANCE.md`, requires temporary Windows NAT to be disconnected and protected-zone host routes absent at exercise acceptance. The lifecycle regression script checks that exercise mode is preserved; historical segmentation validation also checks that temporary management reachability does not persist in exercise mode.

The current main branch and reviewed preflight branch have identical blobs for NORTH's VMware Vagrantfile, VMware inventory, router SSH helper and provisioning routes helper. No branch regression in these four sources was observed. Live route evidence agrees with the existing design. The distinction is between permanent router management and temporary Windows provisioning access, not absence of vmnet99. No evidence yet establishes permanent management-only Windows transport while exercise mode is active.

Preserve the accepted topology and original lifecycle gates. Do not modify shared GOAD roles, addressing, inventory semantics, NAT lifecycle, routes or student policy merely to finish the curriculum. This PR records a clarification and a future acceptance requirement, not authorization for a network redesign. Continue non-mutating curriculum work; directory changes requiring unavailable approved management access remain pending. A verified, authorized Windows administrative workflow meeting the operator's management-only requirement remains an open item. No repeat of known failing DC01 direct WinRM tests or new generic infrastructure tests required by this record.

## First implementation: local fail-closed routing guard

Further source inspection shows the original provisioning-route helper uses vmnet10, not vmnet99, for protected-zone routes. Therefore switching to provisioning mode does not satisfy the operator's new management-only requirement for administrative Windows access. The existing router management SSH path is separate and must be preserved.

Added `scripts/north-management-route-gate.py` and offline unit tests in `tests/test_north_management_route_gate.py`. The guard checks the host route to each NORTH endpoint, accepts only the expected vmnet99 interface and host management source, and exits nonzero for missing, ambiguous, malformed, student-network or physical-network routing. No guest connection or route modification is made. It is not automatically wired into existing lifecycle or provisioning flows; such integration requires a working approved management transport first. Offline test source committed; execution pending. The operator's existing route output already predicts that the current direct Windows inventory does not satisfy this gate, so no additional live run is needed merely to reconfirm that finding.

This guard is a protective component, not a management connectivity implementation. No way to provide strictly separate end-to-end Windows management access was established within the unchanged guest network attachments and existing provisioning paths. Selecting and authorizing the transport design remains necessary. Do not equate a host route pass with authenticated connectivity or isolation. No main, upstream GOAD, other lab, firewall, guest, route or Notion modifications.

## Offline guard acceptance

Reviewer executed all eight unit tests in an isolated local container against exact copies of the committed files. Git blob hashes independently matched the repository: guard 9618210ea1a679363c31756d406fdf767694a13a; tests 9e5d96ee1d20c792cc375e2366dc82644abd69fb. Result: 8 passed, 0 failed. No live network or guest interaction occurred. This validates route-policy logic only, not existing management connectivity or Modules 00–04 runtime regression.

## Remaining architectural decision

The unchanged current attachments and provisioning path do not provide the requested independent, permanent Windows management plane. An additive, separately authenticated NORTH-only management endpoint design is preferable to broadening student-network forwarding. Keep the existing exercise NICs, domain/DNS addresses, isolation policy and lifecycle behavior intact. Any additional administrative interface or transport requires a separately reviewed migration and recovery plan, including isolation from compromised exercise guests and other instances. Do not equate adding a host-only NIC with creating an independent security boundary. Existing Modules 00–04 remain the regression baseline. No live management configuration is authorized by the offline test result. Avoid further direct student-side administrative runs and repeating known unreachable WinRM checks. The curriculum PR remains independent.

## Approved VMware out-of-band exception

The operator approved using VMware out-of-band guest administration instead of requiring Windows operations to traverse vmnet99. Keep vmnet99 router management and all existing NORTH guest networking and lifecycle unchanged. This exception is host-local, not a student-network or NAT fallback. Do not treat it as authorization to expose general remote guest execution to learners or other instances.

Added `scripts/north-kds-oob-readonly.py` as a fixed-purpose administrative validation for KINGSLANDING. It checks the existing NORTH ownership using the established verifier, exercise-mode marker, exact registered running VMX and VMware Tools status. It requires authorized guest authentication and collects only expected identity, time and the count of KDS root-key registrations from the local Configuration partition. The report is written to a unique temporary guest file and removed after retrieval; a cleanup failure is explicitly reported. No root key, AD object, route, firewall, NAT or service configuration changes. There is no arbitrary guest-command parameter.

The Workstation vmrun guest login takes the password as a process argument. The helper prompts locally, does not persist or print credentials, and explicitly warns that local processes with sufficient access can inspect command arguments. Use only a lab-only authorized account on a trusted host; never reuse production credentials. Do not run if this exposure is unacceptable. No automatic guest credential discovery or extraction. Guest Tools and valid credentials are prerequisites.

Run from the existing checkout without changing its branch, using the current verified provider path and fetched PR source. The helper is not integrated into provisioning or lifecycle. Source committed; syntax and live execution have not been independently tested. A successful count does not itself establish forest replication health, authorize KDS initialization, or validate Modules 00–04. No live operations performed by the reviewer.

Reference: VMware Workstation vmrun guest-operation command reference.
