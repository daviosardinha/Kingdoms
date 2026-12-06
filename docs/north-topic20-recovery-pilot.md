# NORTH Topic 20 pilot: Service Recovery Command Hijacking

**Status (2026-12-06): Initial SCM recovery mechanics passed on real NORTH WS01. Independent learner-controlled recovery execution and interactive SYSTEM CMD are still unverified.**

The previous Topic 20, `SeImpersonatePrivilege`, is left untouched in the
current 20-technique catalog and default installation profiles until this
alternative passes live acceptance. Do not silently remove its account-right
assignment, state marker, or current training settings.

## Why this differs from Topic 06

The attack must be about a **trusted recovery command** rather than about
reconfiguring a service.

| Boundary | Topic 06: Weak service DACL | Proposed Topic 20: Recovery command |
| --- | --- | --- |
| Learner-controlled object | Service configuration through `SERVICE_CHANGE_CONFIG` | One separately owned maintenance script called by an existing recovery action |
| Service DACL | Intentionally allows Rickon to change configuration and start/stop | No learner `SERVICE_CHANGE_CONFIG`, `SERVICE_START`, `SERVICE_STOP`, WRITE_DAC or WRITE_OWNER |
| Privileged execution | Learner changes the configured service command | SCM runs a preconfigured `SC_ACTION_RUN_COMMAND` only after a genuine service failure |
| What Rickon modifies | SCM settings | Contents of the one narrowly writable recovery script |
| What must stay protected | Main service binary | Main service binary, service configuration, recovery settings, scheduler and recovery launcher |
| Learner-driven service restart | Possible under Topic 06 permissions | Not permitted; use a separate independently scheduled, protected failure trigger |

**Do not** grant `SERVICE_CHANGE_CONFIG` to Users or let Rickon run
`sc failure` or `sc config`. Doing so would be Topic 06 again.

This candidate also differs from Topic 07: the executable registered as the
service binary stays read-only. The weak object is used only after a failure,
not during normal service startup. It differs from Topic 11: Rickon cannot
change a Registry setting that selects an arbitrary helper executable. The
recovery command is fixed by an administrator. A dedicated recovery script is
the only intentionally writable file.

## Independent candidate design (not installed)

- Target only `WS01` joined to `north.sevenkingdoms.local`.
- Service: `KingdomMetricsSvc`, dedicated LocalSystem service with a protected,
  quoted binary path under `C:\ProgramData\KingdomMetrics\Bin`.
- Recovery setting: one configured `SC_ACTION_RUN_COMMAND` referencing a
  fixed maintenance script at
  `C:\ProgramData\KingdomMetrics\Tasks\maint.cmd`.
- File permission: only `maint.cmd` grants BUILTIN\Users Read/Execute plus WriteData and AppendData. Parent
  directories and protected binaries cannot be modified by the learner.
- Failure trigger: independently registered and protected, named
  `Workstation Metrics Refresh`. Its action/timing must be tested on the
  actual pinned Windows 10 guest; Rickon must have no task-run or task-change
  permissions.
- Proof: the changed recovery script invokes a dedicated, local, constrained
  launcher that opens a new actual interactive SYSTEM CMD inside Rickon's
  active RDP desktop, using separately reviewed and session-scoped code.
  Do not reuse the Topic 19 IFEO helper or depend on any other LPE fixture.
- The initial script has no exploit payload. The learner finds the recovery
  program using `sc.exe qfailure`, reads the file ACL using `icacls`,
  modifies only their permitted script, and waits for the real service failure.
- The service should never crash any Windows-native or NORTH-critical service;
  repeated failure frequency, startup conditions, and telemetry need separate
  controlled qualification. No reboot of NORTH or global protection changes.
- No sockets, reverse shells, arbitrary network listeners or guest-wide policy
  changes. An interactive local CMD is the only requested final outcome.

Microsoft documentation:
- https://learn.microsoft.com/en-us/windows/win32/services/service-security-and-access-rights
- https://learn.microsoft.com/en-us/windows/win32/api/winsvc/ns-winsvc-service_failure_actionsa
- https://learn.microsoft.com/en-us/windows/win32/api/winsvc/ns-winsvc-sc_action
- https://learn.microsoft.com/en-us/windows/win32/api/winsvc/nf-winsvc-changeserviceconfig2w

## Immediate feasibility gate: read-only audit

Before implementing or installing the new service, inspect the exact
workstation and rule out names or paths that already belong to another
program. The audit also confirms that Topic 06's service still has
`SERVICE_CHANGE_CONFIG`, so the new exercise can be tested independently.

From an origin-synced Kali checkout of this pilot branch:

~~~bash
cd "$HOME/kingdoms-topic20-recovery-pilot"
bash scripts/check-north-topic20-recovery.sh --check
bash scripts/check-north-topic20-recovery.sh --audit
~~~

`--check` is source-only. `--audit` is a read-only Ansible action on WS01.
Neither stages files, changes services, creates a scheduled task, or alters
accounts. The read-only runner offers no --apply action. A separate opt-in SCM mechanics pilot has already passed its first runtime identity and lifecycle tests.

Expected markers on a clean NORTH WS01 are:

~~~text
NORTH_TOPIC20_TOPIC06_CHANGE_CONFIG=OBSERVED
NORTH_TOPIC20_TARGET=PASS
NORTH_TOPIC20_NEW_FIXTURE_ABSENT=PASS
NORTH_TOPIC20_PREREQUISITES=PASS
~~~

Any collision or mismatch stops the pilot without changing the workstation.

## Runtime acceptance before promotion

- [ ] Read-only audit PASS on real NORTH WS01 and commit-pinned source.
- [ ] New fixture installer source reviewed and tested in disposable snapshot.
- [ ] Rickon's real Medium-integrity RDP token verified.
- [ ] Service configuration, service binary and task are not learner-writable.
- [ ] Only the isolated maintenance script is writable by Rickon's user group.
- [ ] `sc qfailure` proves genuine recovery action; failure occurs independently
      without Rickon obtaining `SERVICE_START`, STOP or CHANGE_CONFIG.
- [ ] Confirm real SYSTEM token and interactive command input/output inside the
      new CMD; validate process/session independently from Kali.
- [ ] Reset, clean validation and reapply succeed without leaving the
      independent trigger running or changing unrelated service settings.
- [ ] All other 19 scenarios, WS01 controls and NORTH AD health remain intact.
- [ ] Only then replace Topic 20's source and student Notion lesson.

## Separate opt-in mechanics pilot added after feasibility preflight

The read-only collision audit was confirmed green by the operator on NORTH WS01.
An isolated (non-catalog) service-recovery mechanics pilot is now implemented in
`ansible/north-topic20-recovery-pilot.yml`.

It creates only `KingdomMetricsSvc` and its own directory. The dedicated
service intentionally exits unexpectedly when started, allowing the Service
Control Manager to invoke a fixed `SC_ACTION_RUN_COMMAND` configuration.
The only file intentionally writable by BUILTIN\\Users is `Tasks\\maint.cmd`.
The first read-only behavior proof uses `whoami` output saved in the protected
`Evidence` directory. This is **SCM identity proof only**, not a learner
exploit or interactive SYSTEM shell.

The autonomous trigger task is **not provisioned yet**. First qualify
the SCM failure action, script ACL, identity, rollback, and reapplication on
real WS01. Do not claim independent periodic execution from the first pilot.

After taking a disposable WS01 recovery snapshot, run the explicitly gated
one-shot pilot from the checked-out branch:

~~~bash
cd "$HOME/kingdoms-topic20-recovery-pilot"
git pull --ff-only origin feature/north-topic20-service-recovery-pilot-20261206
bash scripts/run-north-topic20-recovery-pilot.sh --pilot-cycle --execute
~~~

This command stages, validates, performs one administrator-initiated service
failure, checks actual SYSTEM execution of the fixed recovery script, then
reset/clean/reapply/validates the isolated candidate. It **leaves the candidate
installed** if successful and retains private run logs under
`~/Kingdoms-evidence/north-t20-recovery-*/`. If it fails, do not rerun
blindly: inspect the failed stage log and maintain current guest state.

This pilot never selects `full-lpe`, changes `SeImpersonatePrivilege`, or
modifies Topic 06's service. Full learner exploitation, scheduled independent
trigger, interactive SYSTEM CMD, isolation tests for all other techniques, and
Notion editing remain separate gates.

**No full-lpe integration, default profile inclusion or release claims until all
runtime gates are proven.**


## Bounded independent trigger: next runtime gate (not yet executed)

This phase uses one fixed, non-interactive marker, not a SYSTEM console. The
existing SCM recovery script runs as SYSTEM, but the missing test is whether
a real Medium-integrity Rickon desktop can influence its contents. A protected,
one-time SYSTEM maintenance task starts the dedicated service two minutes
after operator arming; the service terminates itself and SCM executes the
fixed recovery command. Rickon is allowed to inspect but not run or modify
that task.

From Rickon's existing non-elevated RDP PowerShell, confirm the token's Medium
Mandatory Level, then append exactly one bounded line to the existing script.
Capture the token and the three-line script in the RDP screenshot:

    whoami /groups
    Add-Content -LiteralPath 'C:\ProgramData\KingdomMetrics\Tasks\maint.cmd' -Value 'echo NORTH_TOPIC20_RICKON_CONTROLLED > C:\ProgramData\KingdomMetrics\Evidence\learner-attestation.txt'
    Get-Content 'C:\ProgramData\KingdomMetrics\Tasks\maint.cmd'

The script must contain only the original @echo off, whoami.exe baseline, and
the appended echo line. Do not edit the recovery configuration or service.

Then execute this once from the clean, origin-synced Kali checkout:

    cd "$HOME/kingdoms-topic20-recovery-pilot"
    git pull --ff-only origin feature/north-topic20-service-recovery-pilot-20261206
    bash scripts/check-north-topic20-learner-cycle.sh --execute

The runner verifies the exact bounded script; arms the one-time scheduled
trigger; checks its independent LastRunTime; checks both the SCM SYSTEM
identity and the protected marker; then removes only the owned task,
restores the original script, resets/cleans/reapplies the isolated candidate,
and validates all 19 existing NORTH configurations, Topic19, WS01 security
and NORTH AD health. It preserves failure-state evidence instead of blindly
retrying or deleting unexpected files.

Expected success: NORTH_TOPIC20_BOUNDED_INDEPENDENT_RECOVERY=PASS.
The runner also prints NORTH_TOPIC20_INTERACTIVE_SYSTEM_CMD=NOT_YET_PROVEN.
That distinction is intentional: a successful fixed marker is not a real,
interactive SYSTEM CMD. A separate Topic20 launcher and real RDP interactive
proof remain required before promoting Topic20.

## 2026-12-06: Rickon file-write failure and narrowly scoped ACL correction

The actual Rickon Medium-integrity RDP session confirmed BUILTIN\\Users
membership but `Add-Content` returned Access denied for `Tasks\\maint.cmd`.
The independent runner then correctly rejected the script's missing third line
before creating a scheduled task (`independent-arm` FAILED, changed=0).

The original allow ACE granted Read/Execute, WriteData, and AppendData, but
not the complete Windows `Write` flag set needed by some file writers.
The pilot now grants `ReadAndExecute, Write` **only to maint.cmd**. This adds
the missing ordinary file-write attributes, **not** Delete, ChangePermissions,
TakeOwnership, service CHANGE_CONFIG, service START or STOP, or directory write.
The service binary, service configuration, recovery settings, and protected
task configuration stay separate.

Because the candidate is already installed on WS01, the operator should
repair it **in place** instead of resetting or reinstalling the exercise:

    cd "$HOME/kingdoms-topic20-recovery-pilot"
    git pull --ff-only origin feature/north-topic20-service-recovery-pilot-20261206
    bash scripts/run-north-topic20-recovery-pilot.sh --repair-script-acl --execute

The repair refuses unexpected ownership, task state, script content, or ACL
drift. It requires the original two script lines, modifies only the Users
ACE on maint.cmd, and immediately validates the new permission. All output
is stored in a private evidence journal. Expected:
`NORTH_TOPIC20_SCRIPT_ONLY_WRITE_REPAIR=PASS`.

After this passes, repeat the bounded `Add-Content` line from Rickon's
**genuine** medium-integrity RDP PowerShell and verify three lines with
`Get-Content`. Then execute `check-north-topic20-learner-cycle.sh --execute`
from Kali. Do not retry the independent trigger before Rickon's write
succeeds. The independent SCM and interactive SYSTEM acceptance gates remain
unproven until real Windows results are available.

## 2026-12-06: already-armed trigger and reporting correction

Operator evidence shows the script ACL repair passed and Rickon's actual
Medium-integrity RDP Add-Content succeeded, leaving exactly three lines.
The candidate-precheck passed. Independent-arm registered a new one-time
SYSTEM task (changed=1, failed=0), but the wrapper failed its success-marker
check because the arm action did not display the marker in Ansible output.
Skipped observation debug also emitted VARIABLE IS NOT DEFINED! Neither
condition proves the trigger failed or succeeded. No cleanup occurred.

The corrected source registers/displays arm, observe, disarm and restoration
output only for executed tasks. A new read-only inspect-armed action checks
the already-created task, ownership marker, service-start action, original
three-line script, and hash before attempting any subsequent operation.
It cannot create a second task.

Do not retry the original --execute from this state. On Kali:

    cd "$HOME/kingdoms-topic20-recovery-pilot"
    git pull --ff-only origin feature/north-topic20-service-recovery-pilot-20261206
    bash scripts/check-north-topic20-learner-cycle.sh --resume-armed --execute

The resume mode validates the owned scheduled task, attempts to observe the
original independent failure/SCM SYSTEM evidence, then disarms and restores
only after observation passes. The previously defined scoped reset/clean/
reapply and NORTH baseline checks follow. On failure it preserves guest
state and evidence. Do not append another proof line or manually start the
service. Neither the previous arm's successful execution nor a real
interactive SYSTEM CMD should be claimed until runtime evidence is returned.

## 2026-12-06 — Independent execution PASS; final validation continuation pending

The operator resumed the already-armed task from Kali. The actual run returned
PASS for existing-arm, independent-observe, independent-disarm, bounded-restore,
candidate-restored, candidate-reset and candidate-clean. The subsequent
candidate-reapply task changed WS01 and completed with failed=0 and
unreachable=0. Its read-back output passed service DACL, SCM recovery config
and recovery-script writability checks. The Bash wrapper nonetheless rejected
the candidate-reapply stage because the internal
NORTH_TOPIC20_RECOVERY_STAGE=PASS marker was not published by Ansible.
The separate skipped clean-result debug also printed VARIABLE IS NOT DEFINED.

Both are display/marker bugs. The pilot playbook now registers/displays the
stage action marker and guards the skipped debug; source CI passes. The
independent SCM execution result is supported by the completed observation,
but the later cross-topic validation gates did not execute in that run.

The candidate was already reapplied. Do not rerun the independent trigger,
modify maint.cmd, reset the service or replay the earlier full cycle.
Instead use this explicit continuation, which does not re-arm or reinstall
the candidate and refuses leftover one-shot trigger or unexpected script
contents. It runs only the remaining final validations. The existing
full-lpe validation can temporarily assign and restore SeBatchLogonRight
to inspect stored RunAs; the flag explicitly acknowledges that behavior.

    cd "$HOME/kingdoms-topic20-recovery-pilot"
    git pull --ff-only origin feature/north-topic20-service-recovery-pilot-20261206
    bash scripts/check-north-topic20-final-only.sh --confirm-transient-right

Expected last markers are
NORTH_TOPIC20_BOUNDED_POSTCYCLE_ACCEPTANCE=PASS and
NORTH_TOPIC20_FINAL_CHECK=PASS. The script preserves private logs if any
state or unrelated NORTH validation fails. Interactive SYSTEM CMD and full
course promotion remain unverified and separate acceptance gates.
