# NORTH Phase 05/06 prerequisite review

## Scope and evidence boundary

Read-only review of existing provisioning and administrative evidence. This document covers all 47 curriculum objective identifiers without asserting that all practical demonstrations are configured. It does not validate exploitable conditions, enumerate attack paths, collect credentials, or change the lab. Existing learner-level acceptance statuses remain unchanged. No Notion updates.

Reviewed preflight branch checkpoint: 52ac5ee853bb988b5607f0f58fb12c4349877c91. The earlier WS01 baseline PR #125 remains a separate workstream; operator reported its syntax and runtime checks passed with zero changes, but native RSAT and the teaching folder are absent. No new workstation work is required by this review.

## Source-level findings

| Source | Finding | Limit |
|---|---|---|
| `ad/NORTH/data/inventory` (blob 25d831f08dab8ecc12bbd96ae953ab2c156d1d4b) | Four domain guests assigned; member server and workstation groups populated. | Assignment does not certify runtime access. |
| Same inventory | ADCS and MSSQL groups populated. | Ordinary role assignments, not evidence of vulnerable configurations. |
| Same inventory | All three LAPS groups empty; custom certificate template group empty. | No active hosts in these groups; other provisioning routes not comprehensively reviewed. |
| `ansible/main.yml` (blob 73a07610815638caa601870d80b5334a141b711d) | Imports ordinary domain setup, membership, trust, data, managed service account, LAPS and ADCS playbooks. | Imports alone are not proof that particular data-dependent tasks execute. |
| `ansible/adcs.yml` (blob d9ae9bcbbeeed95535fb341f0d9d92c288b9f760) | Separate ordinary CA and custom template inventory targets. | Registered templates and published templates are different evidence. |
| `ansible/laps.yml` (blob 361363d70bb83a7f7088ea708e35c1af5f02dd7e) | Targets LAPS-specific inventory groups. | No active NORTH group assignments in reviewed inventory. |

Earlier operator reports: 15 successful administrative tasks, zero changes/failures/unreachable hosts on the inspected targets; 6/6 standard Kali clients; local inbound replication recovery. See [curriculum acceptance](NORTH_PHASE05_06_CURRICULUM_ACCEPTANCE.md) and [incident record](NORTH_RUNTIME_INCIDENT_2026-12-12.md). KINGSLANDING direct management excluded from that run. No new runtime tests performed for this PR. No upstream commit comparison performed.

## Per-objective educational prerequisite matrix

STANDARD means ordinary AD behavior can be explained without a special fixture; FOUNDATION means ordinary supporting service or policy evidence exists; UNVERIFIED means no independent lesson-specific evidence; ABSENT IN PRIOR INVENTORY means a relevant feature or object was not observed; PARTIAL means limited evidence or pending closing checkpoint. None means a practical PASS.

| ID | Approved objective | Prerequisite status | Evidence or limitation |
|---|---|---|---|
| 01 | Introduction to Authenticated Domain Enumeration | STANDARD | Directory infrastructure and prior authentication acceptance. |
| 02 | NTLM and Kerberos Authentication | FOUNDATION | KDC service running; protocol-specific learner evidence pending. |
| 03 | LDAP, LDAPS and Global Catalog | FOUNDATION | Directory service running; LDAP, LDAPS and GC interfaces not separately certified. |
| 04 | LDAP Filters and Active Directory Attributes | STANDARD | Normal directory concept; no special configuration necessary to explain it. |
| 05 | Domain and Forest Enumeration | STANDARD | Existing parent-child topology documented. |
| 06 | Domain User Enumeration | STANDARD | Normal directory concept; no special configuration necessary to explain it. |
| 07 | Sensitive Information in User Attributes | UNVERIFIED | No independent lesson-specific evidence collected. |
| 08 | Domain Group Enumeration | STANDARD | Normal directory concept; no special configuration necessary to explain it. |
| 09 | Nested Group Membership Enumeration | STANDARD | Normal directory concept; no special configuration necessary to explain it. |
| 10 | Privileged Groups and Protected Users | UNVERIFIED | No independent lesson-specific evidence collected. |
| 11 | UserAccountControl Enumeration | STANDARD | Normal directory concept; no special configuration necessary to explain it. |
| 12 | Domain Password Policy and FGPP Enumeration | FOUNDATION | Default policy inspected by operator; no fine-grained policies returned. |
| 13 | Stale and Inactive Account Enumeration | STANDARD | Normal directory concept; no special configuration necessary to explain it. |
| 14 | Tombstone and Deleted Object Enumeration | UNVERIFIED | No independent lesson-specific evidence collected. |
| 15 | Domain Computer Enumeration | STANDARD | Normal directory concept; no special configuration necessary to explain it. |
| 16 | Domain Controller and FSMO Enumeration | STANDARD | Normal directory concept; no special configuration necessary to explain it. |
| 17 | Active Directory Integrated DNS Enumeration | STANDARD | DNS service running on inspected DC. |
| 18 | Organizational Unit Enumeration | STANDARD | Normal directory concept; no special configuration necessary to explain it. |
| 19 | Domain Trust Enumeration | STANDARD | Parent-child topology and prior trust acceptance documented. |
| 20 | SMB Signing and LDAP Security Enumeration | UNVERIFIED | No independent lesson-specific evidence collected. |
| 21 | Authenticated SMB and RPC Enumeration | FOUNDATION | Server and Netlogon services running; protocol-specific access unverified. |
| 22 | SMB Share Enumeration | FOUNDATION | SMB service running; lesson-level resource visibility unverified. |
| 23 | SYSVOL and NETLOGON Enumeration | FOUNDATION | Netlogon service running; lesson-level access unverified. |
| 24 | Group Policy Preferences (GPP) | UNVERIFIED | No independent lesson-specific evidence collected. |
| 25 | MSSQL Enumeration | FOUNDATION | SQL role assigned; SQL Express service running. |
| 26 | Remote Access and Service Enumeration | FOUNDATION | Ordinary domain service availability recorded; access under learner context not certified. |
| 27 | Local Administrator Enumeration | UNVERIFIED | No independent lesson-specific evidence collected. |
| 28 | User Session Enumeration | UNVERIFIED | No independent lesson-specific evidence collected. |
| 29 | Service Account and SPN Enumeration | FOUNDATION | KDC service running; no account-specific review in this assessment. |
| 30 | AS-REP Roasting Fundamentals | UNVERIFIED | No independent lesson-specific evidence collected. |
| 31 | Kerberoasting Fundamentals | UNVERIFIED | No independent lesson-specific evidence collected. |
| 32 | Kerberos Encryption Types | FOUNDATION | KDC service running; encryption-specific evidence not collected. |
| 33 | Unconstrained Delegation Enumeration | UNVERIFIED | No independent lesson-specific evidence collected. |
| 34 | Constrained Delegation Enumeration | UNVERIFIED | No independent lesson-specific evidence collected. |
| 35 | Resource-Based Constrained Delegation Enumeration | UNVERIFIED | No independent lesson-specific evidence collected. |
| 36 | Machine Account Quota (MAQ) | UNVERIFIED | No independent lesson-specific evidence collected. |
| 37 | LAPS Enumeration | ABSENT IN PRIOR INVENTORY | All three LAPS groups empty; previous schema inventory did not detect either marker. |
| 38 | gMSA Enumeration | ABSENT IN PRIOR INVENTORY | Previous administrative count in NORTH child domain was zero. Installer import alone does not establish object presence. |
| 39 | ACL and ACE Enumeration | STANDARD | Normal directory concept; no special configuration necessary to explain it. |
| 40 | Object Ownership and Permission Inheritance | STANDARD | Normal directory concept; no special configuration necessary to explain it. |
| 41 | AdminSDHolder and Protected Objects | STANDARD | Normal directory concept; no special configuration necessary to explain it. |
| 42 | Group Policy Object (GPO) Enumeration | STANDARD | Normal directory concept; no special configuration necessary to explain it. |
| 43 | Directory Replication Permissions | UNVERIFIED | No independent lesson-specific evidence collected. |
| 44 | Key Credential Link and Shadow Credentials Fundamentals | UNVERIFIED | No independent lesson-specific evidence collected. |
| 45 | ADCS Enumeration | PARTIAL | CA role assigned; one enterprise registration observed. Runtime CA service not verified. |
| 46 | Certificate Template Enumeration | PARTIAL | Custom template role group empty; 33 registrations observed. Publication not established. |
| 47 | Consolidating and Validating Enumeration Results | PARTIAL | Closing lesson/checkpoint requires manual acceptance. |

Totals: 17 STANDARD, 10 FOUNDATION, 15 UNVERIFIED, 2 ABSENT IN PRIOR INVENTORY, 3 PARTIAL. The 47 identifiers were checked for completeness and uniqueness against the existing acceptance document. These classifications are provisional educational assessments, not evidence that 27 lessons have passed.

## Next acceptance decisions

Review the two missing technology prerequisites and the distinction between ordinary behavior and positive teaching examples. Separately decide how deleted-object lifecycle, protected identities and the closing checkpoint should be taught. Use existing administrative records for ordinary service availability instead of repeating successful diagnostics. Review certificate service availability and template publication through the established administrative procedure only if independently required. Keep Windows tooling and lifecycle reliability as separate workstreams.

For the manual course walkthrough, record approved non-sensitive observations and interpretation per objective. Do not equate missing configuration evidence with a confirmed absence or a runtime defect. Full curriculum acceptance is not established by this PR.

No provisioning, guest, router, protection, snapshot, main branch or course changes.

## Executable administrative validation

The companion playbook `ansible/north-directory-admin-prerequisites.yml` adds new observations on WINTERFELL only, without re-running WS01 baseline work. It checks the expected identity and naming context, ordinary domain and forest metadata, aggregate object counts, standard domain shares, AD-integrated DNS, local directory listeners and aggregate registered certificate publication metadata. No account-specific security properties, secrets, privilege relationships or vulnerability tests are included.

Run from the review branch with the existing NORTH inventory and Ansible configuration:

```bash
export ANSIBLE_CONFIG="$PWD/ansible/ansible.cfg"
"$HOME/.goad/.venv/bin/ansible-playbook" -i ad/NORTH/data/inventory -i ad/NORTH/providers/vmware/inventory ansible/north-directory-admin-prerequisites.yml --syntax-check
"$HOME/.goad/.venv/bin/ansible-playbook" -i ad/NORTH/data/inventory -i ad/NORTH/providers/vmware/inventory ansible/north-directory-admin-prerequisites.yml --limit dc02
```

Record actual output. OBSERVED means a query returned metadata, not necessarily a positive result. UNVERIFIED means a query failed and is not evidence of absence. A listening local port is not a successful TLS negotiation or learner connection. Published-template references are directory metadata, not evidence of a live CA or enrollment authorization. Successful execution does not constitute a 47-objective practical acceptance test.

No runtime or Ansible syntax execution was available to the repository reviewer; operator validation is pending. Do not merge on the basis of the source review alone.


## Operator execution evidence (2026-12-12 20:23 UTC)

The operator ran the companion playbook at checkpoint 8eccbaa6f6a34a69610afb0b499cf3323e2537f4. Ansible syntax check succeeded. Runtime recap: dc02 ok=2, changed=0, unreachable=0, failed=0, skipped=0, rescued=0, ignored=0. All eleven administrative observation sections returned OBSERVED. These are operator-reported results, not an independently executed reviewer test.

| Administrative observation | Actual result |
|---|---|
| Expected identity and domain context | WINTERFELL; expected child domain confirmed |
| Domain and forest functional levels | Windows Server 2016 |
| Forest domain count | 2 |
| Global Catalog | Ready |
| FSMO role metadata | All five role assignments reported present |
| Directory objects | 17 users, 47 groups, 3 computers, 1 OU, 5 GPO containers |
| Standard domain shares | SYSVOL and NETLOGON present |
| DNS | Child-domain zone present and AD-integrated |
| Local directory listeners | LDAP, LDAPS, GC and GC TLS listening |
| Certificate registration metadata | 1 registered authority; 11 published-template references, all unique |

Observation timestamp: 2026-12-12T20:23:39.0208289Z.

The earlier prerequisite table is a historical assessment; the results above supersede the corresponding administrative unknowns. Counts are not evidence of particular account properties, permissions or vulnerable relationships. Local listeners do not establish end-to-end TLS or learner access. Certificate publication metadata does not establish CA runtime service health or enrollment authorization. No additional vulnerability validation or practical acceptance is claimed.

Administrative validation of this playbook is complete; no need to rerun it solely to gather the same evidence. Full curriculum acceptance remains pending. No changes to the running lab, Notion or main.

## Topics 37 and 38: proposed secure positive examples

The earlier inventory reported neither LAPS schema marker and zero gMSAs in the child domain. The existing managed-service-account playbook targets DC and member groups; the LAPS playbook targets empty LAPS groups. Do not enable the inherited LAPS playbook merely to demonstrate the feature: its declared workflow includes displaying passwords, which is not appropriate for this administrative example.

Proposed approach (not yet a deployment decision):
- Native Windows LAPS, scoped to a dedicated demonstration workstation policy, encrypted AD backup, restricted authorized password access. Confirm OS support and native module availability. Schema extension is forest-wide and needs an approved forest recovery plan; test on an independent fresh instance first.
- A standard least-privilege gMSA for a dedicated demonstration service, restricted to an explicitly authorized server group. Preserve existing service identities and privileges. Confirm existing KDS root-key inventory before planning any key creation; observe normal replication requirements.
- Demonstrate ordinary feature metadata and authorized versus unauthorized access using sanitized results, without disclosing passwords, key material or modifying security protections.

The confirmed Windows Server 2016 functional levels meet the documented Windows LAPS encryption and gMSA functional-level prerequisites. Actual operating-system capability, KDS readiness and deployment acceptance remain separate checks.

`ansible/north-managed-identity-preflight.yml` is a narrowly scoped, read-only check on WINTERFELL and WS01 for native LAPS module availability and KDS root-key count (no key material returned). Syntax and execution are pending operator validation. It does not configure either feature. No need to repeat the previous directory inventory.

Microsoft references:
- https://learn.microsoft.com/en-us/windows-server/identity/laps/laps-scenarios-windows-server-active-directory
- https://learn.microsoft.com/en-us/windows-server/security/group-managed-service-accounts/getting-started-with-group-managed-service-accounts
- https://learn.microsoft.com/en-us/windows-server/identity/ad-ds/manage/group-managed-service-accounts/group-managed-service-accounts/create-the-key-distribution-services-kds-root-key

No changes to existing guest state, schema, policy, account permissions, service identities, or Notion.

### Operator managed identity preflight (2026-12-12)

Operator screenshot at checkout fbdea5bcf831849ae3a692322d1f1ff0e2f36a83: dc02 and ws01 each ok=2, changed=0, unreachable=0, failed=0. WINTERFELL Server 2019 build 17763 reports no native LAPS module or schema command; WS01 Windows 10 build 19045 reports native LAPS module present. One KDS root key was observed; no key material was reported. Key usability and replication readiness were not checked. The Server 2019 build family supports Windows LAPS with April 11 2023 or later updates per Microsoft; the exact revision and cause of module absence were not established. Do not infer incompatibility or create a duplicate root key. Secure positive examples still require a separately approved isolated deployment and recovery plan. No repeat of this inventory needed. No feature installation or guest changes.

### Independent gMSA example implementation (Topic 38)

Added `ansible/north-gmsa-secure-example-pilot.yml`, a standalone, opt-in staging playbook not imported by the installer. It creates a new disabled gMSA and a dedicated host authorization group containing only the expected member server computer. No service is installed, no elevated group membership is granted, and no existing identity is modified. No root key is created. The account is not a functional service demonstration until separately approved activation and service validation.

Before any write, the playbook requires explicit independent-pilot confirmation, the independently verified existing and pilot domain SIDs (which must differ), correct target identity, a matching pilot domain SID, an existing KDS root key, no object name collisions, and the expected enabled member computer. These safeguards depend on accurate operator-supplied instance identification; they do not prove network isolation or backup readiness. A new independently installed pilot, verified network separation and recovery plan are required. The current running NORTH is not the deployment target. Do not execute live until those conditions are met.

The staging operation is deliberately single-use and refuses existing example names; a partial failure may leave newly created objects. Review such state on the independent pilot rather than automatically deleting or overwriting anything. Syntax and runtime tests have not been performed by the repository reviewer. LAPS remains unchanged. This is a secure ordinary account example, not a vulnerability fixture or practical attack acceptance.

Reference: https://learn.microsoft.com/en-us/windows-server/security/group-managed-service-accounts/getting-started-with-group-managed-service-accounts

### Single-command Kali pilot validation

Run `bash scripts/north-gmsa-pilot-validate.sh` from the review checkout. The wrapper prompts for the independently installed pilot checkout (or accepts its directory as the first argument), syntax-checks both playbooks, obtains the two domain identifiers through Ansible, refuses equal or invalid identifiers, and requires explicit confirmation of independent networking and recovery readiness before any pilot write. It invokes the guarded staging playbook and separate read-back assertion for the newly created disabled account and dedicated host group. Temporary identifier files are restricted to the Kali controller and cleaned up on exit. No manual Windows session required.

The pilot inventories must resolve to the intended independent guest. A second checkout alone does not establish a separate instance. If both inventories resolve to the current NORTH, the identity comparison aborts before staging. Isolation and recovery readiness still require operator confirmation. This command does not create an independent lab, activate a service, or test service authentication. It is intentionally single-use; existing names or a partial previous deployment require review before retrying. Wrapper, syntax and runtime acceptance are pending operator execution.

### Existing-instance disabled gMSA metadata example

The operator approved proceeding on the existing NORTH instance rather than preparing a separate pilot. Added standalone `ansible/north-gmsa-disabled-example.yml` for this narrower purpose. The earlier independent-pilot workflow remains separate and is not required for this example. The new playbook requires explicit authorization and expected WINTERFELL/domain identity, an existing KDS root key, and no existing object-name collisions. It creates a disabled gMSA and an empty dedicated authorization group, deliberately without assigning any computer to the group, installing a service, modifying existing identities or reading managed credentials. A separate task asserts the new object's ordinary metadata and the empty group. Existing objects are never overwritten; a partial failure may leave new objects and requires review before retrying.

Execute only from the verified existing NORTH checkout with its established inventory. Run syntax validation followed by the playbook with `--limit dc02 -e north_example_confirmation=NORTH-DISABLED-GMSA`. No manual Windows session required. This is a staged directory-object demonstration, not functional service authentication or vulnerability acceptance. Reviewer has not executed syntax or runtime tests. No installer integration, LAPS deployment, or Notion change.

### Existing-instance staging failure (2026-12-12)

Operator screenshot at 5bfead1: syntax and authorization checks passed; New-ADServiceAccount failed on dc02 with "Key does not exist", ActiveDirectoryServer:-2146893811. The failed task reported changed=true although the recap counted zero successful changes. New-ADGroup precedes account creation, so a partially created empty group is likely; its presence and account absence require readback. Do not retry the staging playbook unchanged.

Added `ansible/north-gmsa-kds-diagnose.yml` to report existing KDS root-key count, effective-time metadata, supported configuration test results, service status, recent event IDs/timestamps and counts of the two example objects. No secret material or identifiers are emitted. Microsoft documents a replication/convergence window and potential issues when replacing root keys. Do not create, backdate, delete or replace a root key as a speculative fix. No remediation or cleanup executed. Syntax and runtime of diagnostic pending operator execution.

References: https://learn.microsoft.com/en-us/windows-server/security/group-managed-service-accounts/create-the-key-distribution-services-kds-root-key and https://learn.microsoft.com/en-us/powershell/module/kds/test-kdsrootkey

### Upstream source-first comparison (2026-12-12)

Compared upstream GOAD and GOAD-Light main with the NORTH review branch. The gMSA playbook blob is identical upstream and NORTH (431c85542950e489b80a9cfb12ed09900fdbb54f). It defaults missing domain gMSA definitions to an empty collection. Full GOAD configuration contains gMSA definitions; GOAD-Light and NORTH contain none. This explains the previously observed zero child-domain accounts without establishing KDS health. The failed separate example remains pending diagnosis; no retry or duplicate root key is authorized by this record.

The LAPS playbook is likewise identical upstream and NORTH (361363d70bb83a7f7088ea708e35c1af5f02dd7e). Full GOAD inventory has one LAPS DC and one server assignment; GOAD-Light and NORTH have zero assignments in all three LAPS groups. This agrees with the prior runtime schema observations. The inherited workflow includes password display; do not activate it unchanged for a secure teaching example. The exact cause of the missing native module on WINTERFELL remains unverified.

Read-only Notion review: [GOAD guide](https://app.notion.com/p/30c79e9ad7c980beac23e1bb440a74e9) contains historical gMSA material and LAPS references, not proof of current NORTH configuration. No credentials or account-specific attack details copied.

Sources: [full GOAD configuration](https://github.com/Orange-Cyberdefense/GOAD/blob/main/ad/GOAD/data/config.json), [GOAD-Light configuration](https://github.com/Orange-Cyberdefense/GOAD/blob/main/ad/GOAD-Light/data/config.json), [full GOAD inventory](https://github.com/Orange-Cyberdefense/GOAD/blob/main/ad/GOAD/data/inventory), [GOAD-Light inventory](https://github.com/Orange-Cyberdefense/GOAD/blob/main/ad/GOAD-Light/data/inventory), and the corresponding NORTH files. Next administrative action: execute the existing KDS diagnostic once, review partial object state, and determine supported remediation before any further staging. No changes to provisioning, guests or Notion.

### Corrected KDS inventory (2026-12-12 21:27 UTC)

Operator screenshot at 048aa43: dc02 ok=2 changed=0 unreachable=0 failed=0. Corrected collection handling returned zero KDS keys on WINTERFELL, superseding the earlier count of one. KdsSvc running; operational event 4002 recorded at 21:13:30 UTC, level 4 (event message not collected). Example group count one and account count zero, confirming the partial staging state. The earlier count was consistent with an empty collection being counted as one pipeline item. This is local evidence only, not proof of forest-wide absence. Added independent count-only check against local forest configuration partition metadata in 11907ee. No key material requested or printed. Before any normal KDS initialization, confirm forest-wide state and replication through the authorized management procedure; use Microsoft's normal convergence period, not a backdated key. Do not retry the standalone staging playbook or modify the partial group without review. No lab modifications in this review. New cross-check not runtime-tested.

### Independent local KDS count confirmation (2026-12-12 21:29 UTC)

Operator screenshot at 0df8843: native KDS count and local Configuration partition count both zero (OBSERVED), KdsSvc running, example group one, account zero, dc02 ok=2 changed=0 unreachable=0 failed=0. Timestamp 2026-12-12T21:29:28.7359031Z. This establishes local absence on WINTERFELL, not independently verified forest-wide absence. Added `ansible/north-kds-forest-root-readonly.yml` to check only ordinary key registration count on KINGSLANDING using the existing authorized management connection. Direct Kali management of dc01 previously timed out in exercise mode; if unavailable, record the blocker and use an approved maintenance access procedure rather than altering isolation. Syntax and runtime of new check pending. No root key, service, group or account changes made.

### Forest root management attempt (2026-12-12 21:33 Lisbon)

Operator screenshot at d662cfb: dc01 ok=0 changed=0 unreachable=1 failed=0; HTTPS WinRM connection to 10.4.20.10:5986 timed out. No remote task executed. This matches the earlier direct management limitation in exercise mode, but does not independently establish its cause or the KDS count on KINGSLANDING. WINTERFELL's two local count checks remain zero. Forest-wide KDS initialization and cleanup of the partial demonstration group remain pending. Do not repeat this unavailable management path or alter exercise isolation solely to complete this review. Use the established authorized maintenance procedure for the forest root during a suitable maintenance window. No guest or Notion changes made.
