"""Pre-edit hook for Claude Code, Codex and Copilot CLI.

Refuses product edits on a feature branch until its plan gate passes. It covers the file editing
tools. Shell commands can still write files, which the branch check catches.
"""
import json
from pathlib import Path
import re
import subprocess
import sys


def targets(event):
    """List the files a tool call edits. Each client names its fields differently."""
    tool = event.get("tool_input") or event.get("toolArgs") or {}
    if isinstance(tool, str):
        try:
            tool = json.loads(tool)
        except ValueError:
            tool = {"command": tool}
    if not isinstance(tool, dict):
        return []
    names = [tool[k] for k in ("file_path", "notebook_path", "path") if isinstance(tool.get(k), str)]
    for field in ("command", "input", "patch"):
        if isinstance(tool.get(field), str):
            names += re.findall(r"(?m)^\*\*\* (?:(?:Add|Update|Delete) File|Move to): (.+?)\s*$", tool[field])
    return names


def blocked(event):
    """Return why an edit must wait, or nothing."""
    checked = set()
    for name in targets(event):
        path = (Path(event.get("cwd") or ".") / name).resolve()
        folder = next(parent for parent in path.parents if parent.is_dir())

        def git(*args):
            return subprocess.run(["git", *args], cwd=folder, text=True, capture_output=True).stdout.strip()

        top = git("rev-parse", "--show-toplevel")
        branch = re.fullmatch(r"feature/([A-Z][A-Z0-9]{0,15}-[1-9][0-9]{0,9})",
                              git("symbolic-ref", "--short", "-q", "HEAD"))
        if not top or not branch or not (Path(top) / "sdlc/engine.py").is_file() or top in checked:
            continue
        parts = path.relative_to(Path(top).resolve()).parts
        if parts and parts[0] == "artifacts":
            continue
        checked.add(top)
        check = subprocess.run([sys.executable, "-m", "sdlc", "check", branch[1], "--through", "plan"],
                               cwd=top, text=True, capture_output=True)
        if check.returncode:
            return (f"{branch[1]} may not be built yet. {check.stderr.strip()}. "
                    "Settle every question, assumption and plan decision with a person first.")
    return ""


if __name__ == "__main__":
    try:
        reason = blocked(json.load(sys.stdin))
    except Exception as exc:  # Some clients refuse every edit when a hook crashes.
        print(f"sdlc plan check skipped: {exc}", file=sys.stderr)
        sys.exit(0)
    if reason:
        # All three clients accept this shape, and it carries the reason back to the agent.
        print(json.dumps(dict(hookSpecificOutput=dict(
            hookEventName="PreToolUse", permissionDecision="deny", permissionDecisionReason=reason))))
