"""Run from a clean Git checkout in CI before accepting a candidate."""
import argparse
from pathlib import Path
import re
import subprocess
import sys


def git(root, *args):
    return subprocess.run(["git", *args], cwd=root, text=True, capture_output=True,
                          check=True).stdout.strip()


def verify_tree(root, revision):
    if not re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", revision):
        raise ValueError("Use a full lower-case commit SHA")
    if Path(git(root, "rev-parse", "--show-toplevel")).resolve() != root.resolve():
        raise ValueError("Run from the Git root")
    git(root, "merge-base", "--is-ancestor", revision, "HEAD")
    if git(root, "status", "--porcelain", "--untracked-files=all"):
        raise ValueError("The checkout must be clean, including evidence")
    git(root, "diff", "--quiet", "--no-ext-diff", revision, "HEAD", "--", ".", ":(exclude)artifacts/**")


def verify_shared(root, revision, landed, base):
    """Parallel work: allow other changes that landed, and nothing else, next to the candidate."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from sdlc import branches
    if Path(git(root, "rev-parse", "--show-toplevel")).resolve() != root.resolve():
        raise ValueError("Run from the Git root")
    if git(root, "status", "--porcelain", "--untracked-files=all"):
        raise ValueError("The checkout must be clean, including evidence")
    if landed:
        branches.verify_landed(root, revision)
    else:
        branches.verify_integration(root, revision, branches.commit_id(root, base), "HEAD")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("id")
    p.add_argument("--revision", required=True)
    p.add_argument("--through", choices=["build", "test", "review", "release", "observe"], default="review")
    p.add_argument("--environment")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--base", help="On a feature branch, allow work merged in from this base")
    mode.add_argument("--landed", action="store_true", help="On the base branch, verify the landing commit")
    args = p.parse_args()
    if args.landed or args.base:
        verify_shared(Path.cwd(), args.revision, args.landed, args.base)
    else:
        verify_tree(Path.cwd(), args.revision)
    command = [sys.executable, "-m", "sdlc", "check", args.id,
               "--through", args.through, "--revision", args.revision]
    if args.environment:
        command.extend(["--environment", args.environment])
    return subprocess.call(command)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, subprocess.CalledProcessError) as exc:
        detail = (getattr(exc, "stderr", "") or "").strip() or exc
        print(f"Candidate verification failed. Check history, clean state and source drift. {detail}",
              file=sys.stderr)
        sys.exit(2)
