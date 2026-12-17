import json
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest

from sdlc import branches, factory
from sdlc.branches import commit_id, git
from sdlc.engine import load
from sdlc.factory_demo import AGENT, ITEMS, decide, new_repo, options, walk

AFTER = "import json, os, sys, time; from pathlib import Path; key, stage = sys.argv[-2:]; own = Path('artifacts', key); "


@unittest.skipUnless(shutil.which("git"), "Git required")
class Factory(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def make(self, items=ITEMS[1:2], **values):
        self.repo, self.cfg = new_repo(self.root, items), options(**values)

    def step(self, command=AGENT):
        lines = []
        moves = factory.one_pass(self.repo, self.cfg, commit_id(self.repo, "main"), command, lines.append)
        return moves, lines

    def items(self):
        return {r["id"]: r for r in factory.overview(self.repo, self.cfg, commit_id(self.repo, "main"))["items"]}

    def until(self, action, key="DEMO-2", agent=AGENT):
        for _ in range(12):
            row = self.items().get(key)
            if row and row["action"] == action:
                return row
            self.step(agent)
            if self.items()[key]["action"] in ("decide", "answer") and action != self.items()[key]["action"]:
                decide(self.repo)
        self.fail(f"{key} never reached {action}: {self.items()[key]}")

    def agent_then(self, code):
        """Run the scripted agent, then misbehave."""
        return [sys.executable, "-c", AFTER + "import subprocess; subprocess.run(json.loads(sys.argv[1]) + [key, stage], "
                "check=True); " + code, json.dumps(AGENT[:-2]), "{id}", "{stage}"]

    def test_demo(self):
        lines = list(walk(self.root))
        self.assertIn("Landed DEMO-2 -> DEMO-1 -> DEMO-3", lines[-1])

    def test_off_by_default(self):
        self.assertFalse(factory.settings()["enabled"])
        self.make()
        args = SimpleNamespace(verb="run", base=None, runner=None, passes=1)
        with self.assertRaisesRegex(ValueError, "factory is off"):
            factory.run(args, self.repo, factory.settings())
        self.assertEqual(branches.worktrees(self.repo)[1], {})

    def test_never_passes_a_gate_alone(self):
        self.make()
        self.until("decide")
        self.assertEqual(self.step()[0], 0)
        path = Path(self.items()["DEMO-2"]["path"])
        self.assertFalse((path / "artifacts/DEMO-2/decisions").exists())

    def test_forbidden_edits_are_quarantined(self):
        own = "(own / 'decisions').mkdir(); (own / 'decisions/x.json').write_text('{}')"
        cases = {"decision": (own, "does not own"), "product": "Path('x.py').write_text('x')",
                 "other change": "Path('artifacts/OPS-1').mkdir(); Path('artifacts/OPS-1/a').write_text('x')",
                 "commit": "Path('x.py').write_text('x'); subprocess.run('git add . && git commit -qm x', shell=True)",
                 "history": "subprocess.run('git checkout -q --detach', shell=True)"}
        for n, (name, code) in enumerate(cases.items()):
            code = code[0] if isinstance(code, tuple) else code
            with self.subTest(name):
                self.root = self.root / str(n)
                self.make()
                self.step(self.agent_then(code))
                self.assertEqual(self.items()["DEMO-2"]["action"], "blocked", self.items())
                self.assertEqual(self.step()[0], 0)

    def test_risk_cannot_be_lowered(self):
        self.make(ITEMS[:1])
        lower = ("p = own / 'change.json'; d = json.loads(p.read_text()); d['risks'] = ['routine']; "
                 "stage == 'design' and p.write_text(json.dumps(d))")
        self.assertIn("lowered the risk", self.until("blocked", "DEMO-1", self.agent_then(lower))["detail"])

    def test_questions_stop_the_line(self):
        self.make()
        self.step()
        row = self.items()["DEMO-2"]
        self.assertEqual(row["action"], "answer")
        self.assertIn("Q-1 (assumption): Exports contain metadata only", row["detail"])
        self.assertEqual(self.step()[0], 0)

    def test_agent_cannot_answer_or_drop_a_question(self):
        cases = {"own answer": "(own / 'answers').mkdir(); (own / 'answers/Q-1-x.json').write_text('{}')",
                 "dropped": "stage == 'design' and (own / 'clarifications.json').write_text("
                            "json.dumps(dict(declared=['intent', 'design'], items=[])))"}
        for n, (name, code) in enumerate(cases.items()):
            with self.subTest(name):
                self.root = self.root / str(n)
                self.make()
                self.assertRegex(self.until("blocked", agent=self.agent_then(code))["detail"],
                                 "does not own|removed or reworded")

    def test_question_during_build_reopens_the_plan(self):
        self.make()
        code = ("from sdlc.engine import ask; stage == 'build' and len(json.loads((own / 'clarifications.json')"
                ".read_text())['items']) == 1 and ask(Path('artifacts'), key, 'plan', 'question', 'Keep the old format?')")
        agent = self.agent_then(code)
        agent[2] = f"import sys; sys.path.insert(0, {str(factory.ROOT)!r}); " + agent[2]
        for _ in range(12):
            self.step(agent)
            row = self.items()["DEMO-2"]
            if "Q-2" in row["detail"]:
                break
            decide(self.repo)
        self.assertEqual((row["stage"], row["action"]), ("plan", "answer"))
        own = Path(row["path"]) / "artifacts/DEMO-2"
        self.assertEqual(load(own / "build.json")["revision"], "")

    def test_bug_fix_in_the_factory(self):
        item = dict(ITEMS[1], fix=True)
        lock = ("sys.path.insert(0, %r); from sdlc.branches import lock_tests; stage == 'build' and "
                "lock_tests(Path.cwd(), key, ['app/export.py'], 'AssertionError: reproduced'); " % str(factory.ROOT))
        self.make([item])
        self.until("land", agent=self.agent_then(lock))
        self.root = self.root / "b"
        self.make([item])
        row = self.until("blocked", agent=self.agent_then(lock + "stage == 'build' and "
                                                          "Path('app/export.py').write_text('weaker')"))
        self.assertIn("edited a locked test: app/export.py", row["detail"])

    def test_scope_is_enforced_during_build(self):
        self.make()
        row = self.until("blocked", agent=self.agent_then("stage == 'build' and Path('other.py').write_text('x')"))
        self.assertIn("outside the approved scope: other.py", row["detail"])

    def test_failed_test_returns_to_developer_with_a_limit(self):
        self.make(max_rework=2)
        fail = ("p = own / 'test.json'; d = json.loads(p.read_text()); d['passed'] = False; "
                "stage == 'test' and p.write_text(json.dumps(d))")
        self.assertIn("Rejected 3 times", self.until("blocked", agent=self.agent_then(fail))["detail"])
        log = git(Path(self.items()["DEMO-2"]["path"]), "log", "--format=%s")
        self.assertEqual(log.count("DEMO-2: implement"), 3)

    def test_idle_failing_and_slow_agents_stop(self):
        for code, text in (("pass", "No progress after 2"), ("sys.exit(3)", "exited with 3")):
            with self.subTest(code):
                self.root = self.root / str(len(code))
                self.make()
                row = self.until("blocked", agent=[sys.executable, "-c", "import sys; " + code])
                self.assertIn(text, row["detail"])
        log = self.root / "slow.log"
        self.assertIn("stopped after", factory.execute(
            [sys.executable, "-c", "import time; time.sleep(60)"], self.root, log, 0.01))
        self.assertIn("could not start", factory.execute(["no-such-agent"], self.root, log, 1))

    def test_limits_and_unblock(self):
        self.make(ITEMS, max_active=2)
        self.step([sys.executable, "-c", "raise SystemExit(1)"])
        self.assertEqual(set(self.items()), {"DEMO-1", "DEMO-2"})
        self.step([sys.executable, "-c", "raise SystemExit(1)"])
        self.assertEqual(self.items()["DEMO-1"]["action"], "blocked")
        factory.run(SimpleNamespace(verb="unblock", base=None, id="DEMO-1"), self.repo, self.cfg)
        self.assertEqual(self.items()["DEMO-1"]["action"], "dispatch")
        self.cfg["max_awaiting"] = 1
        self.step()
        self.cfg["max_active"] = 3
        self.assertEqual(self.step()[0], 0)
        self.assertNotIn("DEMO-3", self.items())

    def test_overlapping_builds_take_turns(self):
        items = [dict(ITEMS[0], id="DEMO-1", risks=["routine"]), {k: v for k, v in ITEMS[2].items() if k != "depends_on"}]
        self.make(items)
        self.until("land", "DEMO-1")
        row = self.items()["DEMO-3"]
        self.assertEqual((row["action"], row["detail"]), ("wait", "DEMO-1 holds app/query.py"))

    def test_train_holds_a_change_that_breaks_the_combination(self):
        self.make([ITEMS[0], ITEMS[1]])
        self.cfg["verify"] = [[sys.executable, "-c", "import os; assert len(os.listdir('app')) < 2"]]
        self.until("land", "DEMO-1")
        self.until("land", "DEMO-2")
        main = commit_id(self.repo, "main")
        result = factory.train(self.repo, self.cfg, main)
        self.assertEqual(result["land_in_order"], ["DEMO-1"])
        self.assertIn("after merging", result["held"]["DEMO-2"])
        self.assertEqual(commit_id(self.repo, "main"), main)

    def test_refresh_after_shared_file_lands(self):
        self.make()
        row = self.until("land")
        app = self.repo / "app"
        app.mkdir()
        # The same content on both sides merges cleanly but still needs a fresh test and review.
        app.joinpath("export.py").write_text("# DEMO-2\n", encoding="utf-8")
        branches.commit(self.repo, "same file", ".")
        self.assertEqual(self.items()["DEMO-2"]["action"], "refresh")
        self.step()
        self.assertEqual(self.items()["DEMO-2"]["stage"], "test")
        self.assertEqual(load(Path(row["path"]) / "artifacts/DEMO-2/build.json")["revision"],
                         commit_id(Path(row["path"]), "HEAD~1"))

    def test_single_run_and_bad_backlog(self):
        self.make()
        with factory.single_run(self.repo):
            with self.assertRaisesRegex(ValueError, "Another factory run"):
                with factory.single_run(self.repo):
                    pass
        with factory.single_run(self.repo):
            pass
        (self.repo / "backlog.json").write_text(json.dumps([ITEMS[0], ITEMS[0]]), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Duplicate ID"):
            factory.read_backlog(self.repo, self.cfg)
