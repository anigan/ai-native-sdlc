from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from hooks.check_candidate import verify_tree, git


@unittest.skipUnless(shutil.which("git"), "Git required")
class SourceBinding(unittest.TestCase):
    def test_only_evidence_commits_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            git(root, "init", "-q")
            git(root, "config", "user.name", "Test Fixture")
            git(root, "config", "user.email", "fixture@example.invalid")
            git(root, "config", "commit.gpgsign", "false")
            (root / "empty-hooks").mkdir()
            git(root, "config", "core.hooksPath", str(root / "empty-hooks"))
            code = root / "app.txt"
            code.write_text("version 1", encoding="utf-8")
            git(root, "add", "app.txt")
            git(root, "commit", "-qm", "product")
            rev = git(root, "rev-parse", "HEAD")
            evidence = root / "artifacts" / "ABC-1"
            evidence.mkdir(parents=True)
            (evidence / "review.md").write_text("fixture", encoding="utf-8")
            git(root, "add", "artifacts")
            git(root, "commit", "-qm", "evidence")
            verify_tree(root, rev)
            code.write_text("version 2", encoding="utf-8")
            with self.assertRaises(ValueError):
                verify_tree(root, rev)
            git(root, "commit", "-qam", "changed product")
            with self.assertRaises(subprocess.CalledProcessError):
                verify_tree(root, rev)
