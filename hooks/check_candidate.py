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


def main():
    p = argparse.ArgumentParser()
    p.add_argument("id")
    p.add_argument("--revision", required=True)
    p.add_argument("--through", choices=["build", "test", "review", "release", "observe"], default="review")
    p.add_argument("--environment")
    args = p.parse_args()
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
        print(f"Candidate verification failed. Check history, clean state and source drift. {exc}",
              file=sys.stderr)
        sys.exit(2)
