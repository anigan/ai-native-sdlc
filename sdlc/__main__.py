"""Command-line interface. All changes are local and explicit."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
import tempfile

from . import branches, factory, insight
from .engine import (ARTIFACTS, CLARIFY, POLICY, ROOT, STAGES, answer, ask, declare, evaluate, init,
                     path_for, record_decision, require, signal)


def dashboard(root):
    rows = []
    require(not root.is_symlink(), "Refusing linked artifact directory")
    for folder in sorted(root.iterdir()) if root.exists() else []:
        if not folder.is_dir():
            continue
        try:
            state = evaluate(root, folder.name)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            # One malformed change must not hide the others.
            state = dict(id=folder.name, title="", elevated=False, completed=[], missing=[], stage="invalid",
                         status="invalid", questions=[], agent=None, skill=None, revision=None, reason=str(exc))
        rows.append(state)
    return dict(changes=len(rows), elevated=sum(r["elevated"] for r in rows),
                by_stage=dict(Counter(r["stage"] for r in rows)),
                pending_approvals=sum(len(r["missing"]) for r in rows),
                open_questions=sum(len(r["questions"]) for r in rows), items=rows)


def report(data):
    print("# SDLC overview\n")
    print(f"{data['changes']} changes | {data['elevated']} elevated | "
          f"{data['pending_approvals']} outstanding decisions | {data['open_questions']} open questions\n")
    print("| Change | Next stage | Owner | Status | Decisions |")
    print("| --- | --- | --- | --- | --- |")
    for row in data["items"]:
        roles = ", ".join(row["missing"] or [q["id"] for q in row["questions"]]) or "-"
        print(f"| {row['id']} | {row['stage']} | {row['agent'] or '-'} | {row['status']} | {roles} |")


def parse():
    parser = argparse.ArgumentParser(prog="python -m sdlc")
    actions = parser.add_subparsers(dest="cmd", required=True)
    new = actions.add_parser("init", help="Scaffold one change")
    new.add_argument("id")
    for field in ["title", "author", "source"]:
        new.add_argument("--" + field, required=True)
    new.add_argument("--risk", action="append", required=True, choices=["routine", *POLICY["sensitive"]])
    new.add_argument("--fix", action="store_true", help="Bug fix. Needs a failing test locked before the code")
    actions.add_parser("status", help="Find the next incomplete stage").add_argument("id")
    gate = actions.add_parser("check", help="Fail unless evidence is complete through a stage")
    gate.add_argument("id")
    gate.add_argument("--through", choices=STAGES, required=True)
    gate.add_argument("--revision", help="Compare candidate SHA, required from build onwards")
    gate.add_argument("--environment", help="Compare environment, required from release onwards")
    decision = actions.add_parser("record", help="Link a human decision already made outside this CLI")
    decision.add_argument("id")
    decision.add_argument("stage", choices=STAGES)
    for field in ("role", "by", "reference", "digest"):
        decision.add_argument("--" + field, required=True)
    query = actions.add_parser("ask", help="Raise a question or assumption for a person to settle")
    query.add_argument("id")
    query.add_argument("--stage", choices=CLARIFY, required=True, help="Earliest stage the answer could change")
    query.add_argument("--kind", choices=["question", "assumption"], required=True)
    query.add_argument("--text", required=True)
    reply = actions.add_parser("answer", help="Record a person's answer. Agents must not run this")
    reply.add_argument("id")
    reply.add_argument("number", help="Clarification such as Q-1")
    reply.add_argument("--by", required=True)
    reply.add_argument("--reference", default="")
    reply.add_argument("--replace", action="store_true")
    choice = reply.add_mutually_exclusive_group(required=True)
    choice.add_argument("--text")
    choice.add_argument("--confirm", action="store_true", help="Accept an assumption as written")
    done = actions.add_parser("declare", help="State that every question and assumption at a stage is recorded")
    done.add_argument("id")
    done.add_argument("stage", choices=CLARIFY)
    lock = actions.add_parser("lock-test", help="Freeze tests that reproduce a bug, before fixing it")
    lock.add_argument("id")
    lock.add_argument("paths", nargs="+")
    lock.add_argument("--failure", required=True, help="The failure you observed")
    free = actions.add_parser("unlock-test", help="Let a locked test change. Agents must not run this")
    free.add_argument("id")
    free.add_argument("path")
    free.add_argument("--by", required=True)
    free.add_argument("--reason", required=True)
    insight.add_parser(actions)
    board = actions.add_parser("dashboard", help="Summarize current work")
    board.add_argument("--markdown", action="store_true")
    watch = actions.add_parser("signal", help="Classify an observed rate and optionally draft a follow-up")
    watch.add_argument("metric", choices=POLICY["signals"])
    watch.add_argument("value", type=float)
    watch.add_argument("--new-id")
    watch.add_argument("--source")
    watch.add_argument("--author")
    watch.add_argument("--risk", action="append", choices=["routine", *POLICY["sensitive"]])
    actions.add_parser("demo", help="Walk a synthetic change in a temporary directory").add_argument(
        "--factory", action="store_true", help="Run three synthetic features in parallel instead")
    branches.add_parser(actions)
    factory.add_parser(actions)
    ingest = actions.add_parser("import-event", help="Convert a saved event to a draft change")
    ingest.add_argument("kind", choices=["github", "ado", "azure-monitor", "mcp"])
    ingest.add_argument("file", type=Path)
    ingest.add_argument("id")
    ingest.add_argument("--author", required=True)
    ingest.add_argument("--risk", action="append", required=True)
    return parser.parse_args()


def main():
    args = parse()
    root = ARTIFACTS
    if args.cmd == "feature":
        return branches.run(args)
    if args.cmd == "factory":
        return factory.run(args)
    if args.cmd in ("drift", "metrics"):
        return insight.run(args)
    if args.cmd == "demo":
        if args.factory:
            from .factory_demo import walk
        else:
            from .demo import walk
        with tempfile.TemporaryDirectory() as tmp:
            for row in walk(Path(tmp)):
                print(row)
        return 0
    if args.cmd == "init":
        init(root, args.id, args.author, args.title, args.risk, args.source, args.fix)
    elif args.cmd == "import-event":
        from .events import decode
        title, source = decode(args.kind, args.file)
        init(root, args.id, args.author, title, args.risk, source)
    elif args.cmd == "record":
        record_decision(root, args.id, args.stage, args.role, args.by, args.reference, args.digest)
    elif args.cmd == "ask":
        ask(root, args.id, args.stage, args.kind, args.text)
    elif args.cmd == "answer":
        answer(root, args.id, args.number, args.by, args.text, args.confirm, args.reference, args.replace)
    elif args.cmd == "declare":
        declare(root, args.id, args.stage)
    elif args.cmd == "lock-test":
        branches.lock_tests(ROOT, args.id, args.paths, args.failure)
    elif args.cmd == "unlock-test":
        branches.unlock_test(ROOT, args.id, args.path, args.by, args.reason)
    elif args.cmd == "dashboard":
        data = dashboard(root)
        if args.markdown:
            report(data)
        else:
            print(json.dumps(data, indent=2))
        return 0
    elif args.cmd == "signal":
        level = signal(args.metric, args.value)
        if args.new_id:
            require(level == "incident", "Only incident readings open an intent")
            folder = init(root, args.new_id, args.author, f"Investigate {args.metric} at {args.value:g}",
                          args.risk, args.source, fix=True)
            template = (ROOT / "templates/incident.md").read_text(encoding="utf-8")
            (folder / "incident.md").write_text(template.replace("{{id}}", args.new_id).replace(
                "[TODO]", f"Observed {args.metric} = {args.value:g}. Confirm impact and duration.", 1),
                encoding="utf-8")
            draft = folder / "intent.md"
            draft.write_text(draft.read_text(encoding="utf-8").replace(
                "[TODO]", f"{args.metric} crossed the incident threshold at {args.value:g}.", 1),
                encoding="utf-8")
        print(json.dumps(dict(level=level, draft=args.new_id)))
        return 0
    result = evaluate(root, args.id)
    print(json.dumps(result, indent=2))
    if args.cmd == "check":
        require(args.through in result["completed"], f"Gate incomplete at {result['stage']}: {result['reason']}")
        if STAGES.index(args.through) >= STAGES.index("build") or args.revision:
            require(args.revision and args.revision == result["revision"], "Candidate revision mismatch")
        if STAGES.index(args.through) >= STAGES.index("release") or args.environment:
            from .engine import load
            target = load(path_for(root, args.id) / "release.json")["environment"]
            require(args.environment and args.environment == target, "Release environment mismatch")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(f"sdlc: {exc}", file=sys.stderr)
        sys.exit(2)
