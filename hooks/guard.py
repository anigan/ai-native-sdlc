"""Pre-tool hook for Claude Code, Codex and Copilot CLI.

On a feature branch it refuses product edits before the plan gate and edits to a locked failing test.
Anywhere in a project that uses the framework it refuses commands that deploy to production. It reads
commands as text, so treat it as a guardrail. The branch check and a protected pipeline are the gates.
"""
import json
from pathlib import Path
import re
import subprocess
import sys


SHELLS = {"bash", "shell", "powershell", "exec_command", "shell_command"}
READERS = re.compile(r"(?:git|grep|rg|cat|less|head|tail|ls|find|echo|printf|sed|awk|pytest"
                     r"|gh (?:pr|issue|run|search)|python3? -m (?:sdlc|unittest|pytest))\b")
INFRA = re.compile(r"\b(?:kubectl|helm|terraform|tofu|pulumi|az|aws|gcloud|flux|argocd)\b")
CHANGES = re.compile(r"\b(?:apply|upgrade|install|destroy|delete|rollout|promote|publish|sync|up|update|create)\b")
PRODUCTION = re.compile(r"(?i)(?<![a-z])prod(?:uction)?(?![a-z])")


def fields(event):
    """Return a tool call's arguments. Each client names and encodes them differently."""
    tool = event.get("tool_input") or event.get("toolArgs") or {}
    if isinstance(tool, str):
        try:
            tool = json.loads(tool)
        except ValueError:
            tool = {"command": tool}
    return tool if isinstance(tool, dict) else {}


def deploys(event):
    """Return the part of a shell command that changes production, or nothing."""
    tool, name = fields(event), str(event.get("tool_name") or event.get("toolName") or "")
    command = tool.get("command") or tool.get("cmd") or ""
    if name.casefold() not in SHELLS or not isinstance(command, str):
        return ""
    # Text being written or searched is not a command being run.
    command = re.sub(r"(?s)<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n.*?\n\s*\2\b", r"\3", command)
    if READERS.match(command.strip()):
        command = re.sub(r"'[^']*'|\"[^\"]*\"", "''", command)
    for part in re.split(r"&&|\|\||[;|\n]", command):
        part = re.sub(r"^\s*(?:sudo\s+|\w+=\S*\s+)*", "", part).strip()
        if READERS.match(part) or not PRODUCTION.search(command):
            continue
        # The target may sit in a variable or an earlier cd, so production counts anywhere in the command.
        if re.search(r"(?i)(?<![a-z])deploy", part) or (INFRA.search(part) and CHANGES.search(part)):
            return part
    return ""


def targets(event):
    """List the files a tool call edits."""
    tool = fields(event)
    names = [tool[k] for k in ("file_path", "notebook_path", "path") if isinstance(tool.get(k), str)]
    for field in ("command", "input", "patch"):
        if isinstance(tool.get(field), str):
            names += re.findall(r"(?m)^\*\*\* (?:(?:Add|Update|Delete) File|Move to): (.+?)\s*$", tool[field])
    return names


def blocked(event):
    """Return why a tool call must not run, or nothing."""
    here = Path(event.get("cwd") or ".").resolve()
    command = deploys(event)
    if command and any((p / "sdlc/engine.py").is_file() for p in (here, *here.parents)):
        return (f"Agents do not deploy to production: {command[:120]}. Prepare the release evidence, then let a "
                "person or the protected pipeline run it.")
    checked = set()
    for name in targets(event):
        path = (Path(event.get("cwd") or ".") / name).resolve()
        folder = next(parent for parent in path.parents if parent.is_dir())

        def git(*args):
            return subprocess.run(["git", *args], cwd=folder, text=True, capture_output=True).stdout.strip()

        top = git("rev-parse", "--show-toplevel")
        branch = re.fullmatch(r"feature/([A-Z][A-Z0-9]{0,15}-[1-9][0-9]{0,9})",
                              git("symbolic-ref", "--short", "-q", "HEAD"))
        if not top or not branch or not (Path(top) / "sdlc/engine.py").is_file():
            continue
        relative = path.relative_to(Path(top).resolve())
        lock = Path(top) / "artifacts" / branch[1] / "regression.json"
        if lock.is_file() and relative.as_posix() in json.loads(lock.read_text(encoding="utf-8"))["tests"]:
            return (f"{relative.as_posix()} reproduces the bug and is locked. Fix the code instead. If the test is "
                    "wrong, ask a person to run sdlc unlock-test.")
        if top in checked or relative.parts[:1] == ("artifacts",):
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
