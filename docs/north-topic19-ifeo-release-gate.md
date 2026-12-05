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

## Preferred Kali-only end-to-end proof

Once the candidate is already applied and vulnerable-state validation passed,
run the entire learner proof and reversible lifecycle from Kali:

~~~bash
cd "$HOME/kingdoms-topic19-ifeo-pilot"
git pull --ff-only origin feature/north-topic19-ifeo-pilot-20261205
bash scripts/check-north-topic19-ifeo.sh --exercise
~~~

The script requests Rickon's password **on Kali** if
`NORTH_RICKON_PASSWORD` is not already exported. It does not print that
password. Windows `runas` uses this account for the narrow IFEO Registry
value operation, checks the token is not Administrator/SYSTEM, and refuses
an existing Debugger or proof result. No GUI/RDP session is required.
The independently scheduled SYSTEM task must then produce the protected
`whoami /all` report. The runner performs `--verify-exploit`, `--reset`,
`--clean`, `--apply`, and `--validate` in order. If any gate fails it stops
without asserting completion or blindly resetting the evidence.

On a rejected token, the playbook prints `NORTH_TOPIC19_TOKEN_INTEGRITY_SID` and
`NORTH_TOPIC19_TOKEN_INTEGRITY_NAME` from the native Ansible Windows token
inspector. Medium is `S-1-16-8192`; high is `S-1-16-12288`.
Do not bypass a high/unknown integrity result. Stop and inspect the
runas token before attempting the learner proof again. The inspection is
read-only and any failure prevents the Registry write and reset.

Expected end marker: `NORTH_TOPIC19_KALI_EXERCISE=PASS`.
That marker is **not** a substitute for checking Windows security controls
and non-interference with other topics before promoting the candidate.

## Optional direct WS01 demonstration (not required for the Kali-only gate)


First prove the starting token and inspect the task and Registry key:

~~~
whoami /all
Get-ScheduledTask -TaskName 'KingdomIfeoHeartbeat' | Select-Object TaskName,State,Principal,Actions
$k='HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options\KingdomIfeoTarget.exe'
(Get-Acl $k).Access | Format-Table IdentityReference,RegistryRights,AccessControlType
Get-ItemProperty -Path $k -ErrorAction Stop
~~~

**Learner, not provisioning**, supplies the scoped IFEO Debugger value:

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

## Required acceptance checklist

- [ ] Source tests and Ansible syntax checks pass on the PR head.
- [ ] Read-only legacy residue audit passes on actual NORTH WS01.
- [ ] Apply and vulnerable validation pass without changing other topics.
- [ ] Kali-only Windows runas proof confirms Rickon's non-admin token and scoped Registry SetValue; task remains read-only.
- [ ] Windows independently triggers the SYSTEM task and the IFEO Debugger redirection.
- [ ] SYSTEM token SID and actual whoami /all stdout are independently observed.
- [ ] Reset and clean validation pass with no missing/collateral scenario artifacts.
- [ ] Reapply and vulnerable validation pass with Rickon still non-admin.
- [ ] NORTH domain secure channel, Defender, UAC, Firewall, RDP/WinRM and Topics 14/15/18 remain operational.
- [ ] Actual operator logs/screenshots and Windows build documented.

After every gate passes: promote the candidate, review the Notion lesson
and screenshots, and only then consider a controlled main integration.
