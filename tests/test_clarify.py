import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from hooks.guard import blocked, targets
from sdlc.branches import check, commit, commit_id, git, lock_tests, start
from sdlc.demo import KEY, advance, fixture
from sdlc.engine import answer, ask, declare, evaluate, load, record_decision

ROOT = Path(__file__).resolve().parents[1]


class Clarify(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = fixture(self.root, routine=True)

    def state(self):
        return evaluate(self.root, KEY)

    def add(self, name, text):
        file = self.path / name
        file.write_text(file.read_text(encoding="utf-8") + f"\n{text}\n", encoding="utf-8")

    def test_open_question_stops_intent(self):
        ask(self.root, KEY, "intent", "question", "Which tenants may use this?")
        row = self.state()
        self.assertEqual((row["stage"], row["status"], row["missing"]), ("intent", "clarify", []))
        self.assertEqual(row["questions"][0]["text"], "Which tenants may use this?")
        with self.assertRaisesRegex(ValueError, "No matching outstanding gate"):
            record_decision(self.root, KEY, "intent", "product", "casey", "ref/1", "x")

    def test_answer_must_be_used_then_approved(self):
        ask(self.root, KEY, "intent", "question", "Which tenants may use this?")
        answer(self.root, KEY, "Q-1", "casey", "Only paid tenants")
        self.assertIn("Reflect the answer to Q-1", self.state()["reason"])
        self.add("intent.md", "Paid tenants only (Q-1).")
        self.assertEqual(self.state()["status"], "awaiting")

    def test_assumption_needs_a_person(self):
        ask(self.root, KEY, "design", "assumption", "Payloads stay in one region")
        self.assertEqual(list(advance(self.root))[-1]["status"], "clarify")
        for who in ("sdlc-architect", "SDLC-developer", "not a handle"):
            with self.assertRaises(ValueError):
                answer(self.root, KEY, "Q-1", who, confirmed=True)
        answer(self.root, KEY, "Q-1", "casey", confirmed=True)
        self.add("spec.md", "Single region (Q-1).")
        self.assertEqual(self.state()["status"], "awaiting")

    def test_incomplete_answers(self):
        ask(self.root, KEY, "intent", "question", "Which tenants may use this?")
        for values in (dict(text="TBD"), dict(text=""), dict(confirmed=True)):
            with self.assertRaises(ValueError):
                answer(self.root, KEY, "Q-1", "casey", **values)
        self.assertEqual(self.state()["status"], "clarify")

    def test_late_question_reopens_plan_and_build(self):
        self.assertEqual(list(advance(self.root))[-1]["status"], "complete")
        ask(self.root, KEY, "plan", "question", "Keep the old sort order?")
        self.assertEqual((self.state()["stage"], self.state()["status"]), ("plan", "clarify"))
        answer(self.root, KEY, "Q-1", "casey", "Yes, keep it")
        self.add("plan.md", "Keep the sort order (Q-1).")
        self.assertEqual(self.state()["missing"], ["engineering"])
        self.assertEqual(list(advance(self.root))[-1]["stage"], "build")

    def test_changed_answer_or_wording_reopens(self):
        ask(self.root, KEY, "intent", "question", "Which tenants may use this?")
        answer(self.root, KEY, "Q-1", "casey", "Only paid tenants")
        self.add("intent.md", "Q-1 settled.")
        self.assertIn("intent", list(advance(self.root))[-1]["completed"])
        with self.assertRaisesRegex(ValueError, "already answered"):
            answer(self.root, KEY, "Q-1", "casey", "All tenants")
        answer(self.root, KEY, "Q-1", "casey", "All tenants", replace=True)
        self.assertEqual((self.state()["stage"], self.state()["status"]), ("intent", "awaiting"))
        data = load(self.path / "clarifications.json")
        data["items"][0]["text"] = "Something easier?"
        (self.path / "clarifications.json").write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(self.state()["status"], "clarify")

    def test_declaration_and_file_are_required(self):
        (self.path / "clarifications.json").write_text('{"declared": [], "items": []}', encoding="utf-8")
        self.assertIn("Declare that every question", self.state()["reason"])
        declare(self.root, KEY, "intent")
        self.assertEqual(self.state()["status"], "awaiting")
        (self.path / "clarifications.json").unlink()
        self.assertIn("Missing clarifications.json", self.state()["reason"])

    def test_assumptions_hidden_in_prose(self):
        original = (self.path / "intent.md").read_text(encoding="utf-8")
        for text in ("We assume tenants are in one region.", "Retention is to be confirmed.", "Assumptions: none big",
                     "Presumably admins only."):
            (self.path / "intent.md").write_text(original + text + "\n", encoding="utf-8")
            self.assertIn("as a clarification", self.state()["reason"], text)
        for text in ("The job calls AssumeRole with a scoped role.", "It can assume the role sdlc-ci."):
            (self.path / "intent.md").write_text(original + text + "\n", encoding="utf-8")
            self.assertEqual(self.state()["status"], "awaiting", text)


@unittest.skipUnless(shutil.which("git"), "Git required")
class BuildGuard(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name).resolve() / "project"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        for name, value in {"user.name": "T", "user.email": "t@example.invalid", "commit.gpgsign": "false",
                            "core.hooksPath": ".git/none"}.items():
            git(self.repo, "config", name, value)
        for name in ("sdlc", "policies", "templates"):
            shutil.copytree(ROOT / name, self.repo / name, ignore=shutil.ignore_patterns("__pycache__"))
        commit(self.repo, "framework", ".")
        self.path = start(self.repo, "PAY-1", "sam", "Say hello", ["routine"], "issue/1", commit_id(self.repo, "main"))

    def event(self, **tool):
        return dict(cwd=str(self.path), tool_input=tool)

    def test_hook_for_each_client(self):
        patch = "*** Begin Patch\n*** Add File: src/new/app.py\n+x\n*** End Patch"
        calls = {"claude": self.event(file_path=str(self.path / "app.py")), "codex": self.event(command=patch),
                 "copilot": self.event(path="app.py"),
                 "copilot native": dict(cwd=str(self.path), toolArgs=json.dumps(dict(path="app.py")))}
        for client, event in calls.items():
            with self.subTest(client):
                self.assertIn("PAY-1 may not be built yet", blocked(event))
        self.assertEqual(blocked(self.event(file_path=str(self.path / "artifacts/PAY-1/intent.md"))), "")
        self.assertEqual(blocked(dict(cwd=str(self.repo), tool_input=dict(path="app.py"))), "")
        self.assertEqual(blocked(self.event(command="ls")), "")
        self.assertEqual(targets({"tool_input": None}), [])

    def test_hook_reply(self):
        done = subprocess.run([sys.executable, str(ROOT / "hooks/guard.py")], text=True, capture_output=True,
                              input=json.dumps(self.event(path="app.py")))
        reply = json.loads(done.stdout)["hookSpecificOutput"]
        self.assertEqual((done.returncode, reply["permissionDecision"]), (0, "deny"))
        self.assertIn("may not be built yet", reply["permissionDecisionReason"])

    def test_locked_test_cannot_be_edited(self):
        path = start(self.repo, "FIX-1", "sam", "Fix filter", ["routine"], "issue/2", commit_id(self.repo, "main"), fix=True)
        (path / "test_a.py").write_text("assert fixed", encoding="utf-8")
        lock_tests(path, "FIX-1", ["test_a.py"], "AssertionError: every tenant returned")
        event = dict(cwd=str(path), tool_input=dict(path="test_a.py"))
        self.assertIn("test_a.py reproduces the bug", blocked(event))
        self.assertIn("may not be built yet", blocked(dict(event, tool_input=dict(path="app.py"))))

    def test_production_commands(self):
        def run(command, tool="Bash", cwd=None):
            return blocked(dict(cwd=str(cwd or self.repo), tool_name=tool, tool_input=dict(command=command)))

        for command in ("make deploy ENV=production", "kubectl --context prod apply -f app.yaml",
                        "cd infra/prod && terraform apply -auto-approve", "ENV=production ./deploy.sh",
                        "gh workflow run deploy.yml -f env=prod", "bash -c 'npm run deploy -- --prod'",
                        "git pull && vercel deploy --prod"):
            self.assertIn("do not deploy", run(command), command)
        self.assertIn("do not deploy", run("./deploy.sh prod", "powershell", self.repo / "sdlc"))
        for command in ("make deploy ENV=staging", "terraform plan -var env=prod", "git commit -m 'deploy; production'",
                        "grep -rn 'deploy production' .", "cat > r.md <<'EOF'\ndeploy to production\nEOF",
                        "python3 -m sdlc ask PAY-1 --stage plan --kind question --text 'Deploy; to production when?'",
                        "pytest tests/test_deploy_production.py", "npm install --production"):
            self.assertEqual(run(command), "", command)
        self.assertEqual(run("make deploy ENV=production", cwd=self.repo.parent), "")

    def test_hook_never_breaks_a_client(self):
        done = subprocess.run([sys.executable, str(ROOT / "hooks/guard.py")], input="not json",
                              text=True, capture_output=True)
        self.assertEqual(done.returncode, 0)

    def test_branch_check_refuses_an_early_build(self):
        (self.path / "app.py").write_text("x", encoding="utf-8")
        commit(self.path, "early", ".")
        with self.assertRaisesRegex(ValueError, "Building started before the plan gate"):
            check(self.path, "PAY-1", commit_id(self.repo, "main"), draft=True)
