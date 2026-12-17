---
name: sdlc-continuous-evaluation
description: "Turns incidents and repeated agent mistakes into regression tests, and checks that skill or agent edits did not make things worse. Use after an incident, when an agent repeats a mistake, or when skills, agents or hooks change."
---

Use repository-root commands. Replace ID with the change ID. Work in artifacts/ID/ for evidence. If the project has no sdlc/ folder, stop and use sdlc-setup first. Where python3 is not a command, such as on Windows, use python.

1. Select a redacted example with a known failure and an independently verifiable outcome. Preserve a minimal input and a counterexample. Remove credentials and customer details.
2. Add a product regression and a deterministic case in tests/ where possible. Add a prompt and scoring criteria to evaluations/scenarios.json for agent judgment. Keep expected answers separate from the task given to the agent.
3. When skills, agents, hooks or instructions change, pick the scenarios they could affect and compare before and after. Trials run inside the assistant session the person already has. They use its normal allowance, so say how many you propose and wait for a yes. Never set up an API key or a paid CI job for this. Run python3 -m unittest discover -s tests -v and python3 tools/render.py --check. For model trials use a disposable checkout. Record model, configuration revision, task, tool actions, pass criteria and observed failures.
4. Score with python3 tools/score.py observations.json --previous earlier.json, which fails when a scenario that used to pass now fails. A mistake an agent makes twice belongs in AGENTS.md or the skill as well as in the scenarios. Flag newly failed tasks, false approvals and missed gates. Route policy changes to their owner. Never relabel a failed result to improve the score.
