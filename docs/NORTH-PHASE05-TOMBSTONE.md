# NORTH Phase 05 — Deleted Object Enumeration and Reanimate Tombstones Abuse

**Status:** opt-in PR fixture; live guest acceptance still pending. No part of this is automatically installed by standard NORTH provisioning.

## Attacking storyline

Rickon is a normal domain user. He enumerates groups, discovers a delegated recovery group, enumerates a recently deleted user, then uses the delegated Reanimate Tombstones right to restore that user. The restored identity only becomes useful after separately resetting its password, enabling it, and proving successful authentication.

The fixture uses the existing NORTH child domain, WINTERFELL (dc02 / 10.4.10.11). It must never run on KINGSLANDING, PURPLE or another host.

- Operator group: NORTH Archive Recovery Operators (sAMAccountName NK-Archive-Recovery); its only member is Rickon.
- Isolated OU: OU=Archive Recovery Training,DC=north,DC=sevenkingdoms,DC=local.
- Deleted training user: archive.trainee (Mira Reed).
- Owner state: C:\ProgramData\Kingdoms\north-phase05-tombstone-owner.json, recording the exact fixture GUID.
- Mode: classic tombstones only; refuse when AD Recycle Bin is enabled.

## Exact permissions deliberately misconfigured

1. ListChildren + ReadProperty on CN=Deleted Objects in NORTH for the training group.
2. Reanimate-Tombstones extended right (GUID 45ec5156-db7e-47bb-b53f-dbeb2d03c40f) on the NORTH domain naming-context root.
3. CreateChild for the user class on the dedicated OU.
4. GenericAll **inherited only to descendant user objects within that OU**, permitting the newly restored training identity's password to be reset and account enabled.

This does not make Rickon Domain Admin, and does not provide GenericAll over existing accounts or groups outside the training OU. The reanimation right is domain-root scoped, so it remains a deliberate risk in this isolated lab. Do not copy these delegations into production.

The deleted training account is NOT added to the regular user list in ad/NORTH/data/config.json, because the default provisioning role would recreate it.

## One-command end-to-end acceptance

From the checkout on the feature branch, with the established NORTH Ansible and VMware inventories:

    cd "$HOME/kingdoms-topic20-interactive-pilot" && ansible-playbook -i ad/NORTH/data/inventory -i ad/NORTH/providers/vmware/inventory ansible/north-phase05-tombstone.yml -e "north_tombstone_action=accept north_tombstone_execute=true"

The single acceptance action runs: preflight, idempotent install, read-only validation as Rickon, restoration as Rickon, password reset and account enablement as Rickon, authentication as the restored identity, and automated re-deletion of the same owned GUID.

The same playbook supports targeted actions via the two extra-vars: preflight, install, validate, exercise, reset and remove. All directory-changing actions require north_tombstone_execute=true. The default action is read-only preflight.

The playbook uses existing NORTH domain credentials from the checked-out config without printing them. It runs only on dc02 (WINTERFELL) and fails closed if the target or optional-feature state differs.

## Student Linux demonstration (05 — Read the Ravens)

Begin with authenticated user/group enumeration and identify the recovery operators. Read the ACLs of the domain root, Deleted Objects container and training OU. Explain why reading a deleted object is different from having the Reanimate-Tombstones extended right.

Use the LDAP show-deleted control after the fixture has been installed:

    ldapsearch -x -H ldap://winterfell.north.sevenkingdoms.local -D 'rickon.stark@north.sevenkingdoms.local' -W -E '1.2.840.113556.1.4.417' -b 'CN=Deleted Objects,DC=north,DC=sevenkingdoms,DC=local' '(isDeleted=TRUE)' distinguishedName sAMAccountName lastKnownParent whenChanged

Select the exact deleted training user. The existing source guides include bloodyAD set restore, but its compatibility with **classic tombstones** must be proven against this deployed fixture before using it as a guaranteed student command.

A restoration is not a new working credential until the actor also sets an authorized replacement password, enables the restored user, and validates authentication. The acceptance action proves those individual steps using the Windows AD cmdlets with Rickon's credential.

## Student Windows demonstration (06 — Walk the Halls)

Use ADModule and PowerView to enumerate the same group, ACLs and deleted object. For example, the following read-only query shows the relevant deleted users:

    Get-ADObject -Filter 'isDeleted -eq $true -and ObjectClass -eq "user"' -IncludeDeletedObjects -Server winterfell.north.sevenkingdoms.local -Properties lastKnownParent,whenChanged | Select-Object Name,ObjectGUID,lastKnownParent,whenChanged

For restoration, use the actual returned GUID in the current NORTH deployment, with Rickon's delegated credential, **not an elevated administrator session**. The official ADModule cmdlet is Restore-ADObject with the TargetPath of the training OU. Only run it within the exercise, because it modifies directory state.

## Acceptance and rollback contract

Acceptance must prove all of the following: correct target/domain; classic-tombstone mode; exactly one owned deleted user; four matching ACEs; Rickon as sole recovery group member; Rickon not a member of Domain Admins/Enterprise Admins/Administrators; readable deleted object as Rickon; successful restore as Rickon; reset and enable under the scoped inherited ACE; new-account authentication; and re-deletion of the same GUID.

To reset after a student attempt, use the same playbook with action=reset and execute=true. To remove the installation, use action=remove and execute=true. Removal takes back only the exact ACEs delegated to the owned training group, removes that group, removes the now-empty training OU, and deletes its local owner manifest. It deliberately does NOT purge retained tombstones. An administrator may still see the deleted training user until normal garbage collection.

**Live-validation caveats:** the Deleted Objects container is protected. If the provisioner cannot modify its DACL, the script fails instead of silently taking ownership. The complete scenario may require adjustment for actual restore inheritance and directory replication timing. Do not declare success until the single acceptance action passes on a fresh instance.

Reference specifications: Microsoft Restoring Deleted Objects, MS-ADTS Undelete Security Considerations, Let nonadministrators view deleted objects, and Restore-ADObject.
