"""One branch and one worktree per change, and the rules for moving it to the base branch."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from .engine import (POLICY, ROOT, evaluate, human, init, load, meaningful, path_for, regression, require, unique,
                     validate_meta, validate_scope)

PREFIX = "feature/"
# Every decision digest covers these two files. Editing them reopens all changes in flight.
GATE_FILES = {"policies/gates.json", "policies/workflow.json"}


class Stale(ValueError):
    """The base branch moved in a way that needs a new candidate."""


def git(repo, *args, ok=(0,)):
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")}
    done = subprocess.run(["git", *args], cwd=repo, env=env, text=True, encoding="utf-8",
                          errors="surrogateescape", stdin=subprocess.DEVNULL, capture_output=True)
    if done.returncode not in ok:
        detail = (done.stderr or done.stdout).strip() or f"exit {done.returncode}"
        raise ValueError(f"git {args[0]} failed: {detail}")
    return done.stdout


def commit_id(repo, ref):
    require(isinstance(ref, str) and ref and not ref.startswith("-"), "Invalid Git reference")
    return git(repo, "rev-parse", "--verify", "--quiet", "--end-of-options", ref + "^{commit}", ok=(0, 1)).strip()


def is_ancestor(repo, old, new):
    return subprocess.run(["git", "merge-base", "--is-ancestor", old, new], cwd=repo,
                          capture_output=True).returncode == 0


def merge_base(repo, left, right):
    found = git(repo, "merge-base", "--all", left, right, ok=(0, 1)).split()
    require(len(found) == 1, "Branch histories need exactly one merge base. Start a new candidate.")
    return found[0]


def changed(repo, old, new):
    out = git(repo, "diff", "--name-only", "-z", "--no-renames", "--no-ext-diff",
              "--ignore-submodules=none", old, new)
    return {name for name in out.split("\0") if name}


def is_product(name):
    return not name.startswith("artifacts/")


def product(repo, old, new):
    return {name for name in changed(repo, old, new) if is_product(name)}


def dirty(repo):
    parts = git(repo, "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all").split("\0")
    return {item[3:] for item in parts if item}


def covers(scope, name):
    return any(name == item or name.startswith(item.removesuffix("/") + "/") for item in scope)


def overlap(left, right):
    return sorted({a for a in left if covers(right, a.removesuffix("/"))}
                  | {b for b in right if covers(left, b.removesuffix("/"))})


def brief(names):
    names = sorted(names)
    return ", ".join(names[:5]) + (f" and {len(names) - 5} more" if len(names) > 5 else "")


def resolve_base(repo, name="main"):
    """Use whichever of NAME and origin/NAME is ahead. Never guess when they diverged."""
    local, remote = commit_id(repo, name), commit_id(repo, "refs/remotes/origin/" + name)
    require(local or remote, f"No base branch {name}")
    if not remote or (local and is_ancestor(repo, remote, local)):
        return local
    require(not local or is_ancestor(repo, local, remote),
            f"{name} and origin/{name} diverged. Reconcile them or pass --base.")
    return remote


def verify_integration(repo, revision, base, head):
    """Prove HEAD is the reviewed candidate plus already-landed work and nothing else.

    Landed work may be merged in without a new candidate only when it touches none of the
    candidate's files. Each product file then has exactly one source, the candidate or the base.
    """
    require(isinstance(revision, str) and re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", revision),
            "Use a full lower-case commit SHA")
    require(commit_id(repo, revision) and is_ancestor(repo, revision, head),
            "Candidate is not in this history. Fetch full history and land with a merge commit, "
            "not squash or rebase")
    start = merge_base(repo, revision, base)
    absorbed = merge_base(repo, head, base)
    ours = product(repo, start, revision)
    arrived = product(repo, start, absorbed)
    shared = ours & (arrived | product(repo, start, base))
    if shared:
        raise Stale(f"The base branch also changed {brief(shared)}. Sync, then record a new candidate")
    extra = (product(repo, absorbed, head) - ours) | (product(repo, revision, head) - arrived)
    require(not extra, f"Product files changed after the candidate: {brief(extra)}")
    return ours


def verify_landed(repo, revision, head="HEAD"):
    """Check the commit that brought a candidate to the base branch, whatever landed afterwards."""
    head = commit_id(repo, head)
    require(commit_id(repo, revision) and is_ancestor(repo, revision, head),
            "Candidate has not landed here. Squash and rebase merges lose the reviewed commit")
    line = git(repo, "rev-list", "--first-parent", head).split()
    if revision in line:
        return revision
    inside = set(git(repo, "rev-list", "--ancestry-path", f"{revision}..{head}").split())
    landing = [item for item in line if item in inside][-1]
    verify_integration(repo, revision, commit_id(repo, landing + "^1"), landing)
    return landing


def landed(repo, key, base):
    raw = git(repo, "show", f"{base}:artifacts/{key}/build.json", ok=(0, 128))
    if not raw:
        return False
    revision = json.loads(raw, object_pairs_hook=unique).get("revision")
    return bool(isinstance(revision, str) and re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", revision)
                and commit_id(repo, revision) and is_ancestor(repo, revision, base))


def worktrees(repo):
    """Map change IDs to worktree paths. The first listed worktree is the primary checkout."""
    found, path, primary = {}, None, None
    for line in git(repo, "worktree", "list", "--porcelain").splitlines():
        if line.startswith("worktree "):
            path = Path(line[9:])
            primary = primary or path
        elif line.startswith("branch refs/heads/" + PREFIX):
            found[line.removeprefix("branch refs/heads/" + PREFIX)] = path
    return primary, found


def location(repo, key):
    primary, _ = worktrees(repo)
    return primary.parent / f"{primary.name}-worktrees" / key


def commit(repo, message, *paths):
    git(repo, "add", "-A", "--", *paths)
    if git(repo, "diff", "--cached", "--name-only", "--", *paths):
        git(repo, "commit", "-m", message, "--", *paths)


def lock_tests(repo, key, names, failure):
    """Freeze tests that reproduce a bug, before the fix. Only a person can release one."""
    path = path_for(repo / "artifacts", key)
    data = regression(path)
    require(data is not None, f"{key} is not a bug fix. Start it with --fix")
    require(meaningful(failure), "Quote the failure you observed")
    for name in names:
        file = repo / name
        require(is_product(name) and file.is_file() and not file.is_symlink()
                and file.resolve().is_relative_to(repo.resolve()), f"No test file {name}")
        blob = git(repo, "hash-object", f"--path={name}", "--", name).strip()
        require(data["tests"].get(name, blob) == blob, f"{name} changed after it was locked")
        data["tests"][name] = blob
    data["failure"] = failure
    write_regression(path, data)


def unlock_test(repo, key, name, by, reason):
    path = path_for(repo / "artifacts", key)
    data = regression(path)
    require(data and name in data["tests"], f"{name} is not locked")
    human(by)
    require(meaningful(reason), "Give a reason")
    data["unlocked"].append(dict(path=name, blob=data["tests"].pop(name), by=by, reason=reason))
    write_regression(path, data)


def write_regression(path, data):
    (path / "regression.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def broken_locks(repo, key, revision=None):
    """List locked tests that differ in a commit, or in the working files."""
    data = regression(path_for(repo / "artifacts", key)) or dict(tests={})
    found = set()
    for name, blob in data["tests"].items():
        if revision:
            now = git(repo, "rev-parse", "--verify", "--quiet", f"{revision}:{name}", ok=(0, 1, 128)).strip()
        else:
            now = git(repo, "hash-object", f"--path={name}", "--", name).strip() if (repo / name).is_file() else ""
        if now != blob:
            found.add(name)
    return found


def start(repo, key, author, title, risks, source, base, depends_on=(), fix=False):
    path_for(Path("."), key)
    validate_meta(dict(id=key, author=author, title=title, risks=risks, source=source), key)
    validate_scope(dict(paths=["placeholder"], depends_on=list(depends_on)), key)
    branch, path = PREFIX + key, location(repo, key)
    require(not git(repo, "for-each-ref", "refs/heads/" + branch, f"refs/remotes/*/{branch}"),
            f"{branch} already exists. Use feature open {key}")
    require(not git(repo, "ls-tree", base, f"artifacts/{key}"), f"{key} is already on the base branch")
    require(not path.exists(), f"{path} already exists")
    git(repo, "worktree", "add", "--no-track", "-b", branch, str(path), base)
    try:
        folder = init(path / "artifacts", key, author, title, risks, source, fix)
        (folder / "scope.json").write_text(
            json.dumps(dict(paths=[], depends_on=list(depends_on)), indent=2) + "\n", encoding="utf-8")
        commit(path, f"{key}: open change", f"artifacts/{key}")
    except BaseException:
        git(repo, "worktree", "remove", "--force", str(path))
        git(repo, "branch", "-D", branch)
        raise
    return path


def reopen(repo, key, base):
    """Attach a worktree to an existing branch, or to the base for post-landing evidence."""
    path_for(Path("."), key)
    branch, path = PREFIX + key, location(repo, key)
    _, current = worktrees(repo)
    require(key not in current, f"{key} is already open at {current.get(key)}")
    require(not path.exists(), f"{path} already exists")
    remote = git(repo, "for-each-ref", "--format=%(refname)", f"refs/remotes/*/{branch}").split()
    if commit_id(repo, "refs/heads/" + branch):
        git(repo, "worktree", "add", str(path), branch)
    elif remote:
        require(len(remote) == 1, f"Several remotes have {branch}")
        git(repo, "worktree", "add", "--track", "-b", branch, str(path),
            remote[0].removeprefix("refs/remotes/"))
    else:
        require(git(repo, "ls-tree", base, f"artifacts/{key}"), f"No branch or evidence for {key}")
        git(repo, "worktree", "add", "--no-track", "-b", branch, str(path), base)
    return path


def opened(repo, key):
    path_for(Path("."), key)
    _, current = worktrees(repo)
    require(key in current, f"{key} has no worktree. Use feature open {key}")
    return current[key]


def sync(repo, key, base):
    """Merge the base into a branch. Report whether the reviewed candidate still holds."""
    path = opened(repo, key)
    require(not dirty(path), f"Commit or set aside the changes in {path} first")
    try:
        git(path, "merge", "--no-edit", base)
    except ValueError as exc:
        clashes = git(path, "diff", "--name-only", "--diff-filter=U").split("\n")
        if commit_id(path, "MERGE_HEAD"):
            git(path, "merge", "--abort")
        raise ValueError(f"Could not merge the base: {brief(c for c in clashes if c) or exc}") from None
    record = load(path / "artifacts" / key / "build.json")
    if not record.get("revision"):
        return "synced"
    try:
        verify_integration(path, record["revision"], base, "HEAD")
    except ValueError as exc:
        return f"synced, new candidate required. {exc}"
    return "synced, candidate still valid"


def check(repo, key, base, draft=False, through="review"):
    """Decide whether the checked-out feature branch may move to the base branch."""
    head = commit_id(repo, "HEAD")
    touched = changed(repo, merge_base(repo, head, base), head)
    foreign = {n for n in touched if not is_product(n) and not n.startswith(f"artifacts/{key}/")}
    require(not foreign, f"{key} edits another change's evidence: {brief(foreign)}")
    require(not touched & GATE_FILES, "Change gate policy on its own branch. It reopens every change in flight")
    root = repo / "artifacts"
    state = evaluate(root, key)
    early = {name for name in touched if is_product(name)}
    require(not early or "plan" in state["completed"],
            f"Building started before the plan gate. {state['stage']}: {state['reason']}. Files: {brief(early)}")
    if draft:
        return state
    require(not dirty(repo), "The checkout must be clean, including evidence")
    require(through in state["completed"], f"Gate incomplete at {state['stage']}: {state['reason']}")
    scope = path_for(root, key) / "scope.json"
    require(scope.is_file(), "A feature branch needs scope.json in its plan")
    scope = load(scope)
    ours = verify_integration(repo, state["revision"], base, head)
    outside = {name for name in ours if not covers(scope["paths"], name)}
    require(not outside, f"Files outside the approved scope: {brief(outside)}")
    loosened = broken_locks(repo, key, state["revision"])
    require(not loosened, f"The fix changed a locked test: {brief(loosened)}. A person must unlock it")
    for item in scope["depends_on"]:
        require(landed(repo, item, base), f"Land {item} first")
    return state


def gate(repo, branch, base, draft=False):
    """Pull request check. Tracked branches need evidence, others must leave evidence alone."""
    key = branch.removeprefix(PREFIX)
    if branch.startswith(PREFIX) and re.fullmatch(r"[A-Z][A-Z0-9]{0,15}-[1-9][0-9]{0,9}", key):
        state = check(repo, key, base, draft)
        return f"{key} draft is isolated, next stage {state['stage']}" if draft else f"{key} may land"
    touched = {n for n in changed(repo, merge_base(repo, "HEAD", base), "HEAD") if not is_product(n)}
    require(not touched, f"Only {PREFIX}ID branches may edit artifacts: {brief(touched)}")
    return f"{branch} is not a tracked change. No evidence gate was applied"


def blank(key, path=""):
    return dict(id=key, path=str(path), stage="invalid", status="invalid", agent=None, skill=None,
                missing=[], questions=[], completed=[], reason="", elevated=False, scope=[], depends_on=[],
                files=[], dirty=[], behind=0, landed=False, overlaps={})


def survey(repo, base):
    """Describe every open feature worktree, using the gate policy of the calling checkout."""
    rows = []
    for key, path in sorted(worktrees(repo)[1].items()):
        row = blank(key, path)
        rows.append(row)
        try:
            behind, _ = git(path, "rev-list", "--left-right", "--count", f"{base}...HEAD").split()
            row.update(behind=int(behind), dirty=sorted(dirty(path)),
                       files=sorted(product(path, merge_base(path, base, "HEAD"), "HEAD")))
            row["landed"] = landed(repo, key, base) and not row["files"]
            scope = path_for(path / "artifacts", key) / "scope.json"
            if scope.is_file():
                data = load(scope)
                row["depends_on"] = data["depends_on"]
                try:
                    row["scope"] = validate_scope(data, key)["paths"]
                except ValueError:
                    pass  # An unfinished plan. The plan gate reports the reason.
            row.update(evaluate(path / "artifacts", key))
        except (ValueError, OSError, KeyError, TypeError, AttributeError) as exc:
            row.update(stage="invalid", status="invalid", reason=str(exc))
    active = [r for r in rows if not r["landed"]]
    for row in active:
        for other in active:
            if row is not other:
                shared = overlap(row["scope"] + row["files"], other["scope"] + other["files"])
                if shared:
                    row["overlaps"][other["id"]] = shared
    return rows


def close(repo, key, base):
    path = opened(repo, key)
    require(not dirty(path), f"{path} has uncommitted changes")
    require(is_ancestor(repo, PREFIX + key, base), f"{PREFIX + key} has commits that are not on the base branch")
    git(repo, "worktree", "remove", str(path))
    git(repo, "branch", "-D", PREFIX + key)


def require_framework(repo, base):
    require(git(repo, "ls-tree", base, "sdlc/engine.py"),
            "Commit the framework to the base branch first. New worktrees start from it")


def add_parser(actions):
    feature = actions.add_parser("feature", help="Work on several changes at once, one branch each")
    verbs = feature.add_subparsers(dest="verb", required=True)
    for verb, text in {"start": "Create a branch, worktree and evidence folder", "open": "Reattach a worktree",
                       "sync": "Merge the base branch into a feature", "check": "Fail unless a branch may land",
                       "gate": "Check a pull request branch in CI", "close": "Remove a landed worktree and branch", "list": "Show features and overlaps"}.items():
        p = verbs.add_parser(verb, help=text)
        p.add_argument("--base", help="Base commit or branch. Defaults to the newer of main and origin/main")
        p.add_argument("--repo", type=Path, help="Checkout to act on. Defaults to this one, or the open worktree for check")
        if verb == "gate":
            p.add_argument("branch")
        elif verb != "list":
            p.add_argument("id")
        if verb in ("start", "open", "sync"):
            p.add_argument("--fetch", action="store_true", help="Run git fetch origin first")
        if verb == "start":
            for field in ("title", "author", "source"):
                p.add_argument("--" + field, required=True)
            p.add_argument("--risk", action="append", required=True, choices=["routine", *POLICY["sensitive"]])
            p.add_argument("--fix", action="store_true", help="Bug fix. Needs a failing test locked before the code")
            p.add_argument("--after", action="append", default=[], metavar="ID", help="Change that must land first")
        if verb in ("check", "gate"):
            p.add_argument("--draft", action="store_true", help="Check isolation only, for unfinished work")
        if verb == "list":
            p.add_argument("--markdown", action="store_true")


def run(args):
    repo = (args.repo or ROOT).resolve(strict=True)
    if getattr(args, "fetch", False):
        git(repo, "fetch", "origin")
    if args.base:
        base = commit_id(repo, args.base)
        require(base, f"No commit {args.base}")
    else:
        base = resolve_base(repo)
    if args.verb == "list":
        rows = survey(repo, base)
        if not args.markdown:
            print(json.dumps(rows, indent=2))
            return 0
        print("| Change | Next stage | Status | Decisions | Behind | Overlaps |")
        print("| --- | --- | --- | --- | --- | --- |")
        for r in rows:
            status = "landed" if r["landed"] else r["status"]
            print(f"| {r['id']} | {r['stage']} | {status} | {', '.join(r['missing'] or [q['id'] for q in r['questions']]) or '-'} | "
                  f"{r['behind']} | {', '.join(r['overlaps']) or '-'} |")
    elif args.verb == "start":
        require_framework(repo, base)
        path = start(repo, args.id, args.author, args.title, args.risk, args.source, base, args.after, args.fix)
        print(f"{PREFIX + args.id} is open at {path}")
    elif args.verb == "open":
        print(f"{PREFIX + args.id} is open at {reopen(repo, args.id, base)}")
    elif args.verb == "sync":
        print(f"{args.id} {sync(repo, args.id, base)}")
    elif args.verb == "check":
        target = repo if args.repo else worktrees(repo)[1].get(args.id, repo)
        state = check(target, args.id, base, args.draft)
        print(f"{args.id} is isolated, next stage {state['stage']}" if args.draft else
              f"{args.id} may land as {state['revision']}")
    elif args.verb == "gate":
        print(gate(repo, args.branch, base, args.draft))
    elif args.verb == "close":
        close(repo, args.id, base)
        print(f"Closed {PREFIX + args.id}")
    sys.stdout.flush()
    return 0
