# NORTH Topic 20 pilot: Service Recovery Command Hijacking

**Status: Feasibility audit only. Not deployed. Not implemented. No student
exploitation has been proven on NORTH WS01.**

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
- File permission: only `maint.cmd` grants BUILTIN\Users Modify. Parent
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
accounts. Do not run `--apply`: **no provisioning implementation exists yet**.
A future installer must be opt-in, ownership-checked, fail-closed and independent.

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
