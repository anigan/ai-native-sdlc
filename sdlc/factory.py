"""Run many changes at once. Agents do the drafting, people keep every gate.

Off by default. Each pass opens backlog items, sends one bounded task per change to a configured
agent command, checks what the agent touched, and commits it to that change's own branch. It never
records a decision, pushes, merges to the base branch or deploys.
"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import contextlib
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import signal as signals
import subprocess
import sys
import tempfile

from . import branches
from .branches import GATE_FILES, PREFIX, Stale, brief, changed, commit_id, covers, dirty, git, is_product
from .engine import FLOW, ROOT, STAGES, CLARIFY, clarifications, evaluate, load, path_for, regression, require, validate_meta, validate_scope

# Files each stage may write inside artifacts/ID. Everything else there is off limits to agents.
WRITES = {"intent": {"intent.md"}, "design": {"spec.md", "threat-model.md", "change.json"},
          "plan": {"plan.md", "scope.json"}, "build": {"build.md", "build.json", "regression.json"},
          "test": {"tests.md", "test.json"}, "review": {"review.md", "review.json"},
          "release": {"release.md", "release.json"}, "observe": {"observation.md", "observe.json"}}
RUNNING = set()
for _files in WRITES.values():
    _files.add("clarifications.json")  # Any agent may ask. None may answer.
COUNTS = ("max_active", "max_agents", "max_awaiting", "max_attempts", "max_rework", "timeout_minutes")


def settings(path=ROOT / "policies/factory.json"):
    cfg = load(path)
    require(isinstance(cfg, dict) and type(cfg.get("enabled")) is bool, "Set enabled in factory.json")
    for name in COUNTS:
        require(type(cfg.get(name)) is int and cfg[name] > 0, f"{name} must be a positive integer")
    require(isinstance(cfg.get("stages"), list) and set(cfg["stages"]) <= set(STAGES), "Unknown factory stage")
    for command in [*cfg["runners"].values(), *cfg["verify"]]:
        require(isinstance(command, list) and command and all(isinstance(x, str) for x in command),
                "Write each command as a list of arguments")
    require(cfg["runner"] in cfg["runners"], "runner must name an entry in runners")
    return cfg


def store(repo):
    """Local run state shared by all worktrees. It lives under .git and is never committed."""
    folder = Path(git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()) / "sdlc-factory"
    folder.mkdir(exist_ok=True)
    return folder


def read_state(repo):
    file = store(repo) / "state.json"
    return load(file) if file.exists() else {}


def write_state(repo, state):
    file = store(repo) / "state.json"
    fresh = file.with_suffix(".tmp")
    fresh.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    os.replace(fresh, file)


@contextlib.contextmanager
def single_run(repo):
    lock = store(repo) / "lock"
    try:
        handle = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise ValueError(f"Another factory run is active (process {lock.read_text() or 'unknown'}). "
                         f"If it is gone, delete {lock}") from None
    try:
        os.write(handle, str(os.getpid()).encode())
        os.close(handle)
        yield
    finally:
        lock.unlink(missing_ok=True)


def read_backlog(repo, cfg):
    file = repo / cfg["backlog"]
    if not file.exists():
        return []
    items = load(file)
    require(isinstance(items, list), "The backlog is a JSON list, highest priority first")
    for item in items:
        require(isinstance(item, dict) and {"id", "title", "author", "source", "risks"} <= set(item)
                <= {"id", "title", "author", "source", "risks", "depends_on", "fix"},
                "Backlog items need id, title, author, source, risks and optional depends_on and fix")
        require(type(item.get("fix", False)) is bool, "fix is true or false")
        path_for(Path("."), item["id"])
        validate_meta(item, item["id"])
        validate_scope(dict(paths=["placeholder"], depends_on=item.get("depends_on", [])), item["id"])
    require(len({i["id"] for i in items}) == len(items), "Duplicate ID in the backlog")
    return items


def record_of(row, stage):
    file = path_for(Path(row["path"]) / "artifacts", row["id"]) / (stage + ".json")
    data = load(file)
    require(isinstance(data, dict), f"Expected object for {stage}")
    return data


def rejected(row):
    """A failed test run or open blocker against the current candidate goes back to the developer."""
    if row["stage"] not in ("test", "review"):
        return False
    record = record_of(row, row["stage"])
    if record.get("revision") != record_of(row, "build").get("revision"):
        return False
    if row["stage"] == "test":
        return record.get("passed") is False and bool(record.get("run"))
    return type(record.get("open_blockers")) is int and record["open_blockers"] > 0


def triage(repo, cfg, base, rows, state):
    """Give every open change one next action."""
    order = {item["id"]: n for n, item in enumerate(read_backlog(repo, cfg))}
    # A blocked change stays visible even when its worktree lost the branch.
    rows = rows + [branches.blank(k) for k in state if state[k].get("blocked") and k not in {r["id"] for r in rows}]
    rows = sorted(rows, key=lambda r: (order.get(r["id"], len(order)), r["id"]))
    past_plan = STAGES.index("build")
    holders = [r for r in rows if not r["landed"] and "plan" in r["completed"]
               and (r["files"] or r["stage"] == "complete" or STAGES.index(r["stage"]) > past_plan)]
    for row in rows:
        own = f"artifacts/{row['id']}/"
        note = state.get(row["id"], {})

        def set_action(action, detail=""):
            row.update(action=action, detail=detail)

        if note.get("blocked"):
            set_action("blocked", note["blocked"])
        elif row["status"] == "invalid":
            set_action("blocked", row["reason"])
        elif any(not name.startswith(own) for name in row["dirty"]):
            set_action("busy", "Uncommitted work outside its evidence folder")
        elif row["landed"] and row["stage"] not in cfg["stages"]:
            set_action("landed", f"Next: {row['stage']}")
        elif "review" in row["completed"] and not row["landed"]:
            try:
                path = Path(row["path"])
                if row["dirty"]:
                    set_action("commit", "Evidence to commit before landing")
                else:
                    branches.check(path, row["id"], base)
                    set_action("land", "Open or merge its pull request")
            except Stale as exc:
                set_action("refresh", str(exc))
            except (ValueError, OSError, KeyError, TypeError) as exc:
                set_action("hold", str(exc))
        elif row["status"] == "clarify":
            set_action("answer", "; ".join(f"{q['id']} ({q['kind']}): {q['text']}" for q in row["questions"]))
        elif row["status"] == "awaiting":
            set_action("decide", ", ".join(row["missing"]))
        elif row["stage"] not in cfg["stages"]:
            set_action("person", f"{row['stage']} is not delegated")
        else:
            rework = rejected(row)
            waiting = [d for d in row["depends_on"] if not branches.landed(repo, d, base)]
            if row["stage"] == "build" and waiting:
                set_action("wait", "Needs " + ", ".join(waiting) + " on the base branch")
                continue
            if row["stage"] == "build" and row not in holders:
                clash = {h["id"]: branches.overlap(row["scope"], h["scope"] + h["files"]) for h in holders}
                clash = {k: v for k, v in clash.items() if v}
                if clash:
                    set_action("wait", "; ".join(f"{k} holds {brief(v)}" for k, v in clash.items()))
                    continue
                holders.append(row)
            stage = "build" if rework else row["stage"]
            row.update(task=stage, rework=rework)
            set_action("dispatch", ("Rework: " if rework else "") + f"sdlc-{FLOW[stage]['agent']}")
    return rows


def intake(repo, cfg, base, rows):
    """Choose backlog items to open, limited by open work and by the decision queue."""
    started = {r["id"] for r in rows}
    active = sum(not r["landed"] for r in rows)
    room = cfg["max_active"] - active
    if sum(r["action"] in ("answer", "decide", "land") for r in rows) >= cfg["max_awaiting"]:
        return []
    chosen = []
    for item in read_backlog(repo, cfg):
        if len(chosen) >= room:
            break
        ref = PREFIX + item["id"]
        if (item["id"] in started or git(repo, "ls-tree", base, f"artifacts/{item['id']}")
                or git(repo, "for-each-ref", "refs/heads/" + ref, f"refs/remotes/*/{ref}")):
            continue
        chosen.append(item)
    return chosen


def prompt(row):
    stage, key = row["task"], row["id"]
    item = FLOW[stage]
    files = ", ".join(f"artifacts/{key}/{name}" for name in sorted(WRITES[stage]))
    lines = [f"You are working unattended in a dedicated worktree for change {key}, stage {stage}.",
             f"Read AGENTS.md and follow .agents/skills/sdlc-{item['skill']}/SKILL.md as the sdlc-{item['agent']} role.",
             f"The gate currently reports: {row['reason']}."]
    if stage == "build":
        lines.append(f"Edit only {files} and product files inside these paths: {', '.join(row['scope'])}. "
                     "Include the tests named in the plan. The factory commits your work and fills in "
                     "revision and implementer.")
        if row.get("rework"):
            lines.append(f"The candidate was rejected. Read artifacts/{key}/{row['stage']}.json and its "
                         "Markdown report, then fix the cause without weakening a test.")
    else:
        lines.append(f"Edit only {files}. Do not change product files. Take the candidate revision from "
                     f"artifacts/{key}/build.json when the stage needs one.")
    if stage == "build" and regression(path_for(Path(row["path"]) / "artifacts", key)) is not None:
        lines.append("This is a bug fix. Write a test that reproduces it, see it fail, then run python3 -m sdlc lock-test "
                     f"{key} PATH --failure TEXT before touching the code. Never edit a locked test.")
    if stage == "test":
        lines.append("If a check fails or a criterion has no test, set passed to false, record the run and explain why.")
    if stage == "review":
        lines.append("You did not write this change. Report what you can prove. The factory fills in reviewer.")
    if stage == "plan":
        lines.append("List every product file or directory the build needs in scope.json, as narrowly as you can. "
                     "Changes with overlapping paths cannot be built at the same time.")
    lines.append("Never guess. For anything the source or an earlier answer does not settle, run python3 -m sdlc ask "
                 f"{key} --stage STAGE --kind question --text TEXT, with --kind assumption for anything you would "
                 "otherwise assume. STAGE is the earliest of intent, design or plan the answer could change. Then stop. "
                 "A person will answer before you continue.")
    if stage in CLARIFY:
        lines.append(f"Read the files in artifacts/{key}/answers and cite each settled Q number where its answer is used. "
                     f"Run python3 -m sdlc declare {key} {stage} only when nothing is left to ask.")
    lines.append("Never write an answer or a decision record, commit, push, "
                 "switch branch or touch another change. Stop when this stage is drafted.")
    return "\n".join(lines)


def stop(child):
    """End an agent and anything it left running in the background."""
    with contextlib.suppress(ProcessLookupError, PermissionError):
        if os.name == "posix":
            os.killpg(child.pid, signals.SIGKILL)
        else:
            child.kill()


def execute(command, cwd, log, minutes):
    """Run without a shell and stop the whole process group at the time limit."""
    with log.open("wb") as out:
        try:
            child = subprocess.Popen(command, cwd=cwd, stdin=subprocess.DEVNULL, stdout=out,
                                     stderr=subprocess.STDOUT, start_new_session=os.name == "posix")
        except OSError as exc:
            return f"could not start {command[0]}: {exc.strerror}"
        RUNNING.add(child)
        try:
            code = child.wait(timeout=minutes * 60)
        except subprocess.TimeoutExpired:
            return f"stopped after {minutes} minutes"
        finally:
            stop(child)
            child.wait()
            RUNNING.discard(child)
    return f"exited with {code}" if code else ""


def inspect(row, before, meta, scope, raised, locked):
    """Return the reason an agent's edits cannot be accepted, or nothing."""
    path, key, stage = Path(row["path"]), row["id"], row["task"]
    if git(path, "symbolic-ref", "--quiet", "HEAD", ok=(0, 1)).strip() != f"refs/heads/{PREFIX}{key}":
        return "The agent left its branch"
    if not branches.is_ancestor(path, before, "HEAD"):
        return "The agent rewrote history"
    touched = changed(path, before, "HEAD") | dirty(path)
    own = {f"artifacts/{key}/{name}" for name in WRITES[stage]}
    stray = {n for n in touched if not is_product(n)} - own
    if stray:
        return f"The agent wrote evidence it does not own: {brief(stray)}"
    files = {n for n in touched if is_product(n)}
    if stage != "build" and files:
        return f"Only the developer may change product files: {brief(files)}"
    outside = {n for n in files if n in GATE_FILES or not covers(scope, n)}
    if outside:
        return f"The agent edited files outside the approved scope: {brief(outside)}"
    now = clarifications(path_for(path / "artifacts", key))
    if now["items"][:len(raised["items"])] != raised["items"]:
        return "The agent removed or reworded a question instead of waiting for its answer"
    if (set(raised["declared"]) ^ set(now["declared"])) - {stage}:
        return "The agent declared a stage it was not working on"
    kept = regression(path_for(path / "artifacts", key))
    if locked is not None and (kept is None or kept["unlocked"] != locked["unlocked"]
                               or not locked["tests"].items() <= kept["tests"].items()):
        return "The agent released a locked test"
    if branches.broken_locks(path, key):
        return f"The agent edited a locked test: {brief(branches.broken_locks(path, key))}"
    if stage == "design":
        now = load(path_for(path / "artifacts", key) / "change.json")
        if {k: v for k, v in now.items() if k != "risks"} != {k: v for k, v in meta.items() if k != "risks"}:
            return "The agent changed the identity of the change"
        if not set(meta["risks"]) - {"routine"} <= set(now["risks"]):
            return "The agent lowered the risk classification"
    return ""


def stamp(path, key, **values):
    """Fill in facts the factory knows first hand: which commit, and which agent it ran."""
    stage = "review" if "reviewer" in values else "build"
    file = path_for(path / "artifacts", key) / (stage + ".json")
    data = dict(load(file), **values)
    file.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def dispatch(repo, cfg, base, row, command):
    """Run one agent on one change. Return a problem, or nothing when its work was committed."""
    path, key, stage = Path(row["path"]), row["id"], row["task"]
    role = "sdlc-" + FLOW[stage]["agent"]
    own = f"artifacts/{key}"
    if row["dirty"]:
        branches.commit(path, f"{key}: record evidence", own)
    if stage == "build" and row["behind"]:
        branches.sync(repo, key, base)  # Build on what has landed, including dependencies.
    before = commit_id(path, "HEAD")
    meta = load(path_for(path / "artifacts", key) / "change.json")
    raised = clarifications(path_for(path / "artifacts", key))
    locked = regression(path_for(path / "artifacts", key))
    logs = store(repo) / "logs"
    logs.mkdir(exist_ok=True)
    log = logs / f"{key}-{stage}-{datetime.now(timezone.utc):%Y%m%dT%H%M%S%f}.log"
    row["log"] = str(log)
    values = {"{prompt}": prompt(row), "{role}": role, "{id}": key, "{stage}": stage, "{python}": sys.executable}
    failure = execute([values.get(part, part) for part in command], path, log, cfg["timeout_minutes"])
    problem = inspect(row, before, meta, row["scope"], raised, locked)
    if problem:
        return dict(blocked=f"{problem}. Nothing from this run was committed by the factory. Log: {log}")
    loose = {n for n in dirty(path) if is_product(n)}
    if failure:
        if loose:
            return dict(blocked=f"Agent {failure} and left product edits uncommitted. Log: {log}")
        return dict(failure=f"Agent {failure}. Log: {log}")
    asked = len(clarifications(path_for(path / "artifacts", key))["items"]) > len(raised["items"])
    if stage == "build":
        if loose:
            branches.commit(path, f"{key}: implement\n\nSdlc-Agent: {role}", *loose)
        head = commit_id(path, "HEAD")
        revision = record_of(row, "build").get("revision")
        fresh = branches.product(path, before, head)
        if not asked and (fresh or not revision and branches.product(path, branches.merge_base(path, base, head), head)):
            stamp(path, key, revision=head, implementer=role)
    if stage == "review":
        stamp(path, key, reviewer=role)
    branches.commit(path, f"{key}: draft {stage} evidence\n\nSdlc-Agent: {role}", own)
    return {}


def refresh(repo, base, row):
    """The base changed files this candidate also changed. Merge it and reopen test and review."""
    path = Path(row["path"])
    branches.sync(repo, row["id"], base)
    stamp(path, row["id"], revision=commit_id(path, "HEAD"))
    branches.commit(path, f"{row['id']}: new candidate after sync", f"artifacts/{row['id']}")


def one_pass(repo, cfg, base, command, say=print):
    """Advance every change that can move without a person. Return the number of moves."""
    state = read_state(repo)
    rows = triage(repo, cfg, base, branches.survey(repo, base), state)
    new = intake(repo, cfg, base, rows)
    for item in new:
        branches.start(repo, item["id"], item["author"], item["title"], item["risks"], item["source"],
                       base, item.get("depends_on", []), item.get("fix", False))
        say(f"{item['id']}: opened from the backlog")
    if new:
        rows = triage(repo, cfg, base, branches.survey(repo, base), state)
    moves = len(new)
    for row in rows:
        try:
            if row["action"] == "commit":
                branches.commit(Path(row["path"]), f"{row['id']}: record evidence", f"artifacts/{row['id']}")
            elif row["action"] == "refresh":
                refresh(repo, base, row)
            else:
                continue
            moves += 1
            say(f"{row['id']}: {row['action']}")
        except (ValueError, OSError) as exc:
            state.setdefault(row["id"], {})["blocked"] = str(exc)
            say(f"{row['id']}: blocked. {exc}")
    tasks = []
    for row in rows:
        note = state.setdefault(row["id"], {})
        if row["action"] != "dispatch" or note.get("blocked"):
            continue
        if row["rework"]:
            note["rework"] = note.get("rework", 0) + 1
            if note["rework"] > cfg["max_rework"]:
                note["blocked"] = f"Rejected {note['rework']} times. A person should look at the design"
                say(f"{row['id']}: blocked. {note['blocked']}")
                continue
        tasks.append(row)

    def work(row):
        try:
            return dispatch(repo, cfg, base, row, command)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            return dict(blocked=str(exc))

    pool = ThreadPoolExecutor(max_workers=cfg["max_agents"])
    try:
        for row, outcome in zip(tasks, pool.map(work, tasks)):
            note = state[row["id"]]
            moves += 1
            if outcome.get("blocked"):
                note["blocked"] = outcome["blocked"]
            else:
                after = evaluate(Path(row["path"]) / "artifacts", row["id"])
                still = [after["stage"], after["status"], after["reason"]]
                stuck = still == [row["stage"], row["status"], row["reason"]] and not rejected(dict(row, **after))
                note["attempts"] = note.get("attempts", 0) + 1 if stuck or outcome.get("failure") else 0
                if note["attempts"] >= cfg["max_attempts"]:
                    note["blocked"] = (outcome.get("failure") or
                                       f"No progress after {note['attempts']} attempts: {after['reason']}")
            if note.get("blocked"):
                say(f"{row['id']}: blocked. {note['blocked']}")
            else:
                result = "made no progress, will retry" if stuck else f"drafted, now {after['stage']} {after['status']}"
                say(f"{row['id']}: {row['task']} {outcome.get('failure') or result}")
    finally:
        # Reached early on Ctrl-C. Agents run in their own process groups, so end them here.
        pool.shutdown(wait=False, cancel_futures=True)
        for child in list(RUNNING):
            stop(child)
        pool.shutdown()
        write_state(repo, {k: v for k, v in state.items() if any(v.values())})
    return moves


def overview(repo, cfg, base):
    rows = triage(repo, cfg, base, branches.survey(repo, base), read_state(repo))
    keys = ("id", "stage", "action", "detail", "missing", "questions", "digest", "path", "overlaps")
    return dict(enabled=cfg["enabled"], totals=dict(Counter(r["action"] for r in rows)),
                opening=[i["id"] for i in intake(repo, cfg, base, rows)],
                items=[{k: r[k] for k in keys if k in r} for r in rows])


def train(repo, cfg, base):
    """Rehearse landing every ready change in order, in a throwaway worktree.

    Each change is checked against the result of the ones before it, so clashes between features
    show up here and not on the base branch.
    """
    rows = triage(repo, cfg, base, branches.survey(repo, base), read_state(repo))
    queue = [r for r in rows if r["action"] == "land"]
    done, held = [], {}
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / "train"
        git(repo, "worktree", "add", "--detach", str(stage), base)
        try:
            tip = base
            while queue:
                # A change waits behind any queued change it depends on.
                names = {r["id"] for r in queue}
                row = next((r for r in queue if not names & set(r["depends_on"])), queue[0])
                queue.remove(row)
                try:
                    branches.check(Path(row["path"]), row["id"], tip)
                    git(stage, "merge", "--no-ff", "--no-edit", PREFIX + row["id"])
                    for n, command in enumerate(cfg["verify"]):
                        log = store(repo) / f"train-{row['id']}-{n}.log"
                        problem = execute([sys.executable if c == "{python}" else c for c in command],
                                          stage, log, cfg["timeout_minutes"])
                        require(not problem, f"{' '.join(command)} {problem} after merging. Log: {log}")
                    tip = commit_id(stage, "HEAD")
                    done.append(row["id"])
                except (ValueError, OSError, KeyError, TypeError) as exc:
                    held[row["id"]] = str(exc)
                git(stage, "reset", "--hard", tip)
                git(stage, "clean", "-ffdx")
        finally:
            git(repo, "worktree", "remove", "--force", str(stage))
    return dict(land_in_order=done, held=held)


def add_parser(actions):
    main = actions.add_parser("factory", help="Run a backlog through the workflow with agents. Off by default")
    verbs = main.add_subparsers(dest="verb", required=True)
    for verb, text in {"status": "Show the next action for every change. Changes nothing",
                       "run": "Advance everything that does not need a person",
                       "train": "Rehearse landing all ready changes together",
                       "unblock": "Let the factory pick up a change again"}.items():
        p = verbs.add_parser(verb, help=text)
        p.add_argument("--base", help="Base commit or branch. Defaults to the newer of main and origin/main")
        if verb == "status":
            p.add_argument("--markdown", action="store_true")
        if verb == "run":
            p.add_argument("--passes", type=int, default=1, help="Stop after this many passes, or when idle")
            p.add_argument("--runner", help="Override the configured runner")
        if verb == "unblock":
            p.add_argument("id")


def run(args, repo=ROOT, cfg=None):
    cfg = cfg or settings()

    def current():
        base = commit_id(repo, args.base) if args.base else branches.resolve_base(repo)
        require(base, f"No commit {args.base}")
        return base

    if args.verb == "unblock":
        with single_run(repo):
            state = read_state(repo)
            require(args.id in state, f"{args.id} is not blocked")
            del state[args.id]
            write_state(repo, state)
        print(f"{args.id} is available again")
    elif args.verb == "train":
        with single_run(repo):
            print(json.dumps(train(repo, cfg, current()), indent=2))
    elif args.verb == "status":
        data = overview(repo, cfg, current())
        if not args.markdown:
            print(json.dumps(data, indent=2))
            return 0
        print("# Factory\n\n" + (", ".join(f"{n} {a}" for a, n in data["totals"].items()) or "No open changes"))
        print(f"\nNext from the backlog: {', '.join(data['opening']) or 'none'}\n")
        print("| Change | Stage | Action | Detail |\n| --- | --- | --- | --- |")
        for row in data["items"]:
            detail = " ".join(row["detail"].split()).replace("|", "\\|")
            print(f"| {row['id']} | {row['stage']} | {row['action']} | {detail} |")
    else:
        require(cfg["enabled"], "The factory is off. Set enabled to true in policies/factory.json "
                                "after reviewing the runner command and limits")
        name = args.runner or cfg["runner"]
        require(name in cfg["runners"], f"No runner {name}")
        require(args.passes > 0, "Use at least one pass")
        branches.require_framework(repo, current())
        with single_run(repo):
            for _ in range(args.passes):
                if not one_pass(repo, cfg, current(), cfg["runners"][name]):
                    break
        print("Waiting on people or finished. See factory status --markdown")
    return 0
