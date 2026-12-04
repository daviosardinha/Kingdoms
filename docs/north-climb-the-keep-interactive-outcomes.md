# NORTH Climb the Keep: Topics 14-20 execution outcome gates

Status: **Topics 14 and 15 have learner-reported interactive SYSTEM proof. Topic 19 is newly developed and has not passed the live exploit and lifecycle gates.** Do not merge it to `main` based on static source checks alone.

## Operating contract

- Target only the isolated NORTH WS01 lab and `NORTH\rickon.stark`. Retain the original low-privileged PowerShell token throughout each exercise.
- Prefer a fresh, truly interactive process demonstrating the execution token through `whoami` and `whoami /priv`; do not present `execution-proof.txt` as a replacement for a live shell.
- Distinguish privilege-escalation success, limited-scope code execution, logon persistence and protected-data access. Never claim SYSTEM solely because a task or policy is configured.
- Preserve the original executable bytes, security descriptor, task definition and registry data. Prove restoration before repeating.
- Fail closed on unexpected hostnames, identities, missing files, unvalidated rights or absent prerequisite tooling. Keep all fixes isolated to the feature branch.

## Per-topic scope

| Topic | Realistic exploitation objective | Required evidence | Status |
| --- | --- | --- | --- |
| 14: SYSTEM scheduled task binary | Directly replace task action executable, request task run and launch separate SYSTEM CMD in Rickon's RDP session | Student-side task read + run; executable Modify; new CMD `whoami` shows `nt authority\system`; restore hash + ACL | Source prepared; live test pending |
| 15: SYSTEM scheduled task directory | Delete protected child via directory delete-child rights, replace it and request SYSTEM task run | Confirm protected original ACL and writable parent; new CMD `whoami` shows SYSTEM; restore hash + protected ACL | Source prepared; live test pending |
| 16: Common Startup | Establish logon persistence through a writable common Startup entry | Learner observed fresh logon CMD as `NORTH\rickon.stark`, then removed planted entry | **Persistence demonstrated**; not SYSTEM privilege escalation |
| 17: HKLM Run | Establish logon persistence by hijacking a machine-wide Run value | Learner observed fresh logon CMD as `NORTH\rickon.stark`; original Run value restored | **Persistence demonstrated**; final temporary-file cleanup evidence to confirm |
| 18: AlwaysInstallElevated | Install a reviewed per-machine MSI as non-admin Rickon, triggering deferred/no-impersonation Type 3090 action | Confirmed live on NORTH WS01: Rickon installer exited 0; action executed; independent SYSTEM CMD owner and fresh process verified (repeat run PID 3992); uninstall removed installed EXE and Registry marker; MSI staging cleanup passed | **Validated exploit and repeatability** on NORTH WS01, no changes to main |
| 19: SeRestorePrivilege | Enable Rickon's assigned restore right, use a constrained restore-aware write to overwrite a protected executable used by a SYSTEM task, then verify an interactive SYSTEM CMD | Ordinary write denied; restore write succeeds with protected ACL intact; independent SYSTEM CMD identity; restored bytes and ACL verified | **Candidate**: feature-branch source only; Windows runtime testing and cleanup regression pending |
| 20: SeImpersonatePrivilege | Find an authenticated privileged impersonation token from a deliberate isolated fixture, then prove process identity | Verified token source, acquisition permissions and independent SYSTEM CMD token check | **Blocked**: privileged interaction and token-to-process chain not qualified |

## Scheduled-task implementation

Reuses the existing `ansible/roles/settings/north_kingdom_shell/files/KingdomShell.cs` launcher, adding two task-executable name cases. The binary checks for `WS01`, execution as SYSTEM and an active `NORTH\rickon.stark` session. It does not open a network listener or attempt remote callbacks.

The task provisioning roles now set and validate a narrow **file generic read + execute** ACE (mask `0x001200A9`) for Rickon. They do **not** give him permission to modify a task definition. This task-execute right is a separate configuration condition from the intentionally weak task executable or task directory.

The opt-in staging playbook is `ansible/north-kingdom-shell-pilot.yml`. It compiles the updated launcher on NORTH WS01. Do not reapply the vulnerable scenario when only task rights need repair: use validate plus the respective explicit repair flag, and independently exercise `schtasks /run` under Rickon.

## Required acceptance sequence

1. Confirm the Git source revision and Ansible syntax.
2. Stage and verify the updated interactive launcher without executing it.
3. Validate Topic 14 and Topic 15 with their explicit task-rights repair flag, without resetting files.
4. As Rickon, read task definition and run the task after backing up and replacing its executable.
5. Check fresh SYSTEM CMD in Rickon's interactive desktop, `whoami`, `whoami /priv` and its provenance.
6. Close the SYSTEM CMD; restore original bytes and compare SHA256 and ACL; rerun the exercise to prove repeatability.
7. Only then mark the topic complete or promote source toward `main`.

Topics 16 and 17 demonstrate logon persistence rather than privilege escalation. Topic 19 is designed as a real SYSTEM escalation and must pass independent runtime and restoration proof before promotion.

## Topic 19 release gate: SeRestorePrivilege

The old SeBackupPrivilege implementation is retained only for an explicitly authorized retirement of an existing instance. The active technique catalog uses `serestore_privilege` in its place. While unqualified, it is listed as a candidate and intentionally excluded from the normal `full-lpe` profile.

Relevant source paths:
- `ansible/roles/windows_lpe/tasks/techniques/serestore_privilege.yml` controls the reversible LSA user right
- `ansible/roles/windows_lpe/tasks/techniques/serestore_fixture.yml` provisions a protected executable, a benign SYSTEM scheduled task and a narrow Rickon task-execute ACE
- `ansible/roles/windows_lpe/files/KingdomRestoreWrite.cs` has only two fixed-mode operations on the topic's exact executable path
- `ansible/roles/settings/north_kingdom_shell/files/KingdomShell.cs` recognizes `KingdomRestoreTask.exe` as a SYSTEM-launched shell scenario
- `ansible/north-topic19-retire-sebackup.yml` removes the old privilege only when the operator explicitly opts in and its original marker exists
- `tests/test_north_serestore_source.py` checks the source contract without executing a payload

### Source-only gate from Kali

`python3 -m unittest discover -s tests -p 'test_north_serestore_source.py'`

`ansible-playbook ansible/windows-lpe.yml --syntax-check`

`ansible-playbook ansible/north-kingdom-shell-pilot.yml --syntax-check`

`ansible-playbook ansible/north-topic19-retire-sebackup.yml --syntax-check`

### Exact candidate operations

All Windows actions must use the existing combined NORTH inventories and `ANSIBLE_CONFIG`. Keep the flag `windows_lpe_allow_candidate=true` and select exactly `serestore_privilege`. Never use a default full-lpe apply for this unqualified scenario.

- Apply: `windows_lpe_action=apply`
- Validate vulnerable state: `windows_lpe_action=validate`, `windows_lpe_validate_state=vulnerable`
- Reset after original file restoration: `windows_lpe_action=reset`
- Validate clean state: `windows_lpe_action=validate`, `windows_lpe_validate_state=clean`
- Reapply for repeatability: `windows_lpe_action=apply` after verifying no name or file collisions

The existing NORTH shell staging pilot must compile the updated `KingdomShell.cs` before learner exploitation. Topic 19's role compiles only the constrained writer and never executes it.

### Mandatory live learner acceptance

1. Confirm Rickon's new logon token contains SeRestorePrivilege, and the task and protected file are correctly scoped to NORTH WS01.
2. Prove a normal Copy-Item to the protected executable is denied, while the parent directory and file retain protected read-only ACLs for ordinary users.
3. Preserve a matching recovery copy; run the constrained writer with `--apply` and verify the resulting hash.
4. Trigger the dedicated SYSTEM task under Rickon's rights and observe a *new* interactive CMD that reports `nt authority\system`.
5. Close the SYSTEM CMD; invoke `--restore`, compare SHA256 and original ACL, and remove only the temporary recovery copy.
6. Reset and validate clean, then reapply and validate vulnerable from a new or clean state. Observe the actual results before promoting the technique to implemented.
