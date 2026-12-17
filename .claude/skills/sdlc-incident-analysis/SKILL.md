---
name: sdlc-incident-analysis
description: "Triage an alert, post-release signal or complaint and draft a corrective change."
---

Use repository-root commands. Replace ID with the change ID. Work in artifacts/ID/ for evidence. If the project has no sdlc/ folder, stop and use sdlc-setup first.

1. Use read-only, sanitized data. Match the deployment, time window, sample size, baseline and affected users. Separate observed facts from hypotheses. Use python -m sdlc signal METRIC FRACTION for a configured rate.
2. For a warning record an investigation reference. For an incident rerun signal with --new-id ID --author HANDLE --source REF --risk CATEGORY. On a feature branch open the corrective change with python -m sdlc feature start instead, and describe the incident in its intent.md. Complete incident.md when signal created it, and the new intent.md. Link the original deployment and record impact and recovery evidence.
3. In the original change fill observation.md and observe.json with revision, deployment, metric, value and follow_up. An incident needs the new change ID. Report unresolved service impact to the operator. Never claim recovery without a fresh reading.
4. Use sdlc-continuous-evaluation to retain a regression. On-call staff decide containment, rollback and external updates.
