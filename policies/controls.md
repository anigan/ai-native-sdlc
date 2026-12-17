# Control evidence

Use this checklist to locate the decision owner and evidence. Apply the organization's current rules and record the exact version and applicable requirement. The examples do not certify compliance.

| Area | Question | Evidence to retain |
| --- | --- | --- |
| Identity | Which principal acts on which tenant and resource? | Denial test, role matrix, scoped identity |
| Data residency | Where do payloads, logs, backups and inference run? | Approved regions, data flow, retention decision |
| Privilege | Who can change checks, identities and deployments? | Protected review reference and pipeline permissions |
| AI tools | Can untrusted content initiate an action or retrieve restricted data? | Tool allowlist, isolation test and human decision |
| Supply chain | Which dependencies and image produced the candidate? | Lockfile, build provenance and immutable digest |
| Recovery | Can the previous version safely read current data? | Rehearsal record, restore point, on-call owner |

For ISO 27001 change management, link the approved plan and deployment record. For SOC 2 change controls, link reviewer identity, test run and production authorization. For PCI DSS in-scope changes, identify the cardholder data boundary and retain applicable secure development evidence. Have the control owner confirm scope, control IDs, exceptions and retention. Never include live regulated data in a change folder.
