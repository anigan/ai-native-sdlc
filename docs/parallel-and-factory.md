# Parallel features and the factory

## Parallel features

Each change gets a branch named feature/ID, a worktree beside the repository and its own artifacts/ID folder. The commands work offline on local branches. Add `--fetch` to start, open or sync to fetch origin first. The base is main or origin/main, whichever is ahead. Pass `--base` to choose another.

| Command | Result |
| --- | --- |
| `feature start ID` | Creates the branch, worktree and evidence from the base and commits the empty templates. `--after ID` names a change that must land first |
| `feature list` | Shows stage, pending decisions, commits behind the base and overlapping files for every open worktree |
| `feature sync ID` | Merges the base and says whether the candidate still holds. A conflict leaves the branch as it was |
| `feature check ID` | Fails unless the branch may land |
| `feature open ID` | Reattaches a worktree, or opens a fresh one for release evidence after landing |
| `feature close ID` | Removes the worktree and branch once everything on it is on the base |

Run them as `python3 -m sdlc feature ...`. Commit the framework to main before the first start, because every worktree is created from it.

### Declare the files

`feature start` adds scope.json. Complete it at the plan stage. A directory ends in a slash. Wildcards are not supported.

```json
{"paths": ["src/events/", "tests/test_query.py"], "depends_on": ["PAY-41"]}
```

### What the branch check requires

1. The branch edits no evidence except its own, and neither gates.json nor workflow.json.
2. Evidence is complete through review. Even a draft may not contain product changes before its plan gate passes.
3. Every product file comes either from the reviewed candidate or from the base. An edit slipped into a merge commit is refused.
4. No file in the candidate has also changed on the base. Otherwise sync and record a new candidate.
5. A bug fix has not changed its locked tests.
6. The candidate stays inside scope.json, and its prerequisites have landed.

Rule 4 compares files, not behaviour. Two features can still break each other through different files. Run the test suite on the combined result before merging, either in CI with the branch up to date or with `factory train`.

### From branch to main

1. Push feature/ID and open a draft pull request. Mark it ready when review is complete.
2. Merge with a merge commit. The reviewed commit has to stay in history.
3. Run `feature close ID`, then `feature open ID` for release and observation evidence. Land that through a second pull request. Only evidence may change on it.
4. On main, check the release with `python3 hooks/check_candidate.py ID --through release --revision SHA --environment NAME --landed`.

On GitHub, protect main with three settings. Require the verify job. Require branches to be up to date. Allow merge commits only.

## Run the factory

The factory repeats the same workflow across a backlog. People keep the same gates.

```mermaid
flowchart LR
    Q[Backlog] -->|Open work limit| I[Intent, design, plan]
    I -->|Human gates| B[Build in own worktree]
    B --> T[Test]
    T -->|Failed| B
    T --> R[Agent review]
    R -->|Blockers| B
    R -->|Code owner| L[Landing rehearsal]
    L -->|Person merges| M[main]
```

### Turn it on

1. Try `python3 -m sdlc demo --factory`. It uses a scripted agent and simulated reviewers.
2. Review [factory.json](../policies/factory.json). Pick a runner, set the limits and replace `verify` with the commands that prove your product works.
3. Set `enabled` to true and commit through review.
4. Create backlog.json in the repository root, highest priority first. Use publishable content only. Set `"fix": true` for a bug.

```json
[
  {"id": "PAY-42", "title": "Filter delivery events", "author": "sam", "source": "issues/83", "risks": ["identity"]},
  {"id": "PAY-43", "title": "Export delivery events", "author": "sam", "source": "issues/84", "risks": ["routine"], "depends_on": ["PAY-42"]}
]
```

5. Run `python3 -m sdlc factory run --passes 10`. It stops early when only people can move work forward. Repeat it by hand or from a scheduler. A second run refuses to start while one is active.

### Work the decision queue

`factory status --markdown` gives each change one action.

| Action | Meaning |
| --- | --- |
| dispatch | An agent takes the next stage on the next run |
| answer | A person settles the listed questions and assumptions with `answer` in that worktree |
| decide | A person reviews the evidence and runs `record` in that worktree |
| wait | A prerequisite has not landed, or another change holds the same files |
| land | Ready for its pull request to be merged |
| refresh | The base changed the same files. The next run syncs and reopens test and review |
| hold, busy, person | The detail column says what a person needs to do |
| blocked | Stopped for a person. Fix the cause, then run `factory unblock ID` |

`factory train` merges all ready changes in order inside a throwaway worktree and runs `verify` after each one. It prints a safe landing order and the changes it held back. It does not move main.

### Limits

| Setting | Effect |
| --- | --- |
| max_active | Changes open at once |
| max_agents | Agent processes at once |
| max_awaiting | Stop opening work while this many changes wait for a person |
| max_attempts | Block after this many runs without progress |
| max_rework | Block after this many rejected candidates |
| timeout_minutes | Stop an agent, and anything it started, after this long |
| stages | Stages agents may draft. Release and observe stay with people by default |

Scale by raising max_active and max_agents slowly. Reviewer time is usually the limit, so watch how many changes sit at decide.

### What the factory checks after every run

An agent may write only its stage's files. Only the developer may edit product files, and only inside the approved scope. Writing a decision, touching another change, answering or dropping a question, lowering the risk, rewriting history or leaving the branch blocks the change and keeps the work for inspection. The factory commits accepted work itself and fills in the commit and the agent that ran.

These checks catch mistakes. They are not a sandbox. An agent runs with your user account, shares the repository's .git folder and could reach anything you can. `factory train` also executes the code on ready branches. For unattended use, run the factory in a container or VM with no production credentials and no push access, and keep the runner's tool permissions narrow. An agent review is advice. The code-owner decision is still the gate.

Logs and run state are under .git/sdlc-factory and are never committed. Logs can contain whatever the agent printed, so treat them as private.

### Runners

A runner is a list of arguments, run without a shell. `{prompt}`, `{role}`, `{id}`, `{stage}` and `{python}` are replaced when they are a whole argument. Runners for Claude Code, Codex and GitHub Copilot CLI are supplied. The Claude Code and Copilot runners may edit files and run status, check, ask, declare and unittest. Add your own build and test commands to their allowed tools, and leave `sdlc answer` and `sdlc record` out. Codex limits writes to the workspace but does not limit commands by name. Choose one for a single run with `--runner NAME`.

A run uses the allowance of the assistant you choose, and an API key is billed if you configured that client with one. Start with max_agents at 1.

Codex skips the plugin hook until you trust it. The factory checks every run itself, so it does not depend on the hook.
