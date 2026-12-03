# NORTH Climb the Keep: Topics 14-20 execution outcome gates

Status: **source changes are pending live learner-session validation**. Do not merge this work to `main` based on a passing Ansible configuration marker alone.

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
| 16: Common Startup | Controlled logon autorun in the signing-in user's token; can affect another user if they later log on | Interactive CMD identifies **actual signing-in account**, not automatic SYSTEM | Documentation updated; multi-user outcome pending |
| 17: HKLM Run | Modify machine-wide Run command to execute at logon | Interactive CMD identifies **actual signing-in account**, not automatic SYSTEM; restore original registry value | Documentation updated; live outcome pending |
| 18: AlwaysInstallElevated | Execute a separately reviewed MSI custom action with an elevated token if both HKCU/HKLM policies allow | Genuine elevated custom-action process identity; no marker-only or log-only claim | **Blocked**: reviewed MSI fixture not established |
| 19: SeBackupPrivilege | Use an appropriate backup-aware reader to access a file inaccessible through ordinary reads | Denied ordinary read + successful backup-aware read of a synthetic protected file | **Blocked**: protected sample and reader not qualified; not a SYSTEM-shell technique |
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

Do not assume Topics 16, 17 or 19 grant a SYSTEM token. Their educational value depends on demonstrating their actual Windows privilege boundary, not forcing an unrelated elevation.
