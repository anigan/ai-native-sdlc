---
name: sdlc-release-readiness
description: "Assess release readiness for a specific candidate, environment and rollback plan."
---

Use repository-root commands. Replace ID with the change ID. Work in artifacts/ID/ for evidence. If the project has no sdlc/ folder, stop and use sdlc-setup first.

1. Run python -m sdlc check ID --through review --revision SHA. When the candidate is already on the base branch, also run python hooks/check_candidate.py ID --through review --revision SHA --landed. Match the candidate to the artifact produced by trusted CI. Verify target, security exceptions, migration reversibility and the on-call owner.
2. Fill release.md with canary size, timeline, stop metrics, rollback steps, owner, evidence of rehearsal and observation interval. Verify no backup or schema dependency prevents recovery.
3. Fill release.json with exact revision, environment and rollback_test reference. Run status and present the evidence digest for the release manager.
4. Return a proposed release decision only. The protected deployment system must check approvals, target, artifact identity and current revision independently.
