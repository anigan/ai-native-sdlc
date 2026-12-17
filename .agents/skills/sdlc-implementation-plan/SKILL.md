---
name: sdlc-implementation-plan
description: "Writes the file-by-file build order, test commands and rollback for an approved design. Use when the design gate has passed, or when asked how a tracked change will be built."
---

Use repository-root commands. Replace ID with the change ID. Work in artifacts/ID/ for evidence. If the project has no sdlc/ folder, stop and use sdlc-setup first. Where python3 is not a command, such as on Windows, use python.

1. Run python3 -m sdlc check ID --through design. Inspect the repository read-only except for plan.md. Check dependencies, existing tests and migration sequencing.
2. Map each acceptance ID to paths, test commands and expected outcomes. Describe the smallest reversible steps, any feature flags, highest-risk dependency, rollout order and rollback constraints. Identify files shared between steps. List every product file or directory the build may edit in scope.json paths, as narrowly as possible, with any prerequisite changes in depends_on. Run python3 -m sdlc feature list and report overlaps with other open changes.
3. Separate implementation and independent review. Make a work split only when explicitly requested and paths are disjoint. Record any necessary deviation in plan.md before further coding.
4. Never guess. Raise every question with python3 -m sdlc ask ID --stage STAGE --kind question --text "...", and anything you would otherwise assume with --kind assumption. Stop until a person settles them. Cite settled Q numbers in plan.md, then run python3 -m sdlc declare ID plan. Run status and hand the plan to engineering. No product edits until the plan gate passes.
