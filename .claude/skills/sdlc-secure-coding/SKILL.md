---
name: sdlc-secure-coding
description: "Implements an approved plan, or fixes a bug by locking a failing test first. Use when a tracked change is at the build stage, when a review or test failure is sent back, or when asked to fix a tracked bug."
---

Use repository-root commands. Replace ID with the change ID. Work in artifacts/ID/ for evidence. If the project has no sdlc/ folder, stop and use sdlc-setup first. Where python3 is not a command, such as on Windows, use python.

1. Require python3 -m sdlc check ID --through plan to pass. Read plan.md, spec.md and applicable threat controls. Work in the change's own worktree on feature/ID. Inspect working changes. Limit edits to the paths in scope.json. If the base branch moved, run python3 -m sdlc feature sync ID before starting.
2. For a bug, write a test that reproduces it and run it before touching the code. Check that it fails for the reported reason, then run python3 -m sdlc lock-test ID PATH --failure "the failure you saw". Fix the code, never the locked test. If that test turns out to be wrong, stop and ask a person, who alone may run unlock-test. Implement the smallest change that satisfies the plan. Follow existing validation, identity, tenant scope and redaction conventions. Never broaden permissions for convenience.
3. Build and run focused checks in the approved environment. Fix your own failures and rerun until they pass before handing over. Never skip, delete or loosen a test to get there. If anything is unclear or you are about to assume something, stop editing and raise it with python3 -m sdlc ask ID --stage plan, or an earlier stage if the answer could change the design or intent. This closes the plan gate until a person answers and approves again. If the approach changes, update the plan and pause for re-review. Record actual paths, commands and deviations in build.md.
4. Use the full implementation commit SHA from version control and the actual implementer in build.json. If no commit is authorized or available leave the revision pending. Evidence commits can follow separately.
