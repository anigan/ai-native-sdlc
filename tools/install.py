"""Preview or copy the framework into an existing project without overwriting files."""
import argparse
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
COMMON = ["AGENTS.md", "REVIEW.md", "sdlc", "sdlc/.gitignore", "templates", "policies", "hooks/check_candidate.py",
          ".agents/skills", "tools/render.py", "tools/score.py", "evaluations", "tests/test_branches.py",
          "tests/test_candidate.py", "tests/test_factory.py",
          "tests/test_profiles.py", "tests/test_score.py", "tests/test_workflow.py"]
CLIENTS = [".codex/agents", ".claude/agents", ".claude/skills", "CLAUDE.md",
           ".github/agents", ".github/copilot-instructions.md"]


def sources():
    for name in COMMON + CLIENTS:
        item = ROOT / name
        if item.is_file():
            yield item
        elif item.is_dir():
            for path in sorted(item.rglob("*")):
                if path.is_file() and path.suffix in {".py", ".md", ".toml", ".json"}:
                    yield path
        else:
            raise ValueError(f"Missing source {name}")


def install(target, apply=False):
    dest = target.resolve(strict=True)
    if not dest.is_dir() or dest == ROOT or ROOT in dest.parents:
        raise ValueError("Choose an existing project directory outside this checkout")
    changes = []
    conflicts = []
    for file in sources():
        relative = file.relative_to(ROOT)
        out = dest / relative
        if file.is_symlink() or not file.resolve().is_relative_to(ROOT):
            raise ValueError(f"Unexpected source link: {relative}")
        if not out.resolve().is_relative_to(dest) or out.is_symlink():
            raise ValueError(f"Unsafe destination: {relative}")
        if out.exists():
            if not out.is_file() or out.read_bytes() != file.read_bytes():
                conflicts.append(str(relative))
        else:
            changes.append((file, out))
    if conflicts:
        raise ValueError("Resolve existing files manually before copying: " + ", ".join(conflicts))
    if apply:
        for file, out in changes:
            out.parent.mkdir(exist_ok=True, parents=True)
            with file.open("rb") as src, out.open("xb") as dst:
                shutil.copyfileobj(src, dst)
    return [str(out.relative_to(dest)) for _, out in changes]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("project", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        paths = install(args.project, args.apply)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print("\n".join(paths))
    ignore = args.project / ".gitignore"
    if not ignore.is_file() or "__pycache__" not in ignore.read_text(encoding="utf-8"):
        print("Add __pycache__/ to .gitignore. Branch checks need a clean checkout after tests run.")
    print(len(paths), "files copied" if args.apply else "files proposed. Add --apply to copy.")
