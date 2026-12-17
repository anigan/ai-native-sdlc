import json
from pathlib import Path
import shutil
import tempfile
import unittest

from sdlc.branches import commit, git
from sdlc.insight import drift, metrics, readings

FLAT = [0.02, 0.03, 0.04] * 10


class Drift(unittest.TestCase):
    def test_tiers(self):
        self.assertEqual(drift(FLAT)["tier"], "log")
        self.assertEqual(drift(FLAT[:-1])["tier"], "normal")
        self.assertEqual(drift(FLAT + [0.3])["tier"], "propose")
        self.assertEqual(drift(FLAT + [0.051])["tier"], "diagnose")

    def test_slow_drift_below_every_single_limit(self):
        result = drift(FLAT + [0.034] * 8)
        self.assertEqual((result["tier"], result["rules"]), ("diagnose", ["the last 8 are all above the mean"]))
        self.assertIn("4 of the last 5 are more than 1 sigma above", drift(FLAT + [0.04] * 4)["rules"])
        self.assertIn("below", " ".join(drift(FLAT + [0.02] * 8)["rules"]))

    def test_flat_baseline_never_proposes(self):
        self.assertEqual(drift([0] * 30)["tier"], "normal")
        self.assertEqual(drift([0] * 30 + [1])["tier"], "diagnose")

    def test_bad_input(self):
        for bad in ([1] * 27, [1] * 30 + [float("nan")], [1] * 30 + [True], ["1"] * 30, {}):
            with self.assertRaises(ValueError):
                drift(bad)

    def test_formats(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "r"
            for text in ("[1, 2.5]", "1\n2.5\n", "1, 2.5"):
                file.write_text(text, encoding="utf-8")
                self.assertEqual(readings(file), [1, 2.5])


@unittest.skipUnless(shutil.which("git"), "Git required")
class Metrics(unittest.TestCase):
    def test_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            git(repo, "init", "-q", "-b", "main")
            for name, value in {"user.name": "T", "user.email": "t@example.invalid", "commit.gpgsign": "false",
                                "core.hooksPath": ".git/none"}.items():
                git(repo, "config", name, value)
            clock = 1_700_000_000

            def save(hours, **files):
                for name, text in files.items():
                    file = repo / "artifacts/PAY-1" / name.replace("__", "/")
                    file.parent.mkdir(parents=True, exist_ok=True)
                    file.write_text(text, encoding="utf-8")
                commit(repo, "step", ".")
                git(repo, "-c", "core.editor=true", "commit", "--amend", "--no-edit", f"--date=@{clock + hours * 3600}")

            import os
            from unittest.mock import patch
            steps = [(0, {"change.json": "{}"}), (2, {"decisions__intent-product-aa.json": "{}"}),
                     (5, {"decisions__design-product-bb.json": "{}", "answers__Q-1-cc.json": "{}"}),
                     (6, {"decisions__design-product-dd.json": "{}"}),
                     (7, {"build.json": json.dumps(dict(revision="a" * 40))}),
                     (8, {"build.json": json.dumps(dict(revision="b" * 40))})]
            for hours, files in steps:
                with patch.dict(os.environ, GIT_COMMITTER_DATE=f"@{clock + hours * 3600} +0000"):
                    save(hours, **files)
            row = metrics(repo)["items"][0]
            self.assertEqual(row, dict(id="PAY-1", hours_to_gate=dict(intent=2.0, design=3.0), rebuilds=1,
                                       repeat_approvals=1, questions_answered=1))
