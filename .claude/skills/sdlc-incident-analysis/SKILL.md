---
name: sdlc-incident-analysis
description: "Triages alerts, drifting metrics and production problems, then drafts a corrective change. Use when something breaks after a release, when asked to check a metric for drift, or to record how a release behaved."
---

Use repository-root commands. Replace ID with the change ID. Work in artifacts/ID/ for evidence. If the project has no sdlc/ folder, stop and use sdlc-setup first. Where python3 is not a command, such as on Windows, use python.

1. Use read-only, sanitized data. Match the deployment, time window, sample size, baseline and affected users. Separate observed facts from hypotheses. Use python3 -m sdlc signal METRIC FRACTION for a configured rate. To find slow drift that no single limit catches, save at least 28 readings, oldest first, from data the project already has, such as an export or gh run list, and run python3 -m sdlc drift FILE. Act by tier: for normal or log do nothing, for diagnose investigate read-only, for propose draft a corrective change. The tool shows that a number moved, not why.
2. Drift is a reason to investigate and never sets the incident level by itself. For a warning record an investigation reference. For an incident rerun signal with --new-id ID --author HANDLE --source REF --risk CATEGORY. On a feature branch open the corrective change with python3 -m sdlc feature start and --fix instead, and describe the incident in its intent.md. Complete incident.md when signal created it, and the new intent.md. Link the original deployment and record impact and recovery evidence.
3. In the original change fill observation.md and observe.json with revision, deployment, metric, value and follow_up. An incident needs the new change ID. Report unresolved service impact to the operator. Never claim recovery without a fresh reading.
4. Use sdlc-continuous-evaluation to retain a regression. On-call staff decide containment, rollback and external updates.
