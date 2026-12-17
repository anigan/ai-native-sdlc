---
name: sdlc-implementation-plan
description: "Prepare a file-level implementation sequence and rollback plan after design approval."
---

Use repository-root commands. Replace ID with the change ID. Work in artifacts/ID/ for evidence.

1. Run python -m sdlc check ID --through design. Inspect the repository read-only except for plan.md. Check dependencies, existing tests and migration sequencing.
2. Map each acceptance ID to paths, test commands and expected outcomes. Describe the smallest reversible steps, any feature flags, highest-risk dependency, rollout order and rollback constraints. Identify files shared between steps. List every product file or directory the build may edit in scope.json paths, as narrowly as possible, with any prerequisite changes in depends_on. Run python -m sdlc feature list and report overlaps with other open changes.
3. Separate implementation and independent review. Make a work split only when explicitly requested and paths are disjoint. Record any necessary deviation in plan.md before further coding.
4. Run status and hand the plan to engineering. No product edits until the plan gate passes.
