# AI-native SDLC

Take a software change from a request to a reviewed release candidate, then turn operational findings into the next change. Nine agent profiles share twelve skills across Codex, Claude Code and GitHub Copilot. A Python CLI tells the agent what is missing, which role owns the next step and when a human decision is due.

**Try it offline.** Python 3.11+ and Git are enough. No model, credentials or third-party Python packages are required for the demo.

```sh
git clone https://github.com/anigan/ai-native-sdlc.git
cd ai-native-sdlc
python -m sdlc demo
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

## Nothing is built on a guess

Agents must raise every open question and every assumption. Work on that change stops until a person settles each one.

```sh
python -m sdlc ask PAY-42 --stage intent --kind assumption --text "Only support staff need this"
python -m sdlc answer PAY-42 Q-1 --by casey --text "Support staff and tenant admins"
python -m sdlc answer PAY-42 Q-2 --by casey --confirm
```

- Intent, design and plan cannot be approved while one of their questions is open, and the build cannot start before the plan is approved.
- The document has to cite the answer, so the approver sees it was used. Changing an answer reopens the approvals that relied on it.
- A question raised during the build closes the plan gate again and the build is redone after the answer.
- Phrases such as "we assume that" or "to be confirmed" are refused unless the line cites a settled question.
- The plugin's hook refuses product edits before the plan gate in all three clients. The pull request check refuses them even without the plugin.

No tool can detect an assumption that an agent never mentions. Approvers should still look for one.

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

**Trust boundary.** By default, decision files are local receipts. They do not authenticate approvers. Turn on [attestation](docs/operations.md#bind-approvals-to-identity) to accept a receipt only when GitHub (or another verifier) confirms the same digest, role and actor, and still does. Factory agents run in a rootless container by default with an environment allowlist, no host credentials and a read-only .git mirror. The `host` runner is an explicit opt-in. Still enforce required reviews and environment protection in a separately administered system. This project cannot grant production access or deploy software.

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

Add `--client claude`, `--client codex` or `--client copilot` to install profiles for some assistants only. If the project already has AGENTS.md, CLAUDE.md or Copilot instructions, add `--append-instructions` to put these rules in a marked section below the existing text.

The installer skips identical files and checks for conflicts before copying. Resolve any other conflict by hand in a separate working copy. It leaves CI workflows, secrets, evidence, local settings and Git history alone. Review the diff and run the verification commands in the target project. Restart the client if needed.

## Maintain the framework

Edit [roles](policies/roles.json), [skills](.agents/skills), [routing](policies/workflow.json), [gate policy](policies/gates.json) and [factory limits](policies/factory.json) at their sources. Changing routing or gate policy reopens the approvals of every change in flight, so do it on its own branch. Run `python tools/render.py` after changing roles or skills. It regenerates all three sets of profiles, the Claude skill copies and the plugin manifests. Include the generated files in review. See [AGENTS.md](AGENTS.md) and [REVIEW.md](REVIEW.md).

This implementation adapts the six-stage approach in Anthropic's [The AI-native SDLC playbook](https://claude.com/resources/articles/the-ai-native-sdlc-playbook). The checkpoint schema, CLI, thresholds and examples are project choices.

## License

[MIT](LICENSE). The installer adds a copy at sdlc/LICENSE. Keep it with the installed files.
