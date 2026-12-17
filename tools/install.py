"""Preview or copy the framework into an existing project without overwriting files."""
import argparse
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
COMMON = ["AGENTS.md", "REVIEW.md", "sdlc", "sdlc/.gitignore", "sdlc/LICENSE", "templates", "policies",
          "hooks/check_candidate.py", "hooks/guard.py",
          ".agents/skills", "tools/render.py", "tools/score.py", "evaluations", "tests/test_branches.py",
          "tests/test_candidate.py", "tests/test_clarify.py", "tests/test_factory.py",
          "tests/test_insight.py", "tests/test_skills.py",
          "tests/test_profiles.py", "tests/test_score.py", "tests/test_workflow.py"]
CLIENTS = {"codex": [".codex/agents"], "claude": [".claude/agents", ".claude/skills", "CLAUDE.md"],
           "copilot": [".github/agents", ".github/copilot-instructions.md"]}
# Projects often have these already, so their rules can be added as a marked section.
INSTRUCTIONS = {"AGENTS.md", "CLAUDE.md", ".github/copilot-instructions.md"}
START, END = "<!-- sdlc:start -->", "<!-- sdlc:end -->"


def appended(existing, addition):
    """Add or refresh the marked section and keep everything around it."""
    block = f"{START}\n{addition.strip()}\n{END}"
    if START not in existing and END not in existing:
        return existing.rstrip() + "\n\n" + block + "\n"
    before, start, rest = existing.partition(START)
    _, end, after = rest.partition(END)
    if not start or not end or START in after or END in after:
        raise ValueError("Repair the sdlc:start and sdlc:end markers first")
    return before + block + after


def sources(clients=None):
    for name in COMMON + [item for c in CLIENTS if not clients or c in clients for item in CLIENTS[c]]:
        item = ROOT / name
        if item.is_file():
            yield item
        elif item.is_dir():
            for path in sorted(item.rglob("*")):
                if path.is_file() and path.suffix in {".py", ".md", ".toml", ".json"}:
                    yield path
        else:
            raise ValueError(f"Missing source {name}")


def install(target, apply=False, clients=None, append=False):
    dest = target.resolve(strict=True)
    if not dest.is_dir() or dest == ROOT or ROOT in dest.parents:
        raise ValueError("Choose an existing project directory outside this checkout")
    changes = []
    merges = []
    conflicts = []
    for file in sources(clients):
        relative = file.relative_to(ROOT)
        out = dest / relative
        if file.is_symlink() or not file.resolve().is_relative_to(ROOT):
            raise ValueError(f"Unexpected source link: {relative}")
        if not out.resolve().is_relative_to(dest) or out.is_symlink():
            raise ValueError(f"Unsafe destination: {relative}")
        if out.exists():
            if out.is_file() and out.read_bytes() == file.read_bytes():
                continue
            if append and out.is_file() and relative.as_posix() in INSTRUCTIONS:
                with out.open(encoding="utf-8", newline="") as src:
                    existing = src.read()
                merged = appended(existing, file.read_text(encoding="utf-8"))
                if merged != existing:
                    merges.append((out, merged))
            else:
                conflicts.append(str(relative))
        else:
            changes.append((file, out))
    if conflicts:
        hint = " Use --append-instructions to add a marked section to instruction files." if (
            INSTRUCTIONS & {Path(c).as_posix() for c in conflicts}) else ""
        raise ValueError("Resolve existing files manually before copying: " + ", ".join(conflicts) + "." + hint)
    if apply:
        for file, out in changes:
            out.parent.mkdir(exist_ok=True, parents=True)
            with file.open("rb") as src, out.open("xb") as dst:
                shutil.copyfileobj(src, dst)
        for out, text in merges:
            with out.open("w", encoding="utf-8", newline="") as dst:
                dst.write(text)
    return [str(out.relative_to(dest)) for _, out in changes] + [
        f"{out.relative_to(dest)} (section added)" for out, _ in merges]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("project", type=Path)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--client", action="append", choices=list(CLIENTS),
                        help="Install profiles for this assistant only. Repeat for several. Default is all")
    parser.add_argument("--append-instructions", action="store_true",
                        help="Add a marked section to existing AGENTS.md, CLAUDE.md or Copilot instructions")
    args = parser.parse_args()
    try:
        paths = install(args.project, args.apply, args.client, args.append_instructions)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print("\n".join(paths))
    ignore = args.project / ".gitignore"
    if not ignore.is_file() or "__pycache__" not in ignore.read_text(encoding="utf-8"):
        print("Add __pycache__/ to .gitignore. Branch checks need a clean checkout after tests run.")
    print(len(paths), "files copied" if args.apply else "files proposed. Add --apply to copy.")
