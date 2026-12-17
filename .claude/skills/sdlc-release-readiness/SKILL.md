---
name: sdlc-release-readiness
description: "Prepares release and rollback evidence for a reviewed candidate. Never deploys. Use when a tracked change has passed review, or when asked whether something is ready to ship."
---

Use repository-root commands. Replace ID with the change ID. Work in artifacts/ID/ for evidence. If the project has no sdlc/ folder, stop and use sdlc-setup first. Where python3 is not a command, such as on Windows, use python.

1. Run python3 -m sdlc check ID --through review --revision SHA. When the candidate is already on the base branch, also run python3 hooks/check_candidate.py ID --through review --revision SHA --landed. Match the candidate to the artifact produced by trusted CI. Verify target, security exceptions, migration reversibility and the on-call owner.
2. Fill release.md with canary size, timeline, stop metrics, rollback steps, owner, evidence of rehearsal and observation interval. Verify no backup or schema dependency prevents recovery.
3. Fill release.json with exact revision, environment and rollback_test reference. Run status and present the evidence digest for the release manager.
4. Never run a production deployment, migration or rollback, even when asked to finish the job. Hand the exact command to the release manager. Return a proposed release decision only. The protected deployment system must check approvals, target, artifact identity and current revision independently.
