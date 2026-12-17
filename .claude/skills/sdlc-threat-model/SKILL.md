---
name: sdlc-threat-model
description: "Reviews trust boundaries, data location, privilege and AI tool use for a change. Use when a change touches identity, personal data, regions, privileges, production infrastructure or AI tools, or when asked for a threat model."
---

Use repository-root commands. Replace ID with the change ID. Work in artifacts/ID/ for evidence. If the project has no sdlc/ folder, stop and use sdlc-setup first. Where python3 is not a command, such as on Windows, use python.

1. Read change.json, spec.md, data handling rules and policies/controls.md. Identify assets, callers, tenant and region boundaries, storage, logs, backups and third parties.
2. In threat-model.md pair each credible failure with an affected asset, preventive control, owner and reproducible defensive check. Include authorization failure and safe logging. For agents treat retrieved text as data, scope tools, separate credentials and require confirmation for side effects.
3. Document retention, deletion, permitted processing locations and unresolved policy ownership. Cross-reference acceptance IDs. Distinguish observed evidence, planned controls and residual uncertainty.
4. Escalate absent rules or unverified isolation to security. Never declare compliance or accept residual risk on the owner's behalf.
