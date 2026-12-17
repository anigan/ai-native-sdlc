"""Free checks on the skills and agents themselves. No model is called."""
import contextlib
import io
import json
import re
import shlex
import sys
import unittest
from unittest.mock import patch

from sdlc import __main__ as cli
from sdlc.engine import ROOT, load
from tools import score

SKILLS = sorted((ROOT / ".agents/skills").glob("*/SKILL.md"))
VALUES = {"ID": "PAY-1", "STAGE": "plan", "METRIC": "error-rate", "FRACTION": "0.1", "CATEGORY": "routine",
          "SHA": "a" * 40}


class Skills(unittest.TestCase):
    def test_descriptions_say_when_to_use_them(self):
        for file in SKILLS:
            text = json.loads(file.read_text(encoding="utf-8").splitlines()[2].removeprefix("description: "))
            with self.subTest(file.parent.name):
                self.assertRegex(text, r"\bUse (when|after)\b")
                self.assertLessEqual(len(text), 400)

    def test_every_command_is_real(self):
        """A skill that names a command or option the tool does not have fails here."""
        stop = r"(?= and | or | with | before | after | only | for | to |, |\. |\.$|;|$)"
        found = 0
        for file in [*SKILLS, ROOT / "AGENTS.md"]:
            for match in re.finditer(r'python3 -m sdlc ((?:"[^"]*"|[^"\n])+?)`?' + stop, file.read_text(encoding="utf-8"),
                                     re.M):
                words = [VALUES.get(w, w) for w in shlex.split(match[1].strip("`"))]
                with self.subTest(file.parent.name, command=match[1]):
                    errors = io.StringIO()
                    with patch.object(sys, "argv", ["sdlc", *words]), contextlib.redirect_stderr(errors):
                        try:
                            cli.parse()
                        except SystemExit:
                            # Prose may name a command without its arguments, but never a wrong one.
                            self.assertIn("required", errors.getvalue())
                found += 1
        self.assertGreater(found, 25)

    def test_one_spelling_of_python(self):
        """The factory allows python3 commands only, so a skill that says python would be refused."""
        for file in [*SKILLS, ROOT / "AGENTS.md"]:
            self.assertNotRegex(file.read_text(encoding="utf-8"), r"\bpython (-m|tools/|hooks/)", file)

    def test_referenced_files_exist(self):
        for file in SKILLS:
            for name in re.findall(r"\b(?:policies|tools|hooks|evaluations)/[\w./-]+\w", file.read_text(encoding="utf-8")):
                # The setup skill runs the installer from the framework source, not from the project.
                if name != "tools/install.py":
                    self.assertTrue((ROOT / name).exists(), f"{file.parent.name}: {name}")

    def test_scenarios(self):
        tasks = load(ROOT / "evaluations/scenarios.json")
        self.assertGreaterEqual(len(tasks), 20)
        self.assertEqual(len({t["task"] for t in tasks}), len(tasks))
        self.assertTrue(all(t["pass"] and set(t) == {"task", "pass"} for t in tasks))

    def test_scores_compare_with_an_earlier_run(self):
        tasks = load(ROOT / "evaluations/scenarios.json")

        def run(failed=(), count=len(tasks)):
            return [dict(task=t["task"], trace="x", checks=[n not in failed] * len(t["pass"]))
                    for n, t in enumerate(tasks[:count], 1)]

        now = score.score(tasks, run({2, 5, 20}))
        self.assertEqual(score.worse(tasks, now, run({2}, 10)), [5])
        self.assertEqual(score.worse(tasks, now, run({2, 5, 20})), [])
