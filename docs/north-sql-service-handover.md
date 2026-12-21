# NORTH — Database Operations Handover

> Synthetic course material for Fall of the North. This is a fictional operational record, not a live configuration export or an access authorisation.

## Night's Watch IT — service handover

**Service:** Inventory reporting

**System:** CASTELBLACK (Microsoft SQL Server)

**Nature of service:** Provides the Night's Watch with inventory and supply reports.

**Business contact:** Samwell Tarly coordinates reporting requirements and investigates discrepancies in inventory reports. Database maintenance and access requests are handled by the relevant service administrators through the approved access process.

## Learner checkpoint

- Identify the application and its documented business contact.
- Explain the distinction between an application responsibility, an authenticated identity, and effective database and server permissions.
- Record what the document establishes and what remains unverified. A business contact is not necessarily a database administrator, and this handover establishes no access rights.

## Instructor integration — Modules 05 and 06

Use the same handout after the MSSQL identity-context discussion in both the Linux and Windows enumeration modules. Provide it as an instructor-controlled reading exercise. The learner should distinguish documented business responsibilities from observed authentication and authorisation evidence. Do not equate the handover with SQL role membership or an authorisation to use another identity.

This is a documentation-only fixture: it adds no credentials, grants, service configuration, network access, provisioning steps, or changes to the existing lab. No guest deployment is required.

## Acceptance

- The handout is identical for both modules and clearly identified as synthetic.
- It contains no secrets, permission grants, or operational instructions.
- The checkpoint requires an evidence-based distinction between business context and actual access rights.
- Existing NORTH provisioning and exercise-mode segmentation remain unchanged.
