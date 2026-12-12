# NORTH Phase 05 and 06 curriculum acceptance

## Scope

Read the Ravens and Walk the Halls share 47 approved learning objectives and one existing NORTH infrastructure. The Linux and Windows guides use complementary tools. Retain the established technical terminology from the author's [GOAD notes](https://www.notion.so/30c79e9ad7c980beac23e1bb440a74e9). Manual learning precedes graph-based analysis, which belongs in Phase 07. This document tracks educational coverage, not an exploitation or vulnerability deployment plan.

## Existing evidence

- Baseline main commit at planning: `c4d7ccb464ec9256c53c0fd5abc3998c6e39b715`.
- Host preflight commit: `2c02c5eb5eb6305048db739f89ffd0eb05e071cd`.
- Operator-reported host acceptance on 2026-12-09: PASS. See PR #123.
- The selected instance was installed, the VMware owner matched, and all five expected NORTH guests were running.
- Host acceptance is not guest health, curriculum acceptance, or proof of a vulnerable configuration.

## Shared acceptance criteria

For each objective, review the explanation of normal behavior, terminology, the relevant security principle, and the limitations of available evidence. Both platform guides should teach the same concept without requiring identical tools or outputs. Use approved, non-sensitive example outputs and distinguish configuration evidence from inference. Record missing coverage explicitly. Never mark a topic accepted based solely on a successful host preflight.

Keep guest and directory state unchanged during ordinary documentation review. No new deployment, credential extraction, automated weakness discovery, or changes to existing training configurations are authorized by this document.

## Approved curriculum

### Authenticated Enumeration Fundamentals

| # | Approved topic | Linux material | Windows material |
|---|---|---|---|
| 01 | Introduction to Authenticated Domain Enumeration | Pending | Pending |
| 02 | NTLM and Kerberos Authentication | Pending | Pending |
| 03 | LDAP, LDAPS and Global Catalog | Pending | Pending |
| 04 | LDAP Filters and Active Directory Attributes | Pending | Pending |
| 05 | Domain and Forest Enumeration | Pending | Pending |

### Identity Enumeration

| # | Approved topic | Linux material | Windows material |
|---|---|---|---|
| 06 | Domain User Enumeration | Pending | Pending |
| 07 | Sensitive Information in User Attributes | Pending | Pending |
| 08 | Domain Group Enumeration | Pending | Pending |
| 09 | Nested Group Membership Enumeration | Pending | Pending |
| 10 | Privileged Groups and Protected Users | Pending | Pending |
| 11 | UserAccountControl Enumeration | Pending | Pending |
| 12 | Domain Password Policy and FGPP Enumeration | Pending | Pending |
| 13 | Stale and Inactive Account Enumeration | Pending | Pending |
| 14 | Tombstone and Deleted Object Enumeration | Pending | Pending |

### Infrastructure Enumeration

| # | Approved topic | Linux material | Windows material |
|---|---|---|---|
| 15 | Domain Computer Enumeration | Pending | Pending |
| 16 | Domain Controller and FSMO Enumeration | Pending | Pending |
| 17 | Active Directory Integrated DNS Enumeration | Pending | Pending |
| 18 | Organizational Unit Enumeration | Pending | Pending |
| 19 | Domain Trust Enumeration | Pending | Pending |
| 20 | SMB Signing and LDAP Security Enumeration | Pending | Pending |

### Resource and Service Enumeration

| # | Approved topic | Linux material | Windows material |
|---|---|---|---|
| 21 | Authenticated SMB and RPC Enumeration | Pending | Pending |
| 22 | SMB Share Enumeration | Pending | Pending |
| 23 | SYSVOL and NETLOGON Enumeration | Pending | Pending |
| 24 | Group Policy Preferences (GPP) | Pending | Pending |
| 25 | MSSQL Enumeration | Pending | Pending |
| 26 | Remote Access and Service Enumeration | Pending | Pending |
| 27 | Local Administrator Enumeration | Pending | Pending |
| 28 | User Session Enumeration | Pending | Pending |

### Kerberos and Service Account Enumeration

| # | Approved topic | Linux material | Windows material |
|---|---|---|---|
| 29 | Service Account and SPN Enumeration | Pending | Pending |
| 30 | AS-REP Roasting Fundamentals | Pending | Pending |
| 31 | Kerberoasting Fundamentals | Pending | Pending |
| 32 | Kerberos Encryption Types | Pending | Pending |
| 33 | Unconstrained Delegation Enumeration | Pending | Pending |
| 34 | Constrained Delegation Enumeration | Pending | Pending |
| 35 | Resource-Based Constrained Delegation Enumeration | Pending | Pending |
| 36 | Machine Account Quota (MAQ) | Pending | Pending |
| 37 | LAPS Enumeration | Pending | Pending |
| 38 | gMSA Enumeration | Pending | Pending |

### Active Directory Permissions

| # | Approved topic | Linux material | Windows material |
|---|---|---|---|
| 39 | ACL and ACE Enumeration | Pending | Pending |
| 40 | Object Ownership and Permission Inheritance | Pending | Pending |
| 41 | AdminSDHolder and Protected Objects | Pending | Pending |
| 42 | Group Policy Object (GPO) Enumeration | Pending | Pending |
| 43 | Directory Replication Permissions | Pending | Pending |
| 44 | Key Credential Link and Shadow Credentials Fundamentals | Pending | Pending |

### Active Directory Certificate Services

| # | Approved topic | Linux material | Windows material |
|---|---|---|---|
| 45 | ADCS Enumeration | Pending | Pending |
| 46 | Certificate Template Enumeration | Pending | Pending |

### Enumeration Review

| # | Approved topic | Linux material | Windows material |
|---|---|---|---|
| 47 | Consolidating and Validating Enumeration Results | Pending | Pending |

## Release criteria

- Both guides reviewed against the approved curriculum and the GOAD notes.
- Expected platform differences and limitations documented.
- Normal infrastructure health and exercise isolation confirmed using existing administrative checks.
- Previous release evidence preserved and any outstanding regression review recorded.
- All unsupported objectives remain explicitly pending or are resolved through a curriculum decision.
- Record evidence and review results in GitHub before merge.

## Current status

Host preflight: PASS (operator evidence). Curriculum content review: PENDING. Guest health and regression review for this phase: PENDING. No live topic-level validation has been performed by the host script.

## Foundational readiness review — 2026-12-09

References at the approved main baseline:

- [Fresh-install acceptance history](https://github.com/daviosardinha/Kingdoms/blob/c4d7ccb464ec9256c53c0fd5abc3998c6e39b715/docs/NORTH_ONE_COMMAND_FRESH_INSTALL_ACCEPTANCE.md)
- [DC readiness follow-up](https://github.com/daviosardinha/Kingdoms/blob/c4d7ccb464ec9256c53c0fd5abc3998c6e39b715/docs/NORTH_DC_HOLD_READINESS_2026-12-02.md)
- [Host preflight evidence](https://github.com/daviosardinha/Kingdoms/pull/123#issuecomment-7551328974)

The installation documentation identifies DC01 as KINGSLANDING, DC02 as WINTERFELL, SRV02 as CASTELBLACK, and WS01 as the client. The historical installation acceptance records identity, time, trust, and exercise-mode checks. The operator's December 7 fresh installation output also reports runtime acceptance PASS. Older readiness problems are historical evidence rather than proof of a current defect.

| Objective | Infrastructure evidence | Lesson review |
|---|---|---|
| 01 Authenticated Domain Enumeration | Directory infrastructure and authenticated runtime acceptance recorded | Pending |
| 02 NTLM and Kerberos Authentication | Domain authentication and time/trust prerequisites documented | Pending protocol-specific evidence |
| 03 LDAP, LDAPS and Global Catalog | Directory infrastructure established | Pending interface and visibility review |
| 04 LDAP Filters and Active Directory Attributes | Directory infrastructure established | Pending lesson review |
| 05 Domain and Forest Enumeration | Parent-child topology and trust documented | Pending lesson review |

No new infrastructure requirement has been established for the introductory lesson. The documentation does not establish that every interface, permission, or learning outcome is available to every learner identity. Do not mark the remaining objectives as passed on the strength of the infrastructure evidence.

## Lesson development workflow

Review and write the shared concepts, then validate normal behavior and approved example outputs during lesson development. Avoid a duplicate manual execution cycle before writing. Keep the approved technical titles, explain the difference between authentication and authorization, and record platform-specific limitations. Keep BloodHound in Phase 07. Use the existing installation rather than performing a new deployment for this documentation review.

## Operator evidence and curriculum boundary — 2026-12-12

The operator confirmed the following on the existing NORTH instance. These are administrative observations, not proof of learner access or exploitability.

| Check | Observed result |
|---|---|
| WINTERFELL directory, DNS, KDC and ADWS services | Running |
| CASTELBLACK SQL Express | Running |
| WS01 domain identity and membership | Confirmed |
| Standard Kali client tools | 6 of 6 available |
| Enterprise CA registrations visible from WINTERFELL | 1 |
| Certificate template registrations | 33; publication and CA service availability not established |
| Group-managed service accounts in NORTH child domain | 0 |
| Legacy and Windows LAPS schema markers | Neither detected |
| AD Recycle Bin | Disabled |
| WS01 native ActiveDirectory and GroupPolicy modules | Not detected |
| WS01 native RSAT AD and Group Policy capabilities | NotPresent |
| WS01 standalone teaching-tool bundle | Unverified |
| Direct management connection to KINGSLANDING | Timed out; cause not established |
| Replication | Earlier validator discrepancy unresolved; no new result |

The service readiness run at `c690e47` confirmed three reachable Windows guests and local client availability; DC01 was unreachable. The feature inventory at `c97749e` completed on DC02 and WS01 with zero changes, failures or unreachable hosts. Neither run changes the exercise configuration.

### Course scope

- Phase 05, Read the Ravens: authenticated enumeration from Linux.
- Phase 06, Walk the Halls: authenticated enumeration from Windows.
- Phase 07: graph-based identity and relationship analysis.
- Subsequent domain privilege escalation modules build on the concepts introduced in 05/06; advanced material remains a separate Expert-course planning decision.

Reference material: [GOAD authenticated enumeration notes](https://www.notion.so/30c79e9ad7c980beac23e1bb440a74e9), [CRTP notes](https://www.notion.so/30c79e9ad7c9801b9285cbdbfdd8d9e4), and [CRTE notes](https://www.notion.so/30c79e9ad7c980c28933e21c73f4f769). Keep the existing 47-objective curriculum and distinguish theory, normal-behavior demonstrations, negative results, and separately reviewed practical evidence. Reuse existing provisioning. Do not equate role assignment, schema presence or an installed tool with a successful learner exercise.

Next administrative priorities: establish the supported Windows module installation method without changing exercise isolation, review existing CA service acceptance evidence, and resolve outstanding normal infrastructure health findings using the established management procedures. Missing technologies and deleted-object lesson evidence remain pending; this record does not authorize or implement new directory permissions or vulnerable configurations.

No changes to the lab, installer, router, snapshots, or Notion are part of this documentation checkpoint. Full practical acceptance remains pending.


## Consolidated administrative evidence — 2026-12-12 (post-recovery)

Operator-reported combined service-readiness and feature-inventory execution at 70a0f85: 15 successful tasks across dc02, srv02, ws01 and localhost; zero changed, unreachable or failed tasks. The second play recap is cumulative. DC01 was deliberately excluded from this direct management run; see the runtime incident record for lifecycle and local replication evidence.

| Curriculum area | Evidence status |
|---|---|
| Fundamentals and infrastructure (01–05, 15–20) | Foundational AD services, child-domain membership, time and inbound replication recovery documented. Protocol-specific and learner-level coverage remains pending. |
| Identity and policy (06–14) | Default domain password policy inspected; no fine-grained policies returned. Recycle Bin disabled, which does not establish deleted-object visibility. Lesson-specific evidence remains pending. |
| Resources and services (21–28) | SMB server and Netlogon services running on inspected guests; SQL Express running on member server. Service presence is not proof of learner authorization. |
| Kerberos and service-account concepts (29–38) | KDC running; no child-domain gMSA accounts detected; neither LAPS schema marker detected. Other topic-level evidence remains pending. |
| Directory permissions (39–44) | No new permissions or effective-access evidence collected in this run. |
| Certificate services (45–46) | One enterprise CA registration and 33 template registrations visible; CA runtime, publication and enrollment behavior unverified. |
| Review (47) | Evidence consolidation in progress; full practical acceptance remains pending. |

Windows teaching interface: native ActiveDirectory and GroupPolicy modules and both relevant RSAT capabilities are absent on WS01; standalone bundle not inspected. Kali standard tools: 6/6 available. The next administrative priority is reviewing the existing supported teaching-tool installation and determining whether the course must use an existing standalone module or a supported native module installation. No guest changes authorized by this checkpoint.

See [runtime incident and recovery](NORTH_RUNTIME_INCIDENT_2026-12-12.md). Observed WINTERFELL inbound replication and local DCDIAG recovered, but remote strict preflight authorization and lifecycle reliability remain open. No new vulnerability tests, exploitability claims or release certification follow from this run. The existing 47 objective statuses remain unchanged pending lesson-level evidence.
