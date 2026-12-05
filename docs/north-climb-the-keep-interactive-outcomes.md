# NORTH Climb the Keep: Topics 14-20 execution outcome gates

Status: **Topics 14–15 have learner-reported interactive SYSTEM proof and Topic 18 has independent repeatability evidence. Topic 19 is being replaced with IFEO, not implemented.** Do not merge unvalidated Topic 19 code into `main`.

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
| 19: IFEO Debugger Hijacking | Investigate a narrowly scoped IFEO configuration writable by Rickon and demonstrate a privileged process launch without weakening UAC | Discoverable Registry ACL, original value backup, controlled SYSTEM process proof, restoration, repeatability | **Planned**: no source fixture, no live exploit or rollback qualification |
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

Topics 16 and 17 demonstrate logon persistence rather than privilege escalation. Topic 19 is planned as an IFEO SYSTEM escalation and must pass independent runtime and restoration proof before promotion.

## Topic 19 replacement: IFEO Debugger Hijacking (planned)

The earlier SeRestorePrivilege candidate was retired because the privilege was assigned in local policy but absent from Rickon's freshly created interactive token. Rickon's attempted self-service S4U task registration returned Access denied. This did not provide a convincing, student-accessible LPE chain.

The feature branch no longer includes the abandoned SeRestorePrivilege apply, validate, reset, executable fixture, helper, staging runner or source-only regression test. The old test VM must still be reset explicitly using a checkout pinned to the prior implementation. Source removal alone does not remove machine-side LSA rights or task objects.

IFEO acceptance criteria before implementation or promotion:

1. Configure only a dedicated course-owned executable under a unique registry value. Never change IFEO settings for Windows core processes.
2. Rickon must independently discover an insecure IFEO Registry ACL from a non-admin session, without being handed a value name.
3. Demonstrate Rickon can change the intended value without administrative permission, using a backup of the original Registry state.
4. Trigger the dedicated privileged executable through a mechanism that Rickon can reach without needing newly granted administrator or UAC-bypass rights.
5. Verify the resulting process owner and fresh SYSTEM token independently of the trigger outcome.
6. Restore the original IFEO Registry ACL and value; prove that normal execution is restored.
7. Validate apply, vulnerable, reset, clean, reapply and cross-lab coexistence before moving the technique from Planned to Candidate/Implemented.

The IFEO technique remains excluded from the active Ansible catalog and standard `full-lpe` profile until its implementation exists and has passed source checks.
