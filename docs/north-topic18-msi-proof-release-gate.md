# NORTH Topic 18 - AlwaysInstallElevated MSI proof release gate

**Status (2026-12-04): LIVE SYSTEM EXECUTION AND REPEATABILITY VALIDATED on NORTH WS01.** Rickon installed the reviewed MSI as a non-admin account, Windows Installer executed the Type 3090 custom action and a fresh SYSTEM-owned CMD was independently confirmed. Uninstall, artifact removal, staging cleanup and renewed installation were validated. The branch remains `fix/north-ad-members-timing`; no merge to `main` has been performed.

## Purpose and boundaries

This is a single, opt-in proof for `NORTH\rickon.stark` on `WS01` joined to `north.sevenkingdoms.local`. It requires both HKLM and Rickon's HKCU `AlwaysInstallElevated=1`, leaves UAC and security protections in place, uses no listener or credential collection, and does not change Windows Installer policies during MSI proof staging.

The WiX source `ansible/roles/windows_lpe/files/always_install_elevated/KingdomProof.wxs` defines a per-machine product with one benign HKLM registry marker and an executable custom action referencing a file installed by the MSI. The action is **Type 3090** (EXE from an MSI-installed File table entry, deferred and non-impersonating), conditioned to run only on a first install. The installed `KingdomShell.exe` checks WS01 and SYSTEM before responding to the exact `--kingdoms-msi-proof` argument. It opens the existing interactive `NORTH_KINGDOM_SYSTEM_SHELL` in Rickon's RDP session, with independent `whoami` evidence.

Microsoft documents the deferred/no-impersonation options and their execution boundary: https://learn.microsoft.com/en-us/windows/win32/msi/custom-action-in-script-execution-options and https://learn.microsoft.com/en-us/windows/win32/msi/custom-action-type-2

## Kali source and staging

Requires `wixl` and `msiinfo` from Kali packages. If absent, install the packages using `sudo apt install -y wixl msitools` and repeat the source gate.

Run from the existing feature-branch worktree after fetching the newest `origin/fix/north-ad-members-timing`:

```bash
bash scripts/prepare-north-topic18.sh --check
bash scripts/prepare-north-topic18.sh --stage
```

The staging runner verifies the policy state using the existing role, compiles the newest NORTH shell, retrieves its source, PE and SHA256 build manifest, packages the verified binary with `wixl`, inspects the actual MSI database tables using `msiinfo`, and copies only the reviewed MSI and build manifest to WS01. It does **not** call `msiexec` or start any SYSTEM process. Staging refuses an unknown prior package or an installed product; a byte-for-byte identical cached artifact may be reused after partial transfer failures.

Expected proof path: `C:\Users\Public\Documents\KingdomProofs\KingdomProof.msi`.
Protected manifest: `C:\Kingdom LPE\AlwaysInstallElevated\proof-state.json`.
Fixed product code: `{7C20A4C1-3B68-4C6D-B6A1-E12FCA0418D1}`.

## Learner-side validation (only after staging passes)

Rickon opens an original non-elevated PowerShell session and confirms both policy values, the MSI file and its SHA256 against the reviewed instructor manifest. Any mismatch is a hard stop. There must not already be an installed marker at `HKLM:\SOFTWARE\Kingdoms\NorthMsiProof`.

After recording the pre-install state, Rickon runs:

```powershell
$msi = 'C:\Users\Public\Documents\KingdomProofs\KingdomProof.msi'
$log = 'C:\Users\Public\Documents\KingdomProofs\install-proof.log'
msiexec.exe /i "$msi" /qn /norestart /L*v "$log"
$LASTEXITCODE
```

Expected installation exit code is `0`, but exit code alone is **not** proof of SYSTEM execution. With Rickon's RDP session open, capture a **new** CMD titled `NORTH_KINGDOM_SYSTEM_SHELL` and execute `whoami` and `whoami /priv` inside it. `nt authority\system` is the required proof, independently of MSI logging. A missing new CMD means the escalation is unproven.

## Learner cleanup and operator safety

The MSI installs its scoped `KingdomShell.exe` under Program Files and creates its own HKLM registry marker. The custom action is conditioned not to execute on uninstall. A successful MSI uninstall must remove both installed artifacts, and the proof CMD must be closed separately. From Rickon's session:

```powershell
$msi = 'C:\Users\Public\Documents\KingdomProofs\KingdomProof.msi'
$log = 'C:\Users\Public\Documents\KingdomProofs\uninstall-proof.log'
msiexec.exe /x "$msi" /qn /norestart /L*v "$log"
$LASTEXITCODE
Test-Path -LiteralPath 'HKLM:\SOFTWARE\Kingdoms\NorthMsiProof'
```

The uninstall exit code must be `0` and the installed marker must be absent. If the uninstall is denied or fails, stop and perform an operator-authorized targeted uninstall, not broad registry deletion. Preserve installation logs for review; do not remove the Windows Installer cache directly.

After uninstall is confirmed, the instructor may run:

```bash
bash scripts/prepare-north-topic18.sh --validate
bash scripts/prepare-north-topic18.sh --cleanup
```

`--cleanup` removes only the reviewed staged MSI and its instructor manifest. It refuses to delete those artifacts if the product marker remains. The Registry policy pair remains unchanged so the original lab scenario can be repeated or reset separately through the role.

## Learner-driven attack preparation (course delivery gap)

The current runtime proof is validated, but the instructor's packaging and staging mechanism **must not be presented as student enumeration**. AlwaysInstallElevated discovery consists of confirming the two policy values. The proof MSI is attacker-controlled input, not a file Windows creates or necessarily stores on the target. An installed `C:\Program Files\KingdomsMsiProof` directory is a post-installation artifact, not a vulnerability prerequisite.

**Still to implement and qualify for learner delivery:** provide a reviewed minimal proof executable *source* and an MSI authoring exercise using the learner's Kali tools; let the student compile an MSI, inspect its `CustomAction` table to identify the deferred, no-impersonation action, deliver it to WS01 using Rickon's available access, then independently verify SYSTEM execution and uninstall. Keep the existing deterministic `KingdomProof.msi` builder as the instructor regression and fallback fixture until the student-created MSI has passed the same multi-cycle runtime and rollback gates.

A search for an MSI on WS01 after the instructor runs `--cleanup` correctly returns no result. Student documentation must not imply that `KingdomProof.msi` or the installed Program Files directory can be found before the package is delivered or run.

## Promotion checklist

- [x] `wixl` compiled the MSI on Kali with no observed build failure
- [x] `msiinfo` verified Type `3090`, installed `KingdomMsiPayloadFile`, `ALLUSERS=1`, first-install-only condition and expected ProductCode
- [x] staged MSI matched the protected SHA256 manifest on NORTH WS01
- [x] non-elevated Rickon had both policies set to `1`
- [x] installer was run under the explicit `north\rickon.stark` token without elevation
- [x] installer exit code `0`, action Type `3090` succeeded, fresh SYSTEM-owned CMD independently confirmed; repeat PID `3992`
- [x] uninstall returned `0`, installed Registry marker and executable disappeared, and previous proof CMD was explicitly closed
- [x] staged cleanup succeeded and independent subsequent installation created a new SYSTEM process; final uninstall and staging cleanup completed

Do not call the exercise implemented until these gates pass on a fresh install and again on the intended production hypervisor.
