import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from sdlc import __main__ as cli
from sdlc.demo import KEY, REV, advance, fixture, walk
from sdlc.engine import evaluate, init, load, record_decision, signal
from sdlc.events import decode


class Workflow(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def run_cli(self, *args):
        with patch.object(cli, "ARTIFACTS", self.root), patch.object(sys, "argv", ["sdlc", *args]):
            with contextlib.redirect_stdout(io.StringIO()):
                return cli.main()

    def edit(self, name, **values):
        path = self.root / KEY / (name + ".json")
        data = load(path)
        data.update(values)
        path.write_text(json.dumps(data), encoding="utf-8")

    def state(self):
        return evaluate(self.root, KEY)

    def finish(self):
        fixture(self.root)
        self.assertEqual(list(advance(self.root))[-1]["status"], "complete")

    def test_demo(self):
        self.assertIn("returned to design", list(walk(self.root))[-1])

    def test_routine(self):
        path = fixture(self.root, routine=True)
        (path / "threat-model.md").unlink()
        rows = list(advance(self.root))
        self.assertEqual(rows[-1]["status"], "complete")
        self.assertTrue(all("security" not in r["missing"] for r in rows))

    def test_initial_draft_and_protection(self):
        args = self.root, KEY, "sam", "Add filters", ["routine"], "issue/2"
        init(*args)
        self.assertEqual(self.state()["status"], "draft")
        with self.assertRaises(FileExistsError):
            init(*args)
        self.assertEqual(cli.dashboard(self.root)["changes"], 1)

    def test_paths_and_risk(self):
        for key, risks in [("../bad", ["routine"]), (KEY, []), (KEY, ["routine", "ai-tools"]),
                           (KEY, ["invalid"])]:
            with self.assertRaises(ValueError):
                init(self.root, key, "sam", "New request", risks, "issue/2")

    def test_threat_model(self):
        folder = fixture(self.root)
        (folder / "threat-model.md").unlink()
        self.assertEqual(list(advance(self.root))[-1]["stage"], "design")
        self.assertEqual(self.state()["status"], "draft")

    def test_wrong_actor_or_digest(self):
        fixture(self.root)
        current = self.state()["digest"]
        for who, stamp in (("AUTHOR", current), ("independent", "old")):
            with self.assertRaises(ValueError):
                record_decision(self.root, KEY, "intent", "product", who, "link/42", stamp)

    def test_two_distinct_approvers(self):
        fixture(self.root)
        row = list(advance(self.root, "design"))[-1]
        for role in ["product", "security"]:
            if role == "product":
                record_decision(self.root, KEY, "design", role, "alice", "ref/42", row["digest"])
            else:
                with self.assertRaises(ValueError):
                    record_decision(self.root, KEY, "design", role, "Alice", "ref/43", row["digest"])

    def test_changed_scope(self):
        self.finish()
        self.edit("change", title="Changed behaviour")
        self.assertEqual(self.state()["stage"], "intent")

    def test_old_test_revision(self):
        self.finish()
        self.edit("build", revision="1234abcdef" * 4)
        self.assertEqual(self.state()["stage"], "test")

    def test_test_integrity(self):
        self.finish()
        for changes in [dict(passed="true"), dict(passed=False), dict(passed=True, acceptance={"AC-1":"test"})]:
            self.edit("test", **changes)
            self.assertEqual(self.state()["stage"], "test")

    def test_independence_and_blockers(self):
        self.finish()
        for changes in [dict(reviewer="DEV"), dict(reviewer="author"), dict(reviewer="independent", open_blockers=1),
                        dict(open_blockers=False)]:
            self.edit("review", **changes)
            self.assertEqual(self.state()["status"], "draft")
            self.assertEqual(self.state()["stage"], "review")

    def test_target_and_revision(self):
        self.finish()
        args = ("check", KEY, "--through", "release")
        self.assertEqual(self.run_cli(*args, "--revision", REV, "--environment", "staging"), 0)
        for flags in [[], ["--revision", REV], ["--revision", REV, "--environment", "prod"],
                      ["--revision", REV[::-1], "--environment", "staging"]]:
            with self.assertRaises(ValueError):
                self.run_cli(*args, *flags)

    def test_release_change(self):
        self.finish()
        self.edit("release", environment="production")
        self.assertEqual(self.state()["missing"], ["release-manager"])

    def test_rate_edges(self):
        for value, level in [(0, "normal"), (.01, "warn"), (.03, "incident")]:
            self.assertEqual(signal("error-rate", value), level)
        for bad in [-1, 1.1, True, float("nan")]:
            with self.assertRaises(ValueError):
                signal("error-rate", bad)

    def test_incident_loop(self):
        self.finish()
        self.edit("observe", value=.04, follow_up="FIX-2")
        self.assertEqual(self.state()["stage"], "observe")
        self.run_cli("signal", "error-rate", "0.04", "--new-id", "FIX-2", "--author", "oncall",
                     "--source", "alert/84", "--risk", "identity")
        self.assertEqual(self.state()["stage"], "observe")
        file = self.root / "FIX-2/intent.md"
        file.write_text(file.read_text(encoding="utf-8").replace("[TODO]", "Example content"), encoding="utf-8")
        self.assertEqual(self.state()["status"], "complete")

    def test_imports(self):
        path = self.root / "event.json"
        for kind, event in {
            "github": {"issue": {"title": "Title", "html_url": "ref/4", "body": "ignored"}},
            "ado": {"resource": {"fields": {"System.Title": "Title"}, "url": "ref/4"}},
            "azure-monitor": {"data": {"essentials": {"alertRule": "Title", "alertId": "ref/4",
                                                      "monitorCondition": "Fired"}}},
            "mcp": {"title": "Title", "source": "ref/4"}
        }.items():
            path.write_text(json.dumps(event), encoding="utf-8")
            self.assertEqual(decode(kind, path), ("Title", "ref/4"))
        self.run_cli("import-event", "mcp", str(path), KEY, "--author", "mira", "--risk", "ai-tools")
        self.assertTrue(self.state()["elevated"])

    def test_duplicate_fields(self):
        file = self.root / "bad.json"
        file.write_text('{"passed":false,"passed":true}', encoding="utf-8")
        with self.assertRaises(ValueError):
            load(file)
