---
name: sdlc-capture-intent
description: "Capture a feature request, work item or incident as a scoped intent with a success measure."
---

Use repository-root commands. Replace ID with the change ID. Work in artifacts/ID/ for evidence.

1. Identify requester, stable source, expected outcome and constraint. Preserve source IDs. Use a sanitized reference instead of confidential source content.
2. Review policies/gates.json. Select every applicable sensitive category. Only use routine when all are excluded. Ask about unclear scope before initialization.
3. For a new ID run python -m sdlc init ID --title "..." --author HANDLE --source REF --risk CATEGORY. Repeat --risk for multiple categories. For an existing change read change.json first.
4. Complete intent.md. Separate user impact, a measurable goal with time window, exclusions, evidence and open decisions. Mark unresolved blockers with [TODO]. Run status and present to product. Stop before design.
