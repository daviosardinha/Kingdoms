# NORTH Topic 19 — IFEO candidate / operator acceptance gate

**Status:** source candidate only. Do not mark the Notion lesson complete, promote to
Implemented, or merge into main until the live NORTH WS01 gate passes.

**Scope:** NORTH WS01, NORTH\rickon.stark, one dedicated IFEO key for
KingdomIfeoTarget.exe, one registered SYSTEM task named KingdomIfeoHeartbeat,
and one protected fixture directory at C:\Kingdom LPE\IFEO Hijacking.
No UAC/Defender/Firewall changes. No edits to other 19 technique fixtures,
shared KingdomShell.exe, native Windows executable names or global IFEO policy.

## Operator checkout and source checks (Kali)

Use an independent checkout; do not overwrite a working NORTH infrastructure branch:

~~~
git clone --branch feature/north-topic19-ifeo-pilot-20261205 --single-branch \
  https://github.com/daviosardinha/Kingdoms.git \
  "$HOME/kingdoms-topic19-ifeo-pilot"
cd "$HOME/kingdoms-topic19-ifeo-pilot"
bash scripts/check-north-topic19-ifeo.sh --check
~~~

Expected source gate: Python regression tests pass, both Ansible playbooks
pass syntax check, and NORTH_TOPIC19_IFEO_SOURCE_GATE=PASS appears. These
checks do not contact WS01, prove a Registry ACL or prove SYSTEM execution.

## Read-only WS01 residue audit

~~~
bash scripts/check-north-topic19-ifeo.sh --audit
~~~

Expected NORTH_TOPIC19_PREFLIGHT=PASS. The audit refuses lingering
KingdomRestoreTask, NORTH_T19_BatchTokenProbe, NORTH_T19_BatchDiagnostic,
the old SeRestorePrivilege fixture/root and restored-account-right assignment,
or a preexisting new IFEO fixture. It does not remove any of them.
If it fails, stop and inspect the named residue before a scoped cleanup.

## Apply (changes the single candidate on NORTH WS01)

~~~
bash scripts/check-north-topic19-ifeo.sh --apply
bash scripts/check-north-topic19-ifeo.sh --validate
~~~

Expected WINDOWS_LPE_IFEO_HIJACKING=APPLIED and
WINDOWS_LPE_IFEO_HIJACKING=VULNERABLE with unreachable=0, failed=0.
The fixture registers a SYSTEM task that launches a protected dedicated
executable every minute. Initially the dedicated IFEO Debugger value is
*absent*. A candidate vulnerability is not yet a proven exploit.

## Current qualification: bounded SYSTEM execution, not interactive access

The operator's 2026-12-05 screenshots demonstrate the real learner RDP
`NORTH\\rickon.stark` token at Medium integrity (`S-1-16-8192`),
explicit BUILTIN\\Users `SetValue, ReadKey` on the dedicated 64-bit IFEO key,
a successful `Debugger` value write from that non-admin RDP session, and
`NORTH_TOPIC19_IFEO_SYSTEM_PROOF=PASS` from Kali. This proves a fixed
SYSTEM `whoami /all` callback into a protected report, **not an
interactive command session or reverse shell**.

The historical `--exercise` runner is **disabled and fails closed**
(`NORTH_TOPIC19_INTERACTIVE_GATE=BLOCKED`, exit 3). It used Ansible Windows
`runas`, which was independently observed to create a High-integrity
(`S-1-16-12288`) token instead of Rickon's normal RDP Medium-integrity
token, and it automatically reset/reapplied after the file proof.
Neither that execution path nor its `PASS` marker meets learner acceptance.
Do not bypass the token gate or reuse the historical runner.

The retained `--validate` and `--verify-exploit` commands check only
the existing bounded fixture; `--verify-exploit` is a historical
**noninteractive identity regression**, not the interactive release gate.

## Interactive acceptance contract — not yet implemented

For a successful learner-facing Topic 19, require all of the following
as independent, directly observed Windows/Kali runtime evidence:

1. The source of the IFEO `Debugger` change is Rickon's genuine non-admin,
   Medium-integrity RDP process. An elevated Ansible `runas` invocation
   does not qualify as a learner exploit.
2. The only modified IFEO object is the dedicated `KingdomIfeoTarget.exe`
   key. Its original ACL, the protected fixture, and the independently
   scheduled SYSTEM trigger remain isolated from the other 19 topics.
3. A supervised, ephemeral interactive connection is established to the
   learner's Kali endpoint on the **isolated NORTH training network**.
   Bind only to approved lab addresses, reject unrelated peers, and
   ensure that no listener or callback survives the exercise.
4. The learner submits more than one command and observes distinct, real
   outputs within the same connection. Separately verify `whoami`,
   `hostname`, token SID `S-1-5-18`, and the session termination
   behavior. A file marker, task status, command echo, or fixed-output
   transcript cannot substitute for bidirectional interactivity.
5. The connection ends cleanly on request and failure, without orphan
   SYSTEM processes, unbounded retry loops, or permanent privileged
   remote-access services.
6. Scope-preserving reset, clean validation and reapply succeed, with
   original per-technique fixtures intact and unchanged UAC, Defender,
   Windows Firewall, domain secure channel, WinRM and RDP.
7. Save real operator evidence and Windows build details; repeat the full
   gate from a clean fixture. Until these are independently witnessed,
   **Topic 19 remains Candidate and this PR remains draft**.

Microsoft documents Session 0 isolation for services and SYSTEM
scheduled tasks. A visible `cmd.exe` window in Rickon's RDP session is
not the expected consequence of starting a SYSTEM task:
https://learn.microsoft.com/en-us/windows/win32/services/service-changes-for-windows-vista

The goal is not to weaken UAC, disable security tooling, modify Windows
system executables, or add permanent administrative access.

## Historical bounded WS01 demonstration (not the interactive release gate)


First prove the starting token and inspect the task and Registry key. The PowerShell Registry provider has produced PathNotFound on this WS01 image even when a native Registry64 query finds the key; use the native 64-bit .NET Registry API for authoritative ACL checks:

~~~
whoami /all
Get-ScheduledTask -TaskName 'KingdomIfeoHeartbeat' | Select-Object TaskName,State,Principal,Actions
$k='HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options\KingdomIfeoTarget.exe'
(Get-Acl $k).Access | Format-Table IdentityReference,RegistryRights,AccessControlType
Get-ItemProperty -Path $k -ErrorAction Stop
~~~

**Historical bounded regression only:** the learner, not provisioning, supplies the scoped IFEO Debugger value:

~~~
New-ItemProperty -Path $k -Name Debugger -PropertyType String -Value '"C:\Kingdom LPE\IFEO Hijacking\KingdomIfeoProof.exe"' -Force
Get-ItemPropertyValue -Path $k -Name Debugger
~~~

The next scheduled launch of KingdomIfeoTarget.exe should be redirected
by Windows to KingdomIfeoProof.exe in the SYSTEM task context. The fixed
proof executable only runs Windows' whoami.exe /all and writes its real
stdout plus process-token SID to a SYSTEM-owned, non-learner-writable file.
No task permissions are changed by Rickon. The proof is intentionally
non-interactive because scheduled SYSTEM tasks execute in Session 0.

After the independent trigger runs, in Rickon's PowerShell:

~~~
Get-Content 'C:\Kingdom LPE\IFEO Hijacking\KingdomIfeoProof.txt'
~~~

The report should contain NORTH_TOPIC19_IFEO_EXECUTION=SYSTEM,
TOKEN_SID=S-1-5-18, WHOAMI_EXIT=0, and a real whoami /all result.
An existence-only marker is not accepted. The fixed program is not an
interactive SYSTEM shell; do not claim interactive access.

## Independent Kali proof verification and full rollback

~~~
bash scripts/check-north-topic19-ifeo.sh --verify-exploit
bash scripts/check-north-topic19-ifeo.sh --reset
bash scripts/check-north-topic19-ifeo.sh --clean
bash scripts/check-north-topic19-ifeo.sh --apply
bash scripts/check-north-topic19-ifeo.sh --validate
~~~

The first step must emit NORTH_TOPIC19_IFEO_SYSTEM_PROOF=PASS;
reset must emit WINDOWS_LPE_IFEO_HIJACKING=RESET; clean must emit
WINDOWS_LPE_IFEO_HIJACKING=CLEAN. The final reapply validates a
fresh vulnerable state and leaves the candidate ready for another learner.

Reset is fail-closed: it requires the original ownership manifest and
binary hashes, the exact task action/principal, an empty or expected
Debugger value, and no unrelated files/Registry values. It disables
the task before removing its dedicated key and directory. Unexpected
artifacts require manual review; the tool never wipes a parent IFEO
key or touches other scheduled tasks.

## Required release checklist (interactive)

- [x] Actual Medium-integrity Rickon RDP token, scoped Registry ACL, learner
      value write and bounded SYSTEM identity proof observed (2026-12-05).
- [ ] Replace the file-only outcome with independently tested bidirectional
      interactive learner access from the isolated Kali endpoint.
- [ ] Independently verify SYSTEM SID/identity within that live session.
- [ ] Verify explicit session termination and no orphan callbacks/processes.
- [ ] Complete scoped reset, clean validation, reapply and a repeat session.
- [ ] Validate non-interference with all 19 existing scenarios and NORTH
      domain trust, UAC, Defender, Firewall, RDP and WinRM.
- [ ] Collect the operator transcript, guest build and network-scope evidence.
- [ ] Only after every item passes: update the course lesson, request
      review, promote the technique and consider a controlled main integration.

**Current status: BLOCKED — interactive reverse session has not been
implemented or demonstrated.** Never translate a successful fixed `whoami`
proof into a claim of interactive SYSTEM command access.
