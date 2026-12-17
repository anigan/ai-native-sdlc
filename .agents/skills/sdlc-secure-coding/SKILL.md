---
name: sdlc-secure-coding
description: "Implement an approved change or bounded bug fix with a reproducible build record."
---

Use repository-root commands. Replace ID with the change ID. Work in artifacts/ID/ for evidence.

1. Require python -m sdlc check ID --through plan to pass. Read plan.md, spec.md and applicable threat controls. Work in the change's own worktree on feature/ID. Inspect working changes. Limit edits to the paths in scope.json. If the base branch moved, run python -m sdlc feature sync ID before starting.
2. For a defect reproduce the failing case first and preserve its assertions. Implement the smallest fix. Follow existing validation, identity, tenant scope and redaction conventions. Never broaden permissions for convenience.
3. Build and run focused checks in the approved environment. If the approach changes, update the plan and pause for re-review. Record actual paths, commands and deviations in build.md.
4. Use the full implementation commit SHA from version control and the actual implementer in build.json. If no commit is authorized or available leave the revision pending. Evidence commits can follow separately.
