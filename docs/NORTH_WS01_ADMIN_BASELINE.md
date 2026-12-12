# NORTH WS01 administrative baseline

## Scope

Read-only workstation inventory for Phase 06 readiness. Existing NORTH provisioning and curriculum are unchanged. This check is not an automated validation of the 47 objectives or of exploitable configurations.

The existing inventory assigns the two domain controllers, member server and workstation to the domain. The certificate service and SQL roles have assignments, while neither LAPS role group has active hosts. Earlier operator output independently reports ordinary directory and SQL services available, 6/6 standard Kali clients, and missing native RSAT capabilities on WS01. Inheriting GOAD roles does not establish that all upstream features are active in NORTH.

## Operator validation

From the checkout on the review branch:

```bash
export ANSIBLE_CONFIG="$PWD/ansible/ansible.cfg"
"$HOME/.goad/.venv/bin/ansible-playbook" -i ad/NORTH/data/inventory -i ad/NORTH/providers/vmware/inventory ansible/north-ws01-admin-baseline.yml --syntax-check
"$HOME/.goad/.venv/bin/ansible-playbook" -i ad/NORTH/data/inventory -i ad/NORTH/providers/vmware/inventory ansible/north-ws01-admin-baseline.yml --limit ws01
```

Record the output and recap. Expect zero changed tasks. The playbook refuses unexpected guest identity. An OBSERVED field means an administrative observation was collected, not that the feature is installed or healthy. UNVERIFIED means a separate authorized evidence source is required.

The operator must separately provide the designated existing reset identifier and actual authorized local Features on Demand media evidence for the observed Windows build, edition and architecture. Optical device metadata does not establish package compatibility. Do not mount, download, install, reboot, create or revert a snapshot, alter network isolation or modify protection settings for this review.

## Remaining acceptance

- Preserve the existing curriculum acceptance and runtime incident records.
- Separate provisioned ordinary infrastructure, administrative feature observations and learner-level evidence.
- The previous successful service and feature inventory does not establish all lesson outcomes.
- The native workstation module installation remains a separate decision.
- No live execution from the GitHub connector. Syntax and runtime checks remain operator tasks.
