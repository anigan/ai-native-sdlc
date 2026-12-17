---
name: sdlc-review-code
description: "Independently review a candidate diff, evidence and unresolved findings before release."
---

Use repository-root commands. Replace ID with the change ID. Work in artifacts/ID/ for evidence. If the project has no sdlc/ folder, stop and use sdlc-setup first.

1. Read REVIEW.md. Verify the test gate with python -m sdlc check ID --through test --revision SHA. Identify the comparison base, actual author, implementer and reviewer.
2. Review the exact diff against plan.md, spec.md and threat controls. Check changed tests, policy edits, missing failure handling and potential data exposure. Tie each finding to a path, impact and verification.
3. Record severity, ownership, resolution and residual uncertainty in review.md. Record the actual independent reviewer, revision and open_blockers count in review.json. When review is unavailable, leave incomplete.
4. Send failures back to the affected stage. Recheck revised commits. Never merge or attest code-owner approval.
