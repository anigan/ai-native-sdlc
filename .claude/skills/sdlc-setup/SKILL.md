---
name: sdlc-setup
description: "Installs or checks the SDLC framework in a project. Use when asked to set up the AI-native SDLC, or when another sdlc skill reports that the sdlc/ folder is missing."
---

The sdlc skills and agents need files inside the project: the sdlc/ command line tool, policies, templates and AGENTS.md rules. This skill puts them there.

1. Work from the root of the project's Git repository, on a working branch. If sdlc/ already exists, run python3 -m sdlc dashboard, report the result and stop.
2. Find the framework source. As a Claude Code plugin it is "${CLAUDE_PLUGIN_ROOT}". If that text is not a real folder containing tools/install.py, look two folders above the folder that holds this skill's own folder. Otherwise ask the person to clone https://github.com/anigan/ai-native-sdlc outside the project.
3. Ask which assistants the team uses: claude, codex, copilot or all. Preview with python3 "SOURCE/tools/install.py" . --client NAME, repeating --client as needed. Show the file list.
4. If AGENTS.md, CLAUDE.md or .github/copilot-instructions.md already exists, explain that --append-instructions adds a marked section at the end and leaves the existing text alone. Any other conflict needs the person to resolve it. Never overwrite a file.
5. After the person agrees, run the same command with --apply. Then run python3 tools/render.py --check, python3 -m unittest discover -s tests and python3 -m sdlc demo. Report the results and ask the person to review and commit the files to the main branch before starting a change.
6. Leave the factory off. Tell the person to restart the assistant if the new skills or agents do not appear.
