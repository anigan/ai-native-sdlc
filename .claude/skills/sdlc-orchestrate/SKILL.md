---
name: sdlc-orchestrate
description: "Coordinate a new feature, resume a change, or identify the next SDLC gate."
---

Use repository-root commands. Replace ID with the change ID. Work in artifacts/ID/ for evidence.

1. Read AGENTS.md. Resolve one change ID from the user or source. For a new request use sdlc-capture-intent. For an incident start with sdlc-incident-analysis.
2. Run python -m sdlc status ID. A nonzero exit means malformed or missing input. Inspect the cause before writing. If awaiting, return the stage, exact digest, roles and files to the human owner. Never write a decision.
3. For a draft, read the skill named by the result under .agents/skills/sdlc-NAME/SKILL.md. Use the corresponding sdlc-ROLE profile when supported and authorized. Give one role the current artifact directory, scope and expected proof. Keep independent reviews separate. Never assume nested agent support.
4. Reread status after each handoff. Stop on a human gate, an unavailable capability or unchanged evidence. Continue only within the requested scope. After release, wait for actual deployment evidence.
5. Report change ID, files touched, evidence, pending risks and the next owner. For portfolio questions run python -m sdlc dashboard --markdown.
