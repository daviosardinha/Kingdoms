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

## Current candidate: isolated local interactive SYSTEM CMD

**Source implemented, Windows runtime NOT YET QUALIFIED.** The previous
file-based proof from 2026-12-05 established that Rickon's genuine non-admin,
Medium-integrity RDP token can modify the dedicated 64-bit IFEO Debugger
value and cause a SYSTEM launch. The fixed `whoami /all` file was **not**
an interactive shell and is now superseded as the intended learner outcome.

The current candidate uses the same NORTH `CreateProcessAsUser`/RDP-session
console-launch pattern as previously validated topics 14/15/18, compiled
as the dedicated `KingdomIfeoProof.exe`. The source has no network
listener, reverse TCP connection, or command relay. It accepts only the
dedicated IFEO target, checks local machine WS01 and SYSTEM token, locates
Rickon's active NORTH RDP session, avoids duplicate named CMD windows,
and requests a new SYSTEM CMD in `winsta0\\default` with title
`NORTH_TOPIC19_IFEO_SYSTEM_CMD`.

A SYSTEM scheduled task normally executes in Session 0. The bounded
launcher explicitly selects Rickon's RDP session; simply running
`cmd.exe` under the task without this step would not show the window
on the learner's desktop. Windows reference:
https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createprocessasuserw

The old `--exercise` runner remains **blocked** because Ansible `runas`
was observed to produce High integrity for Rickon. Do not waive that
gate or interpret source CI as proof of the new interactive Windows
behavior.

## Operator pilot: manual learner interaction and independent validation

Use the existing Kali feature checkout. Because the previous version is
already installed, first finish preserving the historical screenshots
and results, and retire only the owned Topic 19 fixture:

~~~bash
cd "$HOME/kingdoms-topic19-ifeo-pilot"
git pull --ff-only origin feature/north-topic19-ifeo-pilot-20261205
bash scripts/check-north-topic19-ifeo.sh --reset &&
bash scripts/check-north-topic19-ifeo.sh --clean &&
bash scripts/check-north-topic19-ifeo.sh --apply &&
bash scripts/check-north-topic19-ifeo.sh --validate
~~~

`--apply` compiles the dedicated launcher from the reviewed source on
WS01 and creates the one owned SYSTEM heartbeat task, IFEO registry key
and protected fixture. It does not modify the shared KingdomShell
source or executable or other Topic fixtures.

**From Rickon's existing non-elevated RDP PowerShell**, confirm
`whoami /user` and Medium integrity `S-1-16-8192`.
Use the native .NET Registry64 API for the sole dedicated value because
`Get-Acl Registry::...` was observed to report PathNotFound on this
WS01 image despite the native key existing. Use a read-only Registry64
handle to enumerate values and a separate SetValue-only handle to write;
otherwise GetValueNames can throw UnauthorizedAccessException.

~~~powershell
$ErrorActionPreference = 'Stop'
if ([Security.Principal.WindowsIdentity]::GetCurrent().Name -ine 'NORTH\rickon.stark' -or
    -not ((& whoami.exe /groups) -match 'S-1-16-8192')) {
    throw 'Require Rickon real Medium-integrity RDP session'
}
$p = 'SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options\KingdomIfeoTarget.exe'
$proof = 'C:\Kingdom LPE\IFEO Hijacking\KingdomIfeoProof.exe'
if (-not (Test-Path -LiteralPath $proof -PathType Leaf)) { throw 'Launcher missing' }
$h = [Microsoft.Win32.RegistryKey]::OpenBaseKey('LocalMachine','Registry64')
try {
    # ReadKey and SetValue are distinct access rights; do not enumerate a
    # value list through a handle opened with RegistryRights.SetValue alone.
    $read = $h.OpenSubKey($p, $false)
    if (-not $read) { throw 'IFEO key missing or not readable' }
    try {
        if ($read.GetValueNames() -contains 'Debugger') { throw 'Debugger already configured' }
    } finally { $read.Dispose() }

    $write = $h.OpenSubKey(
        $p,
        [Microsoft.Win32.RegistryKeyPermissionCheck]::ReadWriteSubTree,
        [System.Security.AccessControl.RegistryRights]::SetValue)
    if (-not $write) { throw 'Scoped IFEO SetValue unavailable' }
    try {
        $write.SetValue('Debugger', ('"' + $proof + '"'), [Microsoft.Win32.RegistryValueKind]::String)
    } finally { $write.Dispose() }
} finally { $h.Dispose() }
'NORTH_TOPIC19_RICKON_IFEO_WRITE=PASS'
~~~

The next scheduled launch should display a **new CMD window** in
Rickon's RDP desktop with title `NORTH_TOPIC19_IFEO_SYSTEM_CMD`.
In that new window, interactively type `whoami`, `whoami /priv`,
`hostname`, and `echo NORTH_TOPIC19_INTERACTIVE_PASS`; capture
the output and confirm that it remains an open, usable shell.

With this CMD **still open**, run independently on Kali:

~~~bash
bash scripts/check-north-topic19-ifeo.sh --verify-exploit
~~~

The expected marker is
`NORTH_TOPIC19_IFEO_SYSTEM_CMD_PROCESS=PASS|pid=...|session=...`.
This validates a named CMD process owned by SID `S-1-5-18` in a
nonzero interactive session, but **does not alone prove bidirectional
interaction**. Rickon's typed-command screenshot is required as well.

After collecting both forms of evidence, type `exit` **inside the
new SYSTEM CMD** (do not close Rickon's regular RDP PowerShell).
Then run the isolated lifecycle:

~~~bash
bash scripts/check-north-topic19-ifeo.sh --reset &&
bash scripts/check-north-topic19-ifeo.sh --clean &&
bash scripts/check-north-topic19-ifeo.sh --apply &&
bash scripts/check-north-topic19-ifeo.sh --validate
~~~

Reset deliberately fails if a matching SYSTEM CMD is still open; it
does not terminate arbitrary processes or delete unrelated artifacts.
The final reapply leaves Topic 19 ready for a second learner run.

## Acceptance holds

- [x] Historical Rickon Medium-integrity SetValue and independent bounded SYSTEM file proof observed.
- [ ] New IFEO interactive source passes tests and syntax checks on the final commit.
- [ ] New source compiles on actual Windows PowerShell 5.1 and Windows 10 WS01.
- [ ] Visible interactive SYSTEM CMD appears in **Rickon's** RDP desktop.
- [ ] Independent process owner SID, session ID and distinct typed commands captured.
- [ ] Close the shell and pass scoped reset, clean validation and reapply.
- [ ] Repeat from the clean state and prove other 19 topics and security controls are unaffected.
- [ ] Promote only after full operator evidence; keep PR draft and Notion unchanged before then.

## Historical bounded proof (superseded)

The 2026-12-05 fixed file proof was successful and remains recorded in this PR. Its `KingdomIfeoProof.txt` artifact is not created by the current interactive candidate. Do not reuse the previous file-based validation as evidence that an interactive CMD exists.

