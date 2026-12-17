import contextlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from hooks import check_candidate
from sdlc import __main__ as cli
from sdlc import branches
from sdlc.branches import Stale, changed, check, close, commit, commit_id, gate, git, reopen, start, survey, sync
from sdlc.demo import CONTENT
from sdlc.engine import evaluate, init, meaningful, criteria, record_decision
from sdlc.factory_demo import new_repo


@unittest.skipUnless(shutil.which("git"), "Git required")
class Branches(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = new_repo(Path(temp.name).resolve(), [])
        (self.repo / "shared.py").write_text("".join(f"line {n}\n" for n in range(40)), encoding="utf-8")
        commit(self.repo, "shared", ".")

    def base(self):
        return commit_id(self.repo, "main")

    def open(self, key, scope, depends=(), fix=False):
        path = start(self.repo, key, "author", "Add a thing", ["routine"], "issue/1", self.base(), depends, fix)
        (path / "artifacts" / key / "scope.json").write_text(
            json.dumps(dict(paths=scope, depends_on=list(depends))), encoding="utf-8")
        return path

    def build(self, key, files, scope=None, depends=()):
        """Take one change through review with simulated reviewers. Return its worktree."""
        path = self.open(key, scope or list(files), depends)
        self.candidate(path, key, files)
        return path

    def candidate(self, path, key, files):
        own = path / "artifacts" / key
        for name, text in files.items():
            (path / name).parent.mkdir(parents=True, exist_ok=True)
            (path / name).write_text(text, encoding="utf-8")
        commit(path, "product", ".")
        rev = commit_id(path, "HEAD")
        for name, parts in CONTENT.items():
            text = (own / name).read_text(encoding="utf-8")
            for part in parts:
                text = text.replace("[TODO]", part, 1)
            (own / name).write_text(text, encoding="utf-8")
        (own / "clarifications.json").write_text(
            json.dumps(dict(declared=["intent", "design", "plan"], items=[])), encoding="utf-8")
        for name, data in dict(build=dict(implementer="dev"), review=dict(reviewer="dana", open_blockers=0),
                               test=dict(passed=True, run="fixture/41",
                                         acceptance={"AC-1": "test_a", "AC-2": "test_b"})).items():
            (own / (name + ".json")).write_text(json.dumps(dict(data, revision=rev)), encoding="utf-8")
        while (row := evaluate(path / "artifacts", key))["status"] == "awaiting" and row["stage"] != "release":
            role = row["missing"][0]
            record_decision(path / "artifacts", key, row["stage"], role, "ok-" + role, "ref/1", row["digest"])
        self.assertIn("review", row["completed"], row["reason"])
        commit(path, "evidence", ".")
        return rev

    def land(self, key):
        git(self.repo, "merge", "--no-ff", "--no-edit", "feature/" + key)

    def test_independent_features_land_in_any_order(self):
        a, b = self.build("PAY-1", {"a.py": "a"}), self.build("PAY-2", {"b.py": "b"})
        self.assertNotEqual(a, b)
        self.assertFalse((self.repo / "artifacts").exists())
        check(b, "PAY-2", self.base())
        self.land("PAY-2")
        check(a, "PAY-1", self.base())
        self.assertIn("still valid", sync(self.repo, "PAY-1", self.base()))
        check(a, "PAY-1", self.base())
        self.land("PAY-1")
        for key in ("PAY-1", "PAY-2"):
            self.assertTrue(branches.landed(self.repo, key, self.base()))
            close(self.repo, key, self.base())
        self.assertEqual(survey(self.repo, self.base()), [])

    def test_shared_file_needs_new_candidate(self):
        text = (self.repo / "shared.py").read_text(encoding="utf-8")
        a = self.build("PAY-1", {"shared.py": "top\n" + text})
        self.build("PAY-2", {"shared.py": text + "bottom\n"})
        rows = {r["id"]: r for r in survey(self.repo, self.base())}
        self.assertEqual(rows["PAY-1"]["overlaps"], {"PAY-2": ["shared.py"]})
        self.land("PAY-2")
        with self.assertRaises(Stale):
            check(a, "PAY-1", self.base())
        self.assertIn("new candidate required", sync(self.repo, "PAY-1", self.base()))
        with self.assertRaises(Stale):
            check(a, "PAY-1", self.base())
        self.candidate(a, "PAY-1", {})
        check(a, "PAY-1", self.base())

    def test_edits_hidden_in_a_sync_are_refused(self):
        a = self.build("PAY-1", {"a.py": "a"})
        self.build("PAY-2", {"b.py": "b"})
        self.land("PAY-2")
        git(a, "merge", "--no-commit", "--no-ff", self.base())
        (a / "b.py").write_text("altered", encoding="utf-8")
        git(a, "add", "-A")
        git(a, "commit", "-m", "sync")
        with self.assertRaisesRegex(ValueError, "after the candidate"):
            check(a, "PAY-1", self.base())

    def test_late_edit_scope_and_dirty_tree(self):
        a = self.build("PAY-1", {"a.py": "a", "src/x.py": "x"}, scope=["a.py"])
        with self.assertRaisesRegex(ValueError, "outside the approved scope: src/x.py"):
            check(a, "PAY-1", self.base())
        b = self.build("PAY-2", {"src/x.py": "x"}, scope=["src/"])
        (b / "note").write_text("x", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "clean"):
            check(b, "PAY-2", self.base())
        commit(b, "late", ".")
        with self.assertRaisesRegex(ValueError, "after the candidate: note"):
            check(b, "PAY-2", self.base())

    def test_evidence_and_gate_policy_isolation(self):
        a = self.open("PAY-1", ["a.py"])
        commit(a, "scope", ".")
        self.assertEqual(check(a, "PAY-1", self.base(), draft=True)["stage"], "intent")
        with self.assertRaisesRegex(ValueError, "Gate incomplete at intent"):
            check(a, "PAY-1", self.base())
        (a / "artifacts/PAY-9").mkdir()
        (a / "artifacts/PAY-9/review.md").write_text("x", encoding="utf-8")
        commit(a, "other", ".")
        with self.assertRaisesRegex(ValueError, "another change's evidence"):
            check(a, "PAY-1", self.base(), draft=True)
        b = self.open("PAY-2", ["policies/"])
        (b / "policies").mkdir()
        (b / "policies/gates.json").write_text("{}", encoding="utf-8")
        commit(b, "weaker", ".")
        with self.assertRaisesRegex(ValueError, "gate policy"):
            gate(b, "feature/PAY-2", self.base(), draft=True)

    def test_untracked_branch_gate(self):
        git(self.repo, "checkout", "-qb", "docs")
        base = self.base()
        (self.repo / "README.md").write_text("new", encoding="utf-8")
        commit(self.repo, "docs", ".")
        self.assertIn("No evidence gate", gate(self.repo, "docs", base))
        (self.repo / "artifacts").mkdir()
        (self.repo / "artifacts/x").write_text("x", encoding="utf-8")
        commit(self.repo, "sneak", ".")
        for name in ("docs", "feature/lowercase"):
            with self.assertRaisesRegex(ValueError, "may edit artifacts"):
                gate(self.repo, name, base)

    def test_dependency_order(self):
        self.build("PAY-1", {"a.py": "a"})
        b = self.build("PAY-2", {"b.py": "b"}, depends=["PAY-1"])
        with self.assertRaisesRegex(ValueError, "Land PAY-1 first"):
            check(b, "PAY-2", self.base())
        self.land("PAY-1")
        check(b, "PAY-2", self.base())

    def test_release_check_after_others_land(self):
        a = self.build("PAY-1", {"a.py": "a"})
        self.build("PAY-2", {"b.py": "b"})
        rev = evaluate(a / "artifacts", "PAY-1")["revision"]
        self.land("PAY-1")
        self.land("PAY-2")
        with self.assertRaises(subprocess.CalledProcessError):
            check_candidate.verify_tree(self.repo, rev)
        check_candidate.verify_shared(self.repo, rev, True, None)

    def test_bug_fix_needs_a_locked_failing_test(self):
        path = self.open("FIX-1", ["a.py", "test_a.py"], fix=True)
        with self.assertRaisesRegex(AssertionError, "lock-test"):
            self.candidate(path, "FIX-1", {"a.py": "bug", "test_a.py": "assert fixed"})
        branches.lock_tests(path, "FIX-1", ["test_a.py"], "AssertionError: every tenant returned")
        self.candidate(path, "FIX-1", {"a.py": "fixed"})
        check(path, "FIX-1", self.base())
        with self.assertRaisesRegex(ValueError, "changed after it was locked"):
            (path / "test_a.py").write_text("assert True", encoding="utf-8")
            branches.lock_tests(path, "FIX-1", ["test_a.py"], "AssertionError: again")
        self.candidate(path, "FIX-1", {"test_a.py": "assert True"})
        with self.assertRaisesRegex(ValueError, "changed a locked test: test_a.py"):
            check(path, "FIX-1", self.base())
        with self.assertRaisesRegex(ValueError, "A person must answer"):
            branches.unlock_test(path, "FIX-1", "test_a.py", "sdlc-developer", "Wrong tenant in fixture")
        branches.unlock_test(path, "FIX-1", "test_a.py", "casey", "Wrong tenant in fixture")
        self.assertEqual(evaluate(path / "artifacts", "FIX-1")["stage"], "build")

    def test_dropping_the_lock_file_reopens_intent(self):
        path = self.open("FIX-1", ["a.py", "t.py"], fix=True)
        (path / "t.py").write_text("t", encoding="utf-8")
        branches.lock_tests(path, "FIX-1", ["t.py"], "AssertionError: reproduced")
        self.candidate(path, "FIX-1", {"a.py": "fixed"})
        (path / "artifacts/FIX-1/regression.json").unlink()
        self.assertEqual(evaluate(path / "artifacts", "FIX-1")["stage"], "intent")

    def test_squash_is_reported(self):
        a = self.build("PAY-1", {"a.py": "a"})
        rev = evaluate(a / "artifacts", "PAY-1")["revision"]
        git(self.repo, "merge", "--squash", "feature/PAY-1")
        git(self.repo, "commit", "-m", "squashed")
        with self.assertRaisesRegex(ValueError, "(?i)squash"):
            branches.verify_landed(self.repo, rev)
        self.assertFalse(branches.landed(self.repo, "PAY-1", self.base()))
        with self.assertRaisesRegex(ValueError, "not on the base"):
            close(self.repo, "PAY-1", self.base())

    def test_post_landing_evidence_branch(self):
        self.build("PAY-1", {"a.py": "a"})
        self.land("PAY-1")
        close(self.repo, "PAY-1", self.base())
        path = reopen(self.repo, "PAY-1", self.base())
        (path / "artifacts/PAY-1/release.md").write_text("draft", encoding="utf-8")
        commit(path, "release evidence", ".")
        check(path, "PAY-1", self.base())
        (path / "a.py").write_text("sneaky", encoding="utf-8")
        commit(path, "product", ".")
        with self.assertRaisesRegex(ValueError, "after the candidate"):
            check(path, "PAY-1", self.base())

    def test_start_is_exclusive_and_cleans_up(self):
        self.open("PAY-1", ["a.py"])
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.open("PAY-1", ["a.py"])
        with patch.object(branches, "init", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.open("PAY-2", ["a.py"])
        self.assertFalse(commit_id(self.repo, "feature/PAY-2"))
        self.assertFalse(branches.location(self.repo, "PAY-2").exists())

    def test_sync_conflict_leaves_branch_untouched(self):
        a = self.build("PAY-1", {"shared.py": "mine\n"})
        self.build("PAY-2", {"shared.py": "theirs\n"})
        self.land("PAY-2")
        before = commit_id(a, "HEAD")
        with self.assertRaisesRegex(ValueError, "shared.py"):
            sync(self.repo, "PAY-1", self.base())
        self.assertEqual((commit_id(a, "HEAD"), branches.dirty(a)), (before, set()))

    def test_base_choice(self):
        old = self.base()
        (self.repo / "n").write_text("n", encoding="utf-8")
        commit(self.repo, "newer", ".")
        git(self.repo, "update-ref", "refs/remotes/origin/main", old)
        self.assertEqual(branches.resolve_base(self.repo), self.base())
        git(self.repo, "update-ref", "refs/remotes/origin/main", self.base())
        git(self.repo, "reset", "--hard", old)
        self.assertNotEqual(branches.resolve_base(self.repo), old)
        (self.repo / "m").write_text("m", encoding="utf-8")
        commit(self.repo, "diverged", ".")
        with self.assertRaisesRegex(ValueError, "diverged"):
            branches.resolve_base(self.repo)

    def test_cli(self):
        self.open("PAY-1", ["a.py"])
        with patch.object(sys, "argv", ["sdlc", "feature", "list", "--markdown", "--repo", str(self.repo)]):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(cli.main(), 0)
        self.assertIn("PAY-1", out.getvalue())


class Regressions(unittest.TestCase):
    def test_dashboard_survives_a_broken_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init(root, "PAY-1", "sam", "Add filters", ["routine"], "issue/2")
            (root / "notes").mkdir()
            (root / "PAY-2").mkdir()
            (root / "PAY-2/change.json").write_text("{", encoding="utf-8")
            self.assertEqual(cli.dashboard(root)["by_stage"], {"intent": 1, "invalid": 2})

    def test_placeholders(self):
        for good in ("Unknown outcomes return HTTP 400", "Build a todo list", "Reject unknown fields"):
            self.assertTrue(meaningful(good), good)
        for bad in ("[TODO]", "[todo]", "TODO: ask", "tbd", "Owner: TBD", "fixme later", "UNKNOWN", "unknown",
                    "- unknown.", "Owner\n\nunknown\n", "{{id}}", "ab"):
            self.assertFalse(meaningful(bad), bad)

    def test_criteria_are_never_dropped(self):
        self.assertEqual(criteria("- AC-1: first thing\n- AC-2: second thing"), {"AC-1", "AC-2"})
        for bad in ("- AC-1: first\n* AC-2: second", "- AC-1: first\n- AC-02: second", "- AC-1:\n- AC-2: second",
                    "- AC-1: first\n  - AC-2: second", "- AC-1: first\n- **AC-2**: second"):
            with self.assertRaises(ValueError, msg=bad):
                criteria(bad)

    def test_scope_overlap(self):
        self.assertEqual(branches.overlap(["src/a.py"], ["src/b.py"]), [])
        self.assertEqual(branches.overlap(["src/"], ["src/b.py"]), ["src/b.py"])
        self.assertEqual(branches.overlap(["src/pay"], ["src/payments/x.py"]), [])
