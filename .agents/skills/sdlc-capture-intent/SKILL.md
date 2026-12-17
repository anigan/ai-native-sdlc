---
name: sdlc-capture-intent
description: "Capture a feature request, work item or incident as a scoped intent with a success measure."
---

Use repository-root commands. Replace ID with the change ID. Work in artifacts/ID/ for evidence. If the project has no sdlc/ folder, stop and use sdlc-setup first.

1. Identify requester, stable source, expected outcome and constraint. Preserve source IDs. Use a sanitized reference instead of confidential source content.
2. Review policies/gates.json. Select every applicable sensitive category. Only use routine when all are excluded. Ask about unclear scope before initialization.
3. For a new ID run python -m sdlc feature start ID --title "..." --author HANDLE --source REF --risk CATEGORY. Repeat --risk for multiple categories and add --after ID for a change that must land first. Continue in the worktree it prints. Use sdlc init with the same options only when a branch cannot be created. For an existing change read change.json first.
4. Complete intent.md. Separate user impact, a measurable goal with time window, exclusions, evidence and open decisions. Never guess. Raise every question with python -m sdlc ask ID --stage STAGE --kind question --text "...", and anything you would otherwise assume with --kind assumption. Stop until a person settles them.
5. Cite each settled Q number in intent.md where its answer is used. Run python -m sdlc declare ID intent only when nothing is left to ask. Run status and present to product. Stop before design.
