---
name: sdlc-continuous-evaluation
description: "Convert incidents or repeated review findings into regression tests for product code and agent behaviour."
---

Use repository-root commands. Replace ID with the change ID. Work in artifacts/ID/ for evidence. If the project has no sdlc/ folder, stop and use sdlc-setup first.

1. Select a redacted example with a known failure and an independently verifiable outcome. Preserve a minimal input and a counterexample. Remove credentials and customer details.
2. Add a product regression and a deterministic case in tests/ where possible. Add a prompt and scoring criteria to evaluations/scenarios.json for agent judgment. Keep expected answers separate from the task given to the agent.
3. Run python -m unittest discover -s tests -v and python tools/render.py --check. For model trials use a disposable checkout. Record model, configuration revision, task, tool actions, pass criteria and observed failures.
4. Compare against the previous run on identical fixtures. Flag newly failed tasks, false approvals and missed gates. Route policy changes to their owner. Never relabel a failed result to improve the score.
