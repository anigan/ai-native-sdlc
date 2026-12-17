---
name: sdlc-review-code
description: "Independently reviews a candidate against its spec, plan and test evidence. Use when a tracked change is at the review stage, or when asked to review a feature branch or pull request that has a change ID."
---

Use repository-root commands. Replace ID with the change ID. Work in artifacts/ID/ for evidence. If the project has no sdlc/ folder, stop and use sdlc-setup first. Where python3 is not a command, such as on Windows, use python.

1. Read REVIEW.md. Verify the test gate with python3 -m sdlc check ID --through test --revision SHA. Identify the comparison base, actual author, implementer and reviewer.
2. Review the exact diff against plan.md, spec.md and threat controls. For a bug fix, confirm that each test in regression.json fails on the base branch and passes on the candidate, and question every entry under unlocked. Check changed tests, policy edits, missing failure handling and potential data exposure. Tie each finding to a path, impact and verification.
3. Record severity, ownership, resolution and residual uncertainty in review.md. Record the actual independent reviewer, revision and open_blockers count in review.json. When review is unavailable, leave incomplete.
4. Send failures back to the affected stage. Recheck revised commits. Never merge or attest code-owner approval.
