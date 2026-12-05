# Kingdoms — Windows Local Privilege Escalation Catalog

This document tracks the deterministic Windows privilege-escalation and logon-persistence exercises for **GOAD-WS01**.

The starting identity is the existing domain user `NORTH\\rickon.stark`. The workstation must remain domain joined, reachable through NORTH, and protected by UAC, Windows Firewall, and Defender unless a specific scenario intentionally changes a narrowly scoped object.

## Framework rules

Every advertised technique must provide deterministic apply, vulnerable-state validation, reset, clean-state validation, successful re-apply, pinned-build compatibility evidence, and isolation from unrelated scenarios/security controls.

Technique state is explicit:

- **Planned** — catalog entry only; lifecycle operations fail closed.
- **Candidate** — source apply/validate/reset logic exists, but the live reversible gate is still pending for the current committed implementation.
- **Implemented** — the complete live gate passed on the exact technique source.

Candidate techniques require an exact `windows_lpe_techniques` selection plus `windows_lpe_allow_candidate=true`.

## Target catalog

| ID | Family | Status | Notes |
| --- | --- | --- | --- |
| `unquoted_service_path` | Services | **Implemented** | Unquoted LocalSystem service path with writable preemption point |
| `weak_service_dacl` | Services | **Implemented** | Dedicated LocalSystem service with CHANGE_CONFIG/START/STOP rights |
| `weak_service_binary_permissions` | Services | **Implemented** | Quoted LocalSystem service with directly writable executable |
| `weak_service_registry_permissions` | Services / Registry | **Implemented** | Users can alter SCM service registry configuration |
| `service_dll_hijacking` | Services / DLL | **Implemented** | Privileged service loads a missing DLL from a writable location |
| `path_search_order_hijacking` | Services / PATH | **Implemented** | Users-writable PATH preemption directory before protected helper |
| `always_install_elevated` | Policy / Registry | **Implemented and live exploit validated** | Both Rickon and machine installer policies enabled, reviewed per-machine Type 3090 MSI generated a fresh SYSTEM-owned CMD under non-admin Rickon installation. Repeat installation, uninstall, artifact cleanup verified on NORTH WS01 (2026-12-04) |
| `registry_run_keys` | Registry / Logon Persistence | **Implemented** | A standard user can hijack HKLM Run; the observed process follows the signing-in user's token, not automatic SYSTEM |
| `writable_startup_folder` | Startup / Logon Persistence | **Implemented** | Common Startup Modify permission allows logon persistence in the signing-in user's token, not direct SYSTEM LPE |
| `scheduled_task_binary_permissions` | Scheduled tasks | **Implemented** | SYSTEM startup task executable directly modifiable by Users |
| `scheduled_task_directory_permissions` | Scheduled tasks | **Implemented** | SYSTEM startup task executable replaceable through directory rights |
| `unattend_credentials` | Credentials | **Implemented** | Readable Panther answer-file credential for a local administrator |
| `powershell_history_credentials` | Credentials | **Implemented** | PSReadLine history exposes a dedicated local-admin credential; validation survives Rickon profile creation between lifecycle phases |
| `hardcoded_application_credentials` | Credentials | **Implemented** | Readable application config contains a local-admin service credential |
| `stored_runas_credentials` | Credentials | **Implemented** | Rickon's Credential Manager stores a RunAs-compatible Interactive Logon credential for a dedicated local administrator |
| `stored_winlogon_credentials` | Credentials / Registry | **Implemented** | Plaintext Winlogon DefaultPassword for a dedicated local administrator |
| `ifeo_hijacking` | Registry / IFEO | **Candidate (source-only)** | Scoped custom executable, read-only SYSTEM heartbeat task, and user-writable IFEO Debugger value. Apply/reset and fixed `whoami /all` proof require live WS01 qualification. Exact selection and opt-in mandatory. |
| `seimpersonate_privilege` | User rights / Tokens | **Implemented** | `NORTH\\rickon.stark` receives SeImpersonatePrivilege through a scoped LSA account-right assignment |
| `writable_program_directory` | Filesystem / Services | **Implemented** | Protected LocalSystem service binary is replaceable through writable Program Files directory rights |
| `insecure_service_registry` | Registry / Services | **Implemented** | Users can alter a custom registry value consumed by a LocalSystem service as an executable path |

The curriculum lists 20 exercises, including two logon-persistence scenarios. Currently 19 fixtures remain implemented, and Topic 19 IFEO hijacking is a source candidate without live WS01 qualification. Patch/build-dependent kernel CVEs are outside this catalog.

## Historical 20-technique promotion checkpoint (September 2026)

On **2026-09-03**, the complete WS01 catalog passed the full reversible runtime gate from an origin-synced checkout:

```text
source gate
    -> WS01 security/domain baseline
    -> validate all 20 vulnerable
    -> reset all 20
    -> validate all 20 clean
    -> re-apply all 20 together
    -> validate all 20 vulnerable
    -> WS01 security/domain baseline
```

The final runtime state was deliberately left with all 20 techniques **APPLIED / VULNERABLE** for training. The final vulnerable-state batch completed with `unreachable=0` and `failed=0`, and the post-cycle WS01 baseline confirmed the domain secure channel, Rickon rights, RDP/WinRM reachability, UAC, Windows Firewall, Defender, and Windows evaluation grace remained healthy.

Historical checkpoint only. The previous SeRestorePrivilege replacement was rejected after interactive-token and self-service batch-task testing. Topic 19 IFEO hijacking is a candidate excluded from normal profiles until the complete local regression passes.

## Compatibility notes

The user-right techniques alter LSA account-right assignments, not already-issued access tokens. Manual training therefore needs a fresh Rickon interactive logon before `whoami /priv` is expected to expose newly assigned privileges.

The stored RunAs technique is seeded programmatically in Rickon's credential context using the Windows Interactive Logon credential format with a UTF-16LE password blob. The exact Windows 10 build was compatibility-proven from Rickon's real RDP session: `runas /savecred` launched `WS01\\kingdom.runas` without a password prompt and `whoami` confirmed the target identity. Automated lifecycle validation deliberately does not treat a Scheduled Task batch-logon session as equivalent to that interactive proof.

The PowerShell-history scenario may initially use its managed fallback profile artifact if Rickon has never logged on interactively. If Rickon's real profile appears later, vulnerable-state validation first checks the real profile for the injected artifact and otherwise continues to validate the managed fallback that was actually seeded. A reset removes the managed fallback, and a subsequent re-apply naturally uses Rickon's real profile when present.

`registry_run_keys` uses the native .NET registry API against the 64-bit HKLM view so lifecycle behavior does not depend on inconsistent PowerShell Registry-provider path resolution. It snapshots the prior Run-key ACL/value state, creates the key only when necessary, and restores or removes only scenario-owned state.

All resets remain scoped to their own artifacts/accounts/services/settings and do not reset unrelated scenarios.

## Current checkpoint

- 20-technique catalog committed;
- **19 techniques Implemented**;
- **1 Candidate** (Topic 19 IFEO; explicit opt-in only);
- **0 Planned**;
- the September 2026 20-scenario set was previously live on WS01 for training. Topic 19's IFEO replacement is a candidate and is not yet qualified for delivery;
- normal scenario profiles can now be used without candidate opt-in;
- Defender, UAC and Windows Firewall are not globally weakened.
