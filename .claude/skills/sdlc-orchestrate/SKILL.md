---
name: sdlc-orchestrate
description: "Coordinate a new feature, resume a change, or identify the next SDLC gate."
---

Use repository-root commands. Replace ID with the change ID. Work in artifacts/ID/ for evidence. If the project has no sdlc/ folder, stop and use sdlc-setup first.

1. Read AGENTS.md. Resolve one change ID from the user or source. For a new request use sdlc-capture-intent. For an incident start with sdlc-incident-analysis. Each change lives on branch feature/ID in its own worktree. Run python -m sdlc feature list to find it and work there. Never mix two changes in one worktree.
2. Run python -m sdlc status ID. A nonzero exit means malformed or missing input. Inspect the cause before writing. If clarify, show the person every open question and assumption word for word and wait. Record their reply with python -m sdlc answer only when they tell you to and name who answered. Never answer, confirm or reword one yourself. If awaiting, return the stage, exact digest, roles and files to the human owner. Never write a decision.
3. For a draft, read the skill named by the result under .agents/skills/sdlc-NAME/SKILL.md. Use the corresponding sdlc-ROLE profile when supported and authorized. Give one role the current artifact directory, scope and expected proof. Keep independent reviews separate. Never assume nested agent support.
4. Reread status after each handoff. Stop on a human gate, an unavailable capability or unchanged evidence. Continue only within the requested scope. After release, wait for actual deployment evidence.
5. Once the review gate passes run python -m sdlc feature check ID. If the base branch changed the same files, run python -m sdlc feature sync ID and return to the build stage for a new candidate. A person merges the pull request with a merge commit.
6. Report change ID, files touched, evidence, pending risks and the next owner. For open work run python -m sdlc feature list --markdown. For changes already on this branch run python -m sdlc dashboard --markdown. If the factory is enabled, python -m sdlc factory status shows the next action for each change. Never enable it yourself.
