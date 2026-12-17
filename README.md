# AI-native SDLC

Take a software change from a request to a reviewed release candidate, then turn operational findings into the next change. Nine agent profiles share eleven skills across Codex, Claude Code and GitHub Copilot. A Python CLI tells the agent what is missing, which role owns the next step and when a human decision is due.

**Try it offline.** Python 3.11+ and Git are enough. No model, credentials or third-party Python packages are required for the demo.

```sh
git clone https://github.com/anigan/ai-native-sdlc.git
cd ai-native-sdlc
python -m sdlc demo
```

The demo runs a fictional tenant-scoped delivery filter through eight checkpoints in a temporary folder. It then changes the specification and proves that the prior design approval no longer counts. The final line should read `Edited specification | returned to design for fresh review`.

Add `--factory` to watch three features move through separate branches at the same time, including one that waits for another to land.

## Start a change

Use this repository as a starting point, or [copy the framework into a project](#add-to-an-existing-project). Start your assistant in the repository root. Use synthetic examples in public repositories.

```sh
python -m sdlc feature start PAY-42 --title "Filter delivery events by outcome" --author sam --source demo/issue/83 --risk identity
cd ../ai-native-sdlc-worktrees/PAY-42
python -m sdlc status PAY-42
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
python -m sdlc feature list --markdown
python -m sdlc feature sync PAY-42
python -m sdlc feature check PAY-42
```

`list` shows each feature's next step and any files two features both want. `sync` brings in what has landed on main. `check` decides whether the branch may land, and CI runs the same check on its pull request.

When another feature lands first, your approvals survive as long as it touched none of your files. If it did, the check asks for a new candidate with fresh tests and review. Land with a **merge commit**. Squash and rebase merges discard the reviewed commit, and the release check will then refuse the change. See [parallel features](docs/parallel-and-factory.md).

## Scale to a software factory

The factory is optional and off by default. It opens changes from a backlog, sends each one to the right agent, sends failed work back to the developer, rehearses landing the finished features together and stops wherever a person has to decide.

```sh
python -m sdlc factory status --markdown
python -m sdlc factory run --passes 10
python -m sdlc factory train
```

Turn it on by setting `enabled` to true in [factory.json](policies/factory.json) after choosing a runner and limits. It never records a decision, pushes, merges to main or deploys. Read [the factory guide](docs/parallel-and-factory.md#run-the-factory) first.

**Trust boundary.** Decision files are local receipts. They do not authenticate approvers. Enforce real identity, required reviews and environment protection in a separately administered system. This project cannot grant production access or deploy software.

## Operate and evaluate

```sh
python -m sdlc dashboard --markdown
python -m sdlc signal error-rate 0.04
python tools/render.py --check
python -m unittest discover -s tests -v
```

The dashboard covers the changes on the current branch and shows current stage, elevated changes and outstanding decisions. JSON output is the default. [Integration instructions](docs/integrations.md) cover GitHub Actions, Azure Pipelines, event imports, monitoring, MCP and scoring live agent trials.

## Add to an existing project

From a clean framework checkout, preview the file list, review it and then apply it to an existing directory on a working branch.

```sh
python tools/install.py ../my-project
python tools/install.py ../my-project --apply
```

The installer skips identical files and checks for conflicts before copying. If instructions or policies already exist, merge those deliberately in a separate working copy. It leaves CI workflows, secrets, evidence, local settings and Git history alone. Review the diff and run the verification commands in the target project. Restart the client if needed.

## Maintain the framework

Edit [roles](policies/roles.json), [skills](.agents/skills), [routing](policies/workflow.json), [gate policy](policies/gates.json) and [factory limits](policies/factory.json) at their sources. Changing routing or gate policy reopens the approvals of every change in flight, so do it on its own branch. Run `python tools/render.py` after changing roles or skills. It regenerates all three sets of profiles and the Claude skill copies. Include the generated files in review. See [AGENTS.md](AGENTS.md) and [REVIEW.md](REVIEW.md).

This implementation adapts the six-stage approach in Anthropic's [The AI-native SDLC playbook](https://claude.com/resources/articles/the-ai-native-sdlc-playbook). The checkpoint schema, CLI, thresholds and examples are project choices.
