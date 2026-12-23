# NORTH Phase 05/06 — Windows LAPS + gMSA credential-access fixture

**Scope:** NORTH only, using WS01 (`10.4.10.31`) and WINTERFELL
(`dc02`, `north.sevenkingdoms.local`) plus the existing forest-root DC
`kingslanding` (`dc01`, `sevenkingdoms.local`) for the one-time schema update.

**Status:** Implemented, applied to the live NORTH lab on 2026-12-23, and
verified through live validate/remove/re-apply, authorized vs unauthorized
retrieval, local `lapsadmin` credential validation, and final exercise-mode
validation. The initial schema extension was performed in provisioning mode so WS01 could reach schema master
dc01; offline source tests remain separate from the live evidence recorded
below.

### Live verification record (2026-12-23)

The operator playbook run in provisioning mode produced:

- `NORTH_PHASE05_06_LAPS_GMSA_SCHEMA=EXTENDED` and `...SCHEMA_REPLICATION=SYNCED`
  (one-time forest schema extension, then Config/Schema replication to dc02);
- `NORTH_PHASE05_06_LAPS_GMSA_KDS=CREATED` and `...KDS_COUNT=1`;
- `NORTH_PHASE05_06_LAPS_GMSA_GMSA=CREATED`, `...ACL=APPLIED`,
  `...ACL_SELF_GRANTS=6`, `...ACL_READER_GRANTS=7`,
  `...ACL_SELF_STORED_ACE_COUNT=3`, `...ACL_READER_STORED_ACE_COUNT=4`,
  `...NKDEMOSVCHOSTS=REMOVED`, `...DIRECTORY=PASS`;
- `NORTH_PHASE05_06_LAPS_GMSA_LAPS_SOURCE=EncryptedPassword`,
  `...LAPS_DECRYPTION=Success`, `...LAPS_ACCOUNT=lapsadmin`,
  `...LAPS_PASSWORD_LENGTH=20`, `...WORKSTATION=APPLIED`.

Repeated apply and validate then completed with `changed=0`, with schema/KDS/gMSA/
ACL/policy reported `PRESENT` and workstation `PASS`. Live retrieval checks
showed:

- `samwell.tarly`: LAPS decryption `Success` (account `lapsadmin`, 20 chars) and
  gMSA managed password read succeeded;
- `rickon.stark` (unauthorized low-privilege control): no LAPS password returned
  and no gMSA managed password returned;
- `LogonUser` with the decrypted LAPS password validated `lapsadmin` locally
  (`LAPSADMIN_CREDENTIAL_VALID=True`); `lapsadmin` was enabled and in the local
  Administrators group; RDP membership remained `NORTH\rickon.stark` only.

A live remove run reported schema/KDS `RETAINED`, gMSA `REMOVED`, WS01
`LAPS_VALUES=CLEARED`, ACL `REMOVED`, NKDEMOSVCHOSTS `ABSENT`, and workstation
`REMOVED`. Post-remove inspection confirmed all six WS01 `msLAPS-*` attributes
absent, zero LAPS object-scoped ACEs, gMSA absent, `lapsadmin` absent, LAPS policy
and ownership marker absent, RDP/legacy local-administrator membership unchanged,
and the retained one KDS key + LAPS extended right still present. Re-apply
restored the applied fixture state.

The initial schema extension required WS01→dc01 in provisioning mode because the
schema master had not yet completed schema/config replication after DC startup;
forcing Config/Schema replication from dc01 to dc02 cleared stale replication
state and the native cmdlet converged. After the schema exists, apply/validate/
remove only need WS01↔dc02 and dc01↔dc02 replication and run in exercise mode.

Final exercise-mode verification (2026-12-23) recorded `.goad-nomad-mode=exercise`,
all four Windows management NAT adapters persistent `FALSE` and disconnected,
the exercise router policy (established/related plus dc02↔dc01 only), and no
protected host route. `ansible/north-exercise-health-readonly.yml` returned
`NORTH_EXERCISE_AD_HEALTH=PASS` for WINTERFELL, CASTELBLACK, and WS01, and the
fixture validate playbook completed `changed=0` with schema/KDS/gMSA/ACL
`PRESENT`, workstation `PASS`, and LAPS `EncryptedPassword`/`Success` without
WS01→dc01 access.

This fixture provides two deliberate credential-access abuse targets for
Phase 05/06 enumeration and the later Domain privilege-escalation module:

- native Windows LAPS on WS01 with encrypted Active Directory password backup,
  readable/decryptable by the authorized NORTH reader `samwell.tarly`;
- a group managed service account (gMSA) `gmsa_archive` in NORTH whose managed
  password is retrievable only by `samwell.tarly`.

`samwell.tarly` is already a low-privilege NORTH user whose description exposes
the lab password `Heartsbane`; it is not an administrator and has no SPNs. It is
used only as the authorized reader, keeping both fixtures discoverable through
the same early compromise path without muddying other privilege-escalation
targets.

## What is provisioned

### Forest bootstrap state (intentionally retained on remove)

1. **Windows LAPS Active Directory schema** in the forest schema partition:
   - attributes `ms-LAPS-Password`, `ms-LAPS-PasswordExpirationTime`,
     `ms-LAPS-EncryptedPassword`, `ms-LAPS-EncryptedPasswordHistory`,
     `ms-LAPS-EncryptedDSRMPassword`, `ms-LAPS-EncryptedDSRMPasswordHistory`;
   - extended right `ms-LAPS-Encrypted-Password-Attributes`
     (`f3531ec6-6330-4f8e-8d39-7a671fbac605`, `validAccesses=48`);
   - the six LAPS attributes added to the `computer` class `mayContain`.

   The schema is extended with the native
   `Update-LAPSADSchema -Credential` cmdlet run from WS01 using the forest-root
   administrator credential `administrator@sevenkingdoms.local` (the NORTH
   administrator cannot extend the forest schema).

2. **Forest KDS root key** created once on WINTERFELL by the forest-root
   administrator with `Add-KdsRootKey -EffectiveTime (Get-Date).AddHours(-10)`.

Schema and KDS root key are forest bootstrap state. Removing the NORTH fixture
leaves them in place so removal/validation does not need WS01→dc01 access and
does not disturb other consumers in the forest.

### NORTH directory fixture (removed on remove)

3. **gMSA `gmsa_archive`** in
   `CN=Managed Service Accounts,DC=north,DC=sevenkingdoms,DC=local`:
   - DNS host name `gmsa_archive.north.sevenkingdoms.local`;
   - SPN `HTTP/gmsa_archive.north.sevenkingdoms.local`;
   - ownership description
     `Kingdoms NORTH Phase 05/06 gMSA credential-access fixture; reader=samwell.tarly`;
   - `PrincipalsAllowedToRetrieveManagedPassword` contains **only**
     `samwell.tarly` (verified by parsing `msDS-GroupMSAMembership`).

4. **Object-scoped WS01 LAPS ACEs** on
   `CN=WS01,CN=Computers,DC=north,DC=sevenkingdoms,DC=local` — WS01 is not moved
   and no broad OU grants are applied:
   - **6 self grants** for the WS01 computer SID, matching native Windows LAPS:
     - `ReadProperty` on `ms-LAPS-PasswordExpirationTime`;
     - `WriteProperty` on `ms-LAPS-PasswordExpirationTime`;
     - `WriteProperty` on `ms-LAPS-Password`;
     - `ReadProperty`, `WriteProperty`, and `ExtendedRight` on property-set
       `f3531ec6-6330-4f8e-8d39-7a671fbac605`.
   - **7 reader grants** for the `samwell.tarly` SID, matching native Windows LAPS:
     - `ReadProperty` on `ms-LAPS-PasswordExpirationTime`;
     - `ReadProperty` and `ExtendedRight` on each of `ms-LAPS-Password`,
       `ms-LAPS-EncryptedPassword`, and `ms-LAPS-EncryptedPasswordHistory`.

   All ACEs use `InheritanceType=None`, no inherited object type, and the exact
   native object-type GUIDs derived from the live schema. Existing WS01 ACL
   entries are preserved; only the 13 fixture permissions are managed. Active
   Directory coalesces same-principal, same-object-rights ACEs, so the 6 self
   grants are stored as **3 stored ACEs** and the 7 reader grants are stored as
   **4 stored ACEs** (validated as canonical stored masks rather than duplicate
   ACEs). Removal clears all six WS01 `msLAPS-*` AD values before removing the
   fixture ACEs, but only when fixture ACEs are present (`SKIPPED_UNOWNED`
   otherwise).

5. **Approved leftover cleanup:** if and only if
   `CN=NKDemoSvcHosts,CN=Users,DC=north,DC=sevenkingdoms,DC=local` is an empty
   Global Security group with no members, no parent groups, no `managedBy`, and
   description exactly
   `NORTH disabled example: intentionally empty authorization group`, it is
   removed. Any other object at that DN is left untouched and reported as
   `SKIPPED_UNEXPECTED`.

### WS01 workstation fixture (removed on remove)

6. **Dedicated local administrator `lapsadmin`** with ownership description
   `Kingdoms NORTH Phase05/06 lapsadmin fixture`
   and additive membership in the built-in `Administrators` group. Built-in
   `Administrator`, existing `kingdom.*` local admins, `local_password` /
   Guacamole fallback behavior, and RDP membership are untouched.

7. **Native Windows LAPS registry policy** under
   `HKLM\Software\Microsoft\Windows\CurrentVersion\Policies\LAPS`:
   - `BackupDirectory = 2` (Active Directory);
   - `AdministratorAccountName = lapsadmin`;
   - `PasswordAgeDays = 30`;
   - `PasswordLength = 20`;
   - `PasswordComplexity = 4`;
   - `ADPasswordEncryptionEnabled = 1`;
   - `ADPasswordEncryptionPrincipal = NORTH\samwell.tarly`.

   A separate marker under `HKLM\SOFTWARE\GOAD-Kingdoms\Phase05_06_LapsGmsa`
   guards ownership of the policy values. Apply triggers
   `Invoke-LapsPolicyProcessing` and waits for the encrypted AD backup to appear
   and decrypt successfully through `Get-LAPSADPassword` as `samwell.tarly`.

## Automatic provisioning on fresh NORTH installs

The fixture is applied during the existing `ansible/phase01.yml` playbook
through `ansible/roles/phase05_06/laps_gmsa`, ordered as three plays:

1. `ws01` — extend the forest LAPS schema if missing (forest-root credential);
2. `dc02` — ensure one KDS root key, create/adopt the owned gMSA, add/verify
   exact WS01 ACEs, and perform the approved leftover cleanup;
3. `ws01` — create `lapsadmin`, apply the LAPS policy, trigger processing, and
   prove the encrypted AD backup is readable/decryptable by `samwell.tarly`.

On a fresh install the lab is in provisioning mode, so WS01 can reach both
dc01 (schema master) and dc02. The 21-play NORTH install manifest in
`playbooks.yml`, `ad/NORTH/data/config.json`, upstream GOAD LAPS/gMSA roles,
and the reduced NORTH topology remain unchanged. GOAD profiles skip the hooks.

## Provisioning vs exercise mode for an existing lab

Exercise mode intentionally blocks WS01→dc01. Validation, normal LAPS/gMSA use,
and fixture removal after the schema exists only need WS01↔dc02 (same vmnet10)
and dc02↔dc01 replication; they work in exercise mode.

Only a **first-time schema extension** on an existing lab whose forest schema
lacks the LAPS attributes needs WS01→dc01. Before `apply` on such a lab, switch
the NORTH lab to provisioning mode on the host:

```bash
GOAD_LAB_PROFILE=NORTH ./scripts/lab-mode.sh provisioning
```

After apply/validation completes, switch back to exercise mode:

```bash
GOAD_LAB_PROFILE=NORTH ./scripts/lab-mode.sh exercise
```

If schema attributes are already present, apply/validate can run in exercise
mode without contacting dc01.

## Managing an existing NORTH instance

Run from the repository root on the VMware host with the NORTH inventories.
`validate` is read-only. `apply` and `remove` require
`north_laps_gmsa_confirm=true`. Do not `--limit` only one host; the operator
playbook runs all three phases in order.

```bash
export ANSIBLE_CONFIG="$PWD/ansible/ansible.cfg"
"$HOME/.goad/.venv/bin/ansible-playbook" \
  -i ad/NORTH/data/inventory \
  -i ad/NORTH/providers/vmware/inventory \
  ansible/north-phase05-06-laps-gmsa.yml \
  -e north_laps_gmsa_action=validate
```

Apply to an existing instance (use provisioning mode first only if the forest
schema is not extended yet):

```bash
export ANSIBLE_CONFIG="$PWD/ansible/ansible.cfg"
"$HOME/.goad/.venv/bin/ansible-playbook" \
  -i ad/NORTH/data/inventory \
  -i ad/NORTH/providers/vmware/inventory \
  ansible/north-phase05-06-laps-gmsa.yml \
  -e north_laps_gmsa_action=apply \
  -e north_laps_gmsa_confirm=true
```

Remove only fixture-owned NORTH state (schema and KDS root key are retained):

```bash
export ANSIBLE_CONFIG="$PWD/ansible/ansible.cfg"
"$HOME/.goad/.venv/bin/ansible-playbook" \
  -i ad/NORTH/data/inventory \
  -i ad/NORTH/providers/vmware/inventory \
  ansible/north-phase05-06-laps-gmsa.yml \
  -e north_laps_gmsa_action=remove \
  -e north_laps_gmsa_confirm=true
```

Expected markers (validate/apply):

```text
NORTH_PHASE05_06_LAPS_GMSA_SCHEMA=PRESENT (or EXTENDED)
NORTH_PHASE05_06_LAPS_GMSA_KDS=PRESENT (or CREATED)
NORTH_PHASE05_06_LAPS_GMSA_KDS_COUNT=1
NORTH_PHASE05_06_LAPS_GMSA_GMSA=PRESENT (or CREATED)
NORTH_PHASE05_06_LAPS_GMSA_ACL=PASS (or PRESENT/APPLIED)
NORTH_PHASE05_06_LAPS_GMSA_ACL_SELF_GRANTS=6
NORTH_PHASE05_06_LAPS_GMSA_ACL_READER_GRANTS=7
NORTH_PHASE05_06_LAPS_GMSA_ACL_SELF_STORED_ACE_COUNT=3
NORTH_PHASE05_06_LAPS_GMSA_ACL_READER_STORED_ACE_COUNT=4
NORTH_PHASE05_06_LAPS_GMSA_NKDEMOSVCHOSTS=ABSENT (or REMOVED)
NORTH_PHASE05_06_LAPS_GMSA_DIRECTORY=PASS
NORTH_PHASE05_06_LAPS_GMSA_LAPS_SOURCE=EncryptedPassword
NORTH_PHASE05_06_LAPS_GMSA_LAPS_DECRYPTION=Success
NORTH_PHASE05_06_LAPS_GMSA_LAPS_ACCOUNT=lapsadmin
NORTH_PHASE05_06_LAPS_GMSA_LAPS_PASSWORD_LENGTH=20
NORTH_PHASE05_06_LAPS_GMSA_WORKSTATION=PASS
```

Removal markers include `NORTH_PHASE05_06_LAPS_GMSA_SCHEMA=RETAINED`,
`NORTH_PHASE05_06_LAPS_GMSA_KDS=RETAINED`, `...GMSA=REMOVED`,
`...ACL=REMOVED`, `...WS01_LAPS_VALUES=CLEARED` (ownership-gated to fixture ACEs
being present), `...WORKSTATION=REMOVED`, and `...DIRECTORY_REMOVE=PASS`.

A repeated `apply` should report no changes (`changed=False`) and existing
values (`PRESENT`). `remove` reports schema/KDS `RETAINED`, removes gMSA,
reader/self ACEs, clears WS01 `msLAPS-*` AD backup attributes when fixture ACEs
are present, removes the local account/policy, and leaves the forest bootstrap
state intact.

## Learner-level acceptance to perform manually

Use `samwell.tarly` (password `Heartsbane`) as the authorized reader and a
different low-privilege NORTH user such as `rickon.stark` as the unauthorized
control.

### gMSA path

From Kali with NetExec, use the approved gMSA enumeration/retrieval module:

```bash
nxc ldap winterfell.north.sevenkingdoms.local \
  -u samwell.tarly -p Heartsbane --gmsa
```

Expected: `gmsa_archive` is enumerable and its managed password can be read by
`samwell.tarly`. Repeat with an unauthorized low-privilege NORTH user and
confirm the `msDS-ManagedPassword` read is denied/no password is returned. The
gMSA is not installed as a service on any host; this fixture is for credential
access, not service execution.

### Windows LAPS path

On WS01 (or another host with native Windows LAPS cmdlets), from a session
authenticated as `samwell.tarly`, run:

```powershell
Get-LAPSADPassword -Identity WS01 `
  -Credential (Get-Credential 'NORTH\samwell.tarly') `
  -DecryptionCredential (Get-Credential 'NORTH\samwell.tarly') `
  -AsPlainText
```

Expected: source `EncryptedPassword`, decryption status `Success`, account
`lapsadmin`, a 20-character password. As `lapsadmin`, authenticate locally on
WS01 to confirm the decrypted password works. Repeat the retrieval as an
unauthorized low-privilege user and confirm it fails/returns no plaintext.

## Evidence boundary

The offline tests check source contracts, manifest/hook invariants, script
syntax, exact ACE/schema design, ownership guards, and documentation. They do
not prove live lab application, decryption, or learner tooling behavior. Record
live apply/validate/remove output and actual authorized/unauthorized retrieval
results separately. Removal is considered complete only when the fixture-owned
gMSA, WS01 ACEs, LAPS policy, local `lapsadmin` account, and WS01 msLAPS
attributes are gone while the forest schema and KDS root key remain.
