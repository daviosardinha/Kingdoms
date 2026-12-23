# NORTH Phase 08 — delegation abuse fixture

**Scope:** NORTH only, using `WS01$` (`10.4.10.31`), `WINTERFELL$`
(`winterfell.north.sevenkingdoms.local`, `10.4.10.11`), and the low-privilege
NORTH user `arya.stark`. The existing constrained-delegation configuration
(`jon.snow` → `CIFS/winterfell`; `CASTELBLACK$` → `HTTP/winterfell`) and the
parent-domain/delegation configuration are unchanged.

**Status:** Implemented, applied to the live NORTH lab on 2026-12-23, and
verified through check-mode, live apply/validate/idempotence/remove/re-apply,
actual `arya.stark` RBCD attribute write/read/flush, and exercise-mode health
validation. The fixture is seeded automatically on fresh NORTH installs
through `ansible/phase01.yml`.

### Live verification record (2026-12-23)

On `cd34fb-north-vmware` (mode `exercise`; no network change), the operator
playbook produced:

- check mode: `WS01_UNCONSTRAINED=WOULD_APPLY`,
  `RBCD_ACL=WOULD_APPLY`, `NORTH_PHASE08_DELEGATION=PASS` with no AD change;
- first apply: `WS01_UNCONSTRAINED=APPLIED`, `RBCD_ACL=APPLIED`,
  `NORTH_PHASE08_DELEGATION=PASS`;
- repeated apply and validate: both components `PRESENT`,
  `NORTH_PHASE08_DELEGATION=PASS`, `changed=0`;
- remove: both components `REMOVED`, `NORTH_PHASE08_DELEGATION_REMOVE=PASS`;
- final re-apply and validate: both components `PRESENT`,
  `NORTH_PHASE08_DELEGATION=PASS`, `changed=0`.

Live directory checks confirmed:

- `WS01$`: description
  `Kingdoms NORTH Phase 08 delegation fixture; unconstrained=WS01`,
  `userAccountControl=528384` (baseline `4096` plus `0x80000`
  `TRUSTED_FOR_DELEGATION`), `TrustedToAuthForDelegation=False`;
- `WINTERFELL$`: description
  `Kingdoms NORTH Phase 08 delegation fixture; rbcd-writer=arya.stark`,
  one explicit Allow ACE for `arya.stark`'s SID with `WriteProperty` on
  `3f78c3e5-f79a-46bd-a0b8-9d18116ddc79`; total explicit ACE count increased
  from 46 to 47, then returned to 46 on remove;
- `nxc ldap ... --find-delegation` showed `jon.snow` constrained with protocol
  transition, `CASTELBLACK$` constrained, and `WS01$` unconstrained while the
  fixture was applied; after remove only the two original constrained rows
  remained;
- `impacket-rbcd` authenticated as `NORTH/arya.stark:Needle` successfully wrote
  `msDS-AllowedToActOnBehalfOfOtherIdentity` on `WINTERFELL$` (descriptor
  naming `arya.stark`), read it back, and flushed it to empty; the attribute
  remained empty afterwards;
- after remove: `WS01$` returned to `userAccountControl=4096`,
  `TrustedForDelegation=False`, empty description; `WINTERFELL$` description
  was empty and its explicit ACE count returned to 46 with zero explicit
  `arya.stark` ACEs;
- `ansible/north-exercise-health-readonly.yml` reported
  `NORTH_EXERCISE_AD_HEALTH=PASS` for WINTERFELL, CASTELBLACK, and WS01 in
  exercise mode, and the pushed fixture ended applied for Module 08.

This fixture makes the two remaining delegation-abuse paths usable for a
**NORTH-domain/DC objective with no network changes**:

| Delegation type | NORTH target | Fixture / existing configuration | Learner prerequisite |
|---|---|---|---|
| Constrained with protocol transition | `WINTERFELL` / `CIFS/winterfell` | Existing `jon.snow` configuration (unchanged) | Compromise `jon.snow` (Kerberoasting path) |
| Unconstrained | `WINTERFELL$` via capture host `WS01$` | **Added:** `WS01$` `TrustedForDelegation=True` | Local privilege escalation/administrative execution on WS01 (Module 04) |
| RBCD | `WINTERFELL$` | **Added:** `arya.stark` write ACE on `msDS-AllowedToActOnBehalfOfOtherIdentity`; MAQ=`10` already exists | `arya.stark` credential (`Needle`) from the CASTELBLACK share |

`arya.stark` is the chosen low-privilege RBCD starting principal because her
credential is exposed on `CASTELBLACK` in `C:\shares\all\arya.txt`, she is a
regular member of `Stark` only, and GOAD Part 9's RBCD example starts from a
low-privilege user's existing writable target. The NORTH fixture grants only
the object-scoped RBCD attribute write permission needed for the attack rather
than broad `GenericAll`/`GenericWrite` rights.

## What is provisioned

### 1. WS01$ unconstrained delegation

On `CN=WS01,CN=Computers,DC=north,DC=sevenkingdoms,DC=local`:

- sets the `TRUSTED_FOR_DELEGATION` bit (`0x80000`) in
  `userAccountControl` via `Set-ADComputer -TrustedForDelegation $true`;
- leaves `TrustedToAuthForDelegation` and all other UAC/SID/ACL values
  unchanged;
- writes the ownership description
  `Kingdoms NORTH Phase 08 delegation fixture; unconstrained=WS01`.

`WS01$` is intentionally **not** a Domain Controller. Running ticket
monitoring/coercion on `WS01$` after Module 04 local privilege escalation lets
the learner capture the authentication of a coerced NORTH DC/privileged
principal (for example `WINTERFELL$`) and use that ticket against the NORTH
domain, rather than merely escalating to WS01 itself. No router/NAT/vmnet
changes are involved; all traffic stays in `10.4.10.0/24`.

### 2. WINTERFELL$ RBCD write ACE for arya.stark

On `CN=WINTERFELL,OU=Domain Controllers,DC=north,DC=sevenkingdoms,DC=local`:

- adds exactly one explicit Allow ACE for `arya.stark`'s SID with:
  - `ActiveDirectoryRights = WriteProperty`;
  - `ObjectType = 3f78c3e5-f79a-46bd-a0b8-9d18116ddc79`
    (`msDS-AllowedToActOnBehalfOfOtherIdentity`);
  - `InheritanceType = None`;
  - `InheritedObjectType = 00000000-0000-0000-0000-000000000000`.
- writes the ownership description
  `Kingdoms NORTH Phase 08 delegation fixture; rbcd-writer=arya.stark`.

This grants **only** the ability to update the RBCD attribute on the NORTH DC
computer object. It does not add `GenericAll`, `GenericWrite`, broad `Users`
rights, or a pre-populated delegation descriptor; it does not modify the
existing inherited `SELF` RBCD rights or any Phase 03 WS01 baseline.

The attacker can therefore use `arya.stark` with the existing
`ms-DS-MachineAccountQuota=10` to create a controlled machine account, write an
RBCD descriptor naming that account on `WINTERFELL$`, request S4U2Self/S4U2Proxy
service tickets, and reach the NORTH DC as an impersonated privileged user.

## Ownership and rollback guard

The fixture owns only state carrying its exact markers. Apply refuses to modify
a computer object with an unexpected description or pre-existing unowned
delegation/ACE state. Remove refuses to clear an unowned unconstrained flag or
`arya.stark` ACE and removes only the exact fixture ACE, exact `WS01$` UAC flag,
and exact descriptions. It also clears any partial fixture state when its own
description marker is present.

Repeated `apply` reports `PRESENT` with no changes. `validate` is read-only and
fails when either fixture component is absent or malformed. Remove does **not**
touch the existing `jon.snow`/`CASTELBLACK$` constrained delegation, domain
MAQ, parent-domain ACLs, or any delegation descriptor (`msDS-AllowedToActOn...`
value) that a learner later sets.

## Automatic provisioning on fresh NORTH installs

The fixture is applied during the existing `ansible/phase01.yml` playbook via
the NORTH-only role `ansible/roles/phase08/delegation`:

- the 21-play NORTH install manifest in `playbooks.yml` is unchanged;
- GOAD profiles skip the hook and are unaffected;
- `ad/NORTH/data/config.json`, upstream `ad/GOAD` scripts/roles, and network
  policy are unchanged;
- the role runs only on WINTERFELL (`dc02`) and uses the NORTH domain
  administrator.

## Managing an existing NORTH instance

Run from the repository root on the VMware host with the NORTH inventories.
`validate` is read-only. `apply` and `remove` require
`north_delegation_confirm=true`.

```bash
export ANSIBLE_CONFIG="$PWD/ansible/ansible.cfg"
"$HOME/.goad/.venv/bin/ansible-playbook" \
  -i ad/NORTH/data/inventory \
  -i ad/NORTH/providers/vmware/inventory \
  ansible/north-phase08-delegation.yml \
  -e north_delegation_action=validate
```

Apply or remove the fixture on an existing instance:

```bash
export ANSIBLE_CONFIG="$PWD/ansible/ansible.cfg"
"$HOME/.goad/.venv/bin/ansible-playbook" \
  -i ad/NORTH/data/inventory \
  -i ad/NORTH/providers/vmware/inventory \
  ansible/north-phase08-delegation.yml \
  -e north_delegation_action=apply \
  -e north_delegation_confirm=true

export ANSIBLE_CONFIG="$PWD/ansible/ansible.cfg"
"$HOME/.goad/.venv/bin/ansible-playbook" \
  -i ad/NORTH/data/inventory \
  -i ad/NORTH/providers/vmware/inventory \
  ansible/north-phase08-delegation.yml \
  -e north_delegation_action=remove \
  -e north_delegation_confirm=true
```

Expected apply/validate markers:

```text
NORTH_PHASE08_DELEGATION_WS01_UNCONSTRAINED=PRESENT (or APPLIED)
NORTH_PHASE08_DELEGATION_RBCD_ACL=PRESENT (or APPLIED)
NORTH_PHASE08_DELEGATION_WS01_DN=CN=WS01,CN=Computers,DC=north,DC=sevenkingdoms,DC=local
NORTH_PHASE08_DELEGATION_RBCD_PRINCIPAL=arya.stark
NORTH_PHASE08_DELEGATION_RBCD_ATTRIBUTE_GUID=3f78c3e5-f79a-46bd-a0b8-9d18116ddc79
NORTH_PHASE08_DELEGATION_TARGET=WINTERFELL$
NORTH_PHASE08_DELEGATION=PASS
```

Expected removal markers:

```text
NORTH_PHASE08_DELEGATION_WS01_UNCONSTRAINED=REMOVED (or ABSENT)
NORTH_PHASE08_DELEGATION_RBCD_ACL=REMOVED (or ABSENT)
NORTH_PHASE08_DELEGATION_REMOVE=PASS
```

Check-mode runs report `WOULD_APPLY`/`WOULD_REMOVE` without changing AD.

## Learner-level acceptance to perform manually

### Unconstrained path (WS01$ capture → NORTH DC)

1. Start from the Module 04 local privilege escalation on WS01, or an
   administrative/SYSTEM session on WS01.
2. Run the approved delegation lesson tooling on WS01 to monitor for
   unconstrained delegation tickets.
3. Coerce `WINTERFELL` to authenticate to WS01 (the exact coercion tool is the
   lesson's choice, for example PrinterBug/PetitPotam-family tooling).
4. Confirm a TGT for `WINTERFELL$` is captured, convert it to a usable ticket
   cache, and use it against the NORTH domain (for example DCSync against
   `winterfell.north.sevenkingdoms.local`).
5. Confirm evidence is limited to the controlled lab and clean up captured
   tickets/state after the lesson.

### RBCD path (arya.stark → WINTERFELL$)

1. Retrieve `arya.stark`'s password `Needle` from the CASTELBLACK share
   (`\\castelblack\all\arya.txt` in the learner path).
2. Using `arya.stark`, create a controlled machine account (MAQ=`10`).
3. Write an RBCD descriptor on `WINTERFELL$` referencing that machine account
   (for example `impacket-rbcd -delegate-from <machine>$ -delegate-to
   'WINTERFELL$' -action write` with NORTH credentials).
4. Request S4U2Self/S4U2Proxy tickets for a privileged user to
   `CIFS/winterfell` and verify authorized DC access/DCSync.
5. Confirm the only AD change required for the fixture is the scoped ACE; use
   the fixture's `remove` action only when the lesson is being retired, not
   during learner runtime.

## Evidence boundary

Offline tests verify script syntax, hook scope, exact ACE/flag/marker design,
ownership guards, and documentation. Live apply/validate/remove output and
actual authorized/unauthorized behavior must be recorded separately. Removal is
complete only when the `WS01$` TrustedForDelegation bit and description marker
are absent and the `arya.stark` ACE and WINTERFELL description marker are
absent, while constrained delegation and parent-domain state remain unchanged.
