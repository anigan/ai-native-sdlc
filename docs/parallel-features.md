# Parallel features


Each change gets a branch named feature/ID, a worktree beside the repository and its own artifacts/ID folder. The commands work offline on local branches. Add `--fetch` to start, open or sync to fetch origin first. The base is main or origin/main, whichever is ahead. Pass `--base` to choose another.

| Command | Result |
| --- | --- |
| `feature start ID` | Creates the branch, worktree and evidence from the base and commits the empty templates. `--after ID` names a change that must land first |
| `feature list` | Shows stage, pending decisions, commits behind the base and overlapping files for every open worktree |
| `feature sync ID` | Merges the base and says whether the candidate still holds. A conflict leaves the branch as it was |
| `feature check ID` | Fails unless the branch may land |
| `feature open ID` | Reattaches a worktree, or opens a fresh one for release evidence after landing |
| `feature close ID` | Removes the worktree and branch once everything on it is on the base |

Run them as `python -m sdlc feature ...`. Commit the framework to main before the first start, because every worktree is created from it.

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
5. The candidate stays inside scope.json, and its prerequisites have landed.

Rule 4 compares files, not behaviour. Two features can still break each other through different files. Run the test suite on the combined result before merging, either in CI with the branch up to date.

### From branch to main

1. Push feature/ID and open a draft pull request. Mark it ready when review is complete.
2. Merge with a merge commit. The reviewed commit has to stay in history.
3. Run `feature close ID`, then `feature open ID` for release and observation evidence. Land that through a second pull request. Only evidence may change on it.
4. On main, check the release with `python hooks/check_candidate.py ID --through release --revision SHA --environment NAME --landed`.

On GitHub, protect main with three settings. Require the verify job. Require branches to be up to date. Allow merge commits only.
