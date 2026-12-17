# AI-native SDLC

Skills and agents that take a software change from a request to a reviewed release, then turn what you learn in production into the next change. They work in Claude Code, Codex and GitHub Copilot. Agents do the drafting, building and checking. People settle every question and make every decision.

**It costs nothing to run.** There is no service, API key or paid dependency. Your assistant does the work within the plan you already have. A small offline Python tool keeps track of what is missing, who owns the next step and when a person has to decide.

## Skills and agents

You can ask in plain words. The assistant picks the skill from its description.

| Say something like | Skill | Agent |
| --- | --- | --- |
| "What's next on PAY-42?" | sdlc-orchestrate | Orchestrator |
| "Support needs to filter failed deliveries" | sdlc-capture-intent | Product manager |
| "Design PAY-42" | sdlc-generate-spec | Architect |
| "Threat model this" | sdlc-threat-model | Security reviewer |
| "Plan the build" | sdlc-implementation-plan | Architect |
| "Build it" or "Fix this bug" | sdlc-secure-coding | Developer |
| "Prove it works" | sdlc-generate-tests | Quality engineer |
| "Review PAY-42" | sdlc-review-code | Code reviewer |
| "Is it ready to ship?" | sdlc-release-readiness | Release manager |
| "Errors are creeping up" | sdlc-incident-analysis | SRE |
| "The agent keeps making this mistake" | sdlc-continuous-evaluation | Quality engineer |
| "Set this up in my project" | sdlc-setup | Any |

## Try it offline

Python 3.11+ and Git are enough. The demo calls no model.

```sh
git clone https://github.com/anigan/ai-native-sdlc.git
cd ai-native-sdlc
python3 -m sdlc demo
```

The demo runs a fictional tenant-scoped delivery filter through eight checkpoints in a temporary folder. It then changes the specification and proves that the prior design approval no longer counts. The final line should read `Edited specification | returned to design for fresh review`.

Add `--factory` to watch three features move through separate branches at the same time, including one that waits for another to land.

## Install the skills and agents

| Client | Install |
| --- | --- |
| Claude Code | `/plugin marketplace add anigan/ai-native-sdlc` then `/plugin install ai-native-sdlc@ai-native-sdlc` |
| Codex | `codex plugin marketplace add anigan/ai-native-sdlc` then `codex plugin add ai-native-sdlc@ai-native-sdlc` |
| GitHub Copilot CLI | `copilot plugin marketplace add anigan/ai-native-sdlc` then `copilot plugin install ai-native-sdlc@ai-native-sdlc` |

Then open your project and ask for **sdlc-setup**. It previews and adds the command line tool, policies and profiles the skills rely on. To do that without a plugin, see [add to an existing project](#add-to-an-existing-project).

The Codex plugin carries the skills only. Its agent profiles arrive with sdlc-setup. Codex also asks you to trust the plugin's hook before it runs. Use `/hooks` to review it.

## Start a change

Use this repository as a starting point, or [copy the framework into a project](#add-to-an-existing-project). Start your assistant in the repository root. Use synthetic examples in public repositories.

```sh
python3 -m sdlc feature start PAY-42 --title "Filter delivery events by outcome" --author sam --source demo/issue/83 --risk identity
cd ../ai-native-sdlc-worktrees/PAY-42
python3 -m sdlc status PAY-42
```

This creates branch `feature/PAY-42` in its own worktree, so you can start the next feature right away without disturbing this one.

Give the assistant this task.

> Use sdlc-orchestrator for PAY-42. Support staff need to see failed deliveries for their own tenant without scanning every page. Preserve pagination and keep payload bodies private. Draft the intent, list unresolved product decisions and stop for review.

| Client | Entry point | Profiles |
| --- | --- | --- |
| Codex | Ask for the sdlc-orchestrator custom agent or use $sdlc-orchestrate | [.codex/agents](.codex/agents) |
| Claude Code | Run /sdlc-orchestrate with a change ID | [.claude/agents](.claude/agents) |
| GitHub Copilot | Select sdlc-orchestrator in a client with custom agents | [.github/agents](.github/agents) |

Client support and permissions vary. If delegated roles are unavailable, the primary session can read the [routing skill](.agents/skills/sdlc-orchestrate/SKILL.md) and run procedures directly. Independent review still requires a different reviewer. The CLI calls a model only if you enable the [factory](#scale-to-a-software-factory).

## How a change moves

```mermaid
flowchart TD
    A[Intent] -->|Product decision| B[Design and risk]
    B -->|Design accepted| C[Engineering plan]
    C -->|Plan accepted| D[Build and test]
    D --> E[Independent review]
    E -->|Blockers| D
    E -->|Owner decision| F[Release preparation]
    F -->|External authorization and deployment| G[Observe]
    G -->|Incident| A
```

| Checkpoint | Owner | Required evidence |
| --- | --- | --- |
| Intent | Product manager | Problem, scope, success metric and source |
| Design | Architect and security reviewer | Acceptance IDs, interfaces, data flow and elevated-risk threat model |
| Plan | Architect | Ordered paths, test commands, risk and rollback |
| Build | Developer | Changed paths, implementer and full Git revision |
| Test | Quality engineer | Passing run and a test for every acceptance ID |
| Review | Code reviewer | Independent reviewer, zero open blockers and owner decision |
| Release | Release manager | Environment, rehearsal, stop criteria and release decision |
| Observe | SRE | Actual deployment, signal and follow-up |

The orchestrator reads the first incomplete checkpoint. A changed input invalidates its prior decisions and dependent decisions. Use the [operator guide](docs/operations.md) for the exact evidence formats and the [control checklist](policies/controls.md) to adapt policy.

## Nothing is built on a guess

Agents must raise every open question and every assumption. Work on that change stops until a person settles each one.

```sh
python3 -m sdlc ask PAY-42 --stage intent --kind assumption --text "Only support staff need this"
python3 -m sdlc answer PAY-42 Q-1 --by casey --text "Support staff and tenant admins"
python3 -m sdlc answer PAY-42 Q-2 --by casey --confirm
```

- Intent, design and plan cannot be approved while one of their questions is open, and the build cannot start before the plan is approved.
- The document has to cite the answer, so the approver sees it was used. Changing an answer reopens the approvals that relied on it.
- A question raised during the build closes the plan gate again and the build is redone after the answer.
- Phrases such as "we assume that" or "to be confirmed" are refused unless the line cites a settled question.
- The plugin's hook refuses product edits before the plan gate in all three clients. The pull request check refuses them even without the plugin.

No tool can detect an assumption that an agent never mentions. Approvers should still look for one.

## Bugs start with a failing test

Start a bug fix with `--fix`. The agent has to reproduce the bug in a test, see it fail and lock that test before its build is accepted.

```sh
python3 -m sdlc feature start FIX-7 --fix --title "Empty filter shows every tenant" --author sam --source issues/91 --risk identity
python3 -m sdlc lock-test FIX-7 tests/test_filter.py --failure "AssertionError: 3 tenants returned, expected 1"
```

A locked test cannot change. The hook refuses the edit and the branch check refuses the result. If the test is wrong, a person releases it with `unlock-test` and gives a reason. The tool records the failure the agent reports and does not run the test, so the reviewer confirms that it fails on the base branch.

## Work on several features at once

Every change has its own branch, worktree and evidence folder. Open one assistant session per worktree.

```mermaid
flowchart LR
    M1[main] --> A[feature/PAY-42] -->|Review gate and branch check| PR1[Pull request]
    M1 --> B[feature/PAY-43] -->|Review gate and branch check| PR2[Pull request]
    PR1 -->|Merge commit| M2[main]
    PR2 -->|Merge commit| M2
```

```sh
python3 -m sdlc feature list --markdown
python3 -m sdlc feature sync PAY-42
python3 -m sdlc feature check PAY-42
```

`list` shows each feature's next step and any files two features both want. `sync` brings in what has landed on main. `check` decides whether the branch may land, and CI runs the same check on its pull request.

When another feature lands first, your approvals survive as long as it touched none of your files. If it did, the check asks for a new candidate with fresh tests and review. Land with a **merge commit**. Squash and rebase merges discard the reviewed commit, and the release check will then refuse the change. See [parallel features](docs/parallel-and-factory.md).

## Scale to a software factory

The factory is optional and off by default. It opens changes from a backlog, sends each one to the right agent, sends failed work back to the developer, rehearses landing the finished features together and stops wherever a person has to decide.

```sh
python3 -m sdlc factory status --markdown
python3 -m sdlc factory run --passes 10
python3 -m sdlc factory train
```

Turn it on by setting `enabled` to true in [factory.json](policies/factory.json) after choosing a runner and limits. It never records a decision, pushes, merges to main or deploys. Agents it starts use your assistant's normal allowance, so begin with low limits. Read [the factory guide](docs/parallel-and-factory.md#run-the-factory) first.

**Trust boundary.** Decision files are local receipts. They do not authenticate approvers. Enforce real identity, required reviews and environment protection in a separately administered system. This project cannot grant production access or deploy software.

## Operate and evaluate

```sh
python3 -m sdlc dashboard --markdown
python3 -m sdlc signal error-rate 0.04
python3 -m sdlc drift readings.txt
python3 -m sdlc metrics --markdown
python3 tools/render.py --check
python3 -m unittest discover -s tests -v
```

The dashboard covers the changes on the current branch and shows current stage, elevated changes and outstanding decisions. JSON output is the default.

`drift` compares the latest readings with their own history and finds slow change that a fixed limit misses. Give it at least 28 numbers, oldest first. `metrics` reads Git history and shows the hours to each approval, rebuilds and repeated approvals. Both are offline.

The plugin's hook also refuses shell commands that deploy to production. It matches text, so keep a protected pipeline as the real gate.

[Integration instructions](docs/integrations.md) cover GitHub Actions, Azure Pipelines, event imports, monitoring, MCP and scoring live agent trials.

## Add to an existing project

From a clean framework checkout, preview the file list, review it and then apply it to an existing directory on a working branch.

```sh
python3 tools/install.py ../my-project
python3 tools/install.py ../my-project --apply
```

Add `--client claude`, `--client codex` or `--client copilot` to install profiles for some assistants only. If the project already has AGENTS.md, CLAUDE.md or Copilot instructions, add `--append-instructions` to put these rules in a marked section below the existing text.

The installer skips identical files and checks for conflicts before copying. Resolve any other conflict by hand in a separate working copy. It leaves CI workflows, secrets, evidence, local settings and Git history alone. Review the diff and run the verification commands in the target project. Restart the client if needed.

## Maintain the framework

Edit [roles](policies/roles.json), [skills](.agents/skills), [routing](policies/workflow.json), [gate policy](policies/gates.json) and [factory limits](policies/factory.json) at their sources. Changing routing or gate policy reopens the approvals of every change in flight, so do it on its own branch. Run `python3 tools/render.py` after changing roles or skills. It regenerates all three sets of profiles, the Claude skill copies and the plugin manifests. Include the generated files in review. See [AGENTS.md](AGENTS.md) and [REVIEW.md](REVIEW.md).

This implementation adapts the six-stage approach in Anthropic's [The AI-native SDLC playbook](https://claude.com/resources/articles/the-ai-native-sdlc-playbook). The checkpoint schema, CLI, thresholds and examples are project choices.

## License

[MIT](LICENSE). The installer adds a copy at sdlc/LICENSE. Keep it with the installed files.
