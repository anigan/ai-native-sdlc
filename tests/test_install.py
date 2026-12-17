from pathlib import Path
import tempfile
import unittest

from tools.install import install


class Install(unittest.TestCase):
    def test_preview_conflict_and_repeat(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            expected = install(root)
            self.assertIn("AGENTS.md", expected)
            for name in ("sdlc/.gitignore", "sdlc/branches.py", "policies/factory.json", "tests/test_factory.py"):
                self.assertIn(name, expected)
            self.assertFalse(list(root.iterdir()))
            self.assertNotIn(".github/workflows/verify.yml", expected)
            self.assertEqual(install(root, True), expected)
            self.assertEqual(install(root), [])
            (root / "AGENTS.md").write_text("retain existing agreement", encoding="utf-8")
            with self.assertRaises(ValueError):
                install(root, True)
            self.assertEqual((root / "AGENTS.md").read_text(encoding="utf-8"), "retain existing agreement")
