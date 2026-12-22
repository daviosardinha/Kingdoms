# NORTH Phase 05/06 — GPP credential-discovery fixture

**Scope:** NORTH only, on WINTERFELL (`GOAD-DC02`, `north.sevenkingdoms.local`).

**Status:** Provisioning and source contract implemented. Live learner-level
acceptance (Module 05 Linux/Kali and Module 06 Windows paths) is pending the
operator's manual test. This does not complete Phase 05/06 curriculum
acceptance; it provides a positive fixture for approved objective 24, Group
Policy Preferences (GPP).

## What is provisioned

- One GPO named `Kingdoms - Phase 05-06 - Legacy Admin Policy` in
  `north.sevenkingdoms.local`.
- A machine-side preference file at:

  ```text
  C:\Windows\SYSVOL\domain\Policies\{GUID}\Machine\Preferences\Groups\Groups.xml
  ```

  accessible through the normal `SYSVOL` share.

- A Groups preference entry for the fictional local account `vulnerable_admin`
  with a deterministic `cpassword` that decrypts to the synthetic lab password
  `Heartsbane2026`.
- The GPO is intentionally **unlinked**. No local account, domain account,
  group membership, or logon right is created. The recovered plaintext is a
  stale legacy secret, not a valid credential anywhere in NORTH.

The known-answer pair is:

```text
plaintext:  Heartsbane2026
cpassword:  K7QxMZTcQCb6tcaUt149GOpteC5vdk1m9fclrVml/zA=
```

The cpassword uses the public Microsoft Group Policy Preferences AES key
(AES-256-CBC, zero IV, UTF-16LE plaintext with PKCS#7 padding, base64 encoded).
The fixture does not register Group Policy Preferences client-side extension
metadata and does not bump the policy version because it is never linked or
applied to a guest.

## Automatic provisioning on fresh NORTH installs

The fixture is applied during the existing `ansible/phase01.yml` playbook via
the NORTH-only role `ansible/roles/phase05_06/gpp`:

- the 21-play NORTH install manifest in `playbooks.yml` is unchanged;
- GOAD profiles skip the hook and are unaffected;
- `ad/NORTH/data/config.json` is unchanged;
- the existing Phase 01 GPOs and their link orders on the Domain Controllers
  OU are untouched.

The role guards that it is running on WINTERFELL in
`north.sevenkingdoms.local`, uses explicit `-Domain` and `-Server` parameters,
is idempotent, supports Ansible check mode, and refuses to modify or remove a
GPO of the same name unless it carries the Kingdoms fixture ownership comment
and (when present) the owned `Groups.xml` content.

## Managing an existing NORTH instance

Run from the repository root on the VMware host with the NORTH inventories.
`validate` is read-only. `apply` and `remove` require `north_gpp_confirm=true`.

```bash
export ANSIBLE_CONFIG="$PWD/ansible/ansible.cfg"
"$HOME/.goad/.venv/bin/ansible-playbook" \
  -i ad/NORTH/data/inventory \
  -i ad/NORTH/providers/vmware/inventory \
  ansible/north-phase05-06-gpp.yml \
  --limit dc02 \
  -e north_gpp_action=validate
```

Apply the fixture to an existing instance (for example, to test this branch
without rebuilding the lab):

```bash
export ANSIBLE_CONFIG="$PWD/ansible/ansible.cfg"
"$HOME/.goad/.venv/bin/ansible-playbook" \
  -i ad/NORTH/data/inventory \
  -i ad/NORTH/providers/vmware/inventory \
  ansible/north-phase05-06-gpp.yml \
  --limit dc02 \
  -e north_gpp_action=apply \
  -e north_gpp_confirm=true
```

Remove only the owned fixture GPO:

```bash
export ANSIBLE_CONFIG="$PWD/ansible/ansible.cfg"
"$HOME/.goad/.venv/bin/ansible-playbook" \
  -i ad/NORTH/data/inventory \
  -i ad/NORTH/providers/vmware/inventory \
  ansible/north-phase05-06-gpp.yml \
  --limit dc02 \
  -e north_gpp_action=remove \
  -e north_gpp_confirm=true
```

Expected markers:

```text
NORTH_PHASE05_06_GPP=APPLIED gpo=Kingdoms - Phase 05-06 - Legacy Admin Policy id={GUID} changed=True
NORTH_PHASE05_06_GPP_GPO=Kingdoms - Phase 05-06 - Legacy Admin Policy
NORTH_PHASE05_06_GPP_ID={GUID}
NORTH_PHASE05_06_GPP_LINKED=False
NORTH_PHASE05_06_GPP_ACCOUNT=vulnerable_admin
NORTH_PHASE05_06_GPP_KNOWN_ANSWER=True
NORTH_PHASE05_06_GPP=PASS
```

`changed=False` on a repeated `apply` is expected. `validate` fails if the GPO
is absent, linked, drifted, or fails the known-answer decryption check.

## Learner-level acceptance to perform manually

The fixture is readable by authenticated domain users through SYSVOL; no
WINTERFELL administrator membership is required. WINTERFELL requires SMB
signing, so the student Kali tooling must support SMB signing (NetExec and
Impacket do). Use an existing low-privilege NORTH account such as
`north\rickon.stark` as the authenticated enumerator. The account named inside
`Groups.xml` is a separate fictional local account and is not created.

### Module 05 — Linux/Kali path

For example, using NetExec and a local GPP decrypt helper:

```bash
nxc smb winterfell.north.sevenkingdoms.local \
  -u 'rickon.stark' -p '<rickon-password>' \
  -M gpp_password

nxc smb winterfell.north.sevenkingdoms.local \
  -u 'rickon.stark' -p '<rickon-password>' \
  -M spider_plus -o DOWNLOAD_FLAG=True

grep -r "cpassword" ~/.nxc/modules/nxc_spider_plus/10.4.10.11/SYSVOL

python3 gpp-decrypt.py -c 'K7QxMZTcQCb6tcaUt149GOpteC5vdk1m9fclrVml/zA='
```

Expected decrypted value: `Heartsbane2026`.

### Module 06 — Windows path

From an authenticated Windows session (for example WS01 as
`north\rickon.stark`), read the XML from
`\\winterfell.north.sevenkingdoms.local\SYSVOL\north.sevenkingdoms.local\Policies\{GUID}\Machine\Preferences\Groups\Groups.xml`
and decrypt `cpassword` with a PowerShell AES helper implementing the public
GPP algorithm above. The fixture needs no local account to exist.

Note: the existing Phase 05/06 prerequisite review records that WS01 does not
have native RSAT/GroupPolicy modules. A Module 06 path that uses `Get-GPO` or
other GroupPolicy cmdlets needs RSAT or a separate management workstation;
SMB/PowerShell reads and local AES decryption work without RSAT.

## Evidence boundary

The fixture demonstrates GPP credential discovery and decryption only. It does
not prove that the recovered password authenticates, does not create a local
account, and does not make the fixture GPO apply to any computer. Do not link
it to an OU. If a later lesson needs a live account, design and validate that
as a separate, reversible fixture with explicit cleanup.
