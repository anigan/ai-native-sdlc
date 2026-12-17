from pathlib import Path
import tempfile
import unittest

from tools.install import ROOT, install


class Install(unittest.TestCase):
    def test_preview_conflict_and_repeat(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            expected = install(root)
            self.assertIn("AGENTS.md", expected)
            for name in ("sdlc/.gitignore", "sdlc/LICENSE", "sdlc/branches.py", "policies/factory.json", "tests/test_factory.py"):
                self.assertIn(name, expected)
            self.assertFalse(list(root.iterdir()))
            self.assertNotIn(".github/workflows/verify.yml", expected)
            self.assertEqual(install(root, True), expected)
            self.assertEqual(install(root), [])
            (root / "AGENTS.md").write_text("retain existing agreement", encoding="utf-8")
            with self.assertRaises(ValueError):
                install(root, True)
            self.assertEqual((root / "AGENTS.md").read_text(encoding="utf-8"), "retain existing agreement")
            self.assertEqual(install(root, True, append=True), ["AGENTS.md (section added)"])
            text = (root / "AGENTS.md").read_text(encoding="utf-8")
            self.assertTrue(text.startswith("retain existing agreement\n"))
            self.assertIn("# Working agreement", text)
            self.assertEqual(install(root, True, append=True), [])
            (root / "AGENTS.md").write_text(text.replace("# Working agreement", "# Old") + "tail\n", encoding="utf-8")
            install(root, True, append=True)
            self.assertEqual((root / "AGENTS.md").read_text(encoding="utf-8"), text + "tail\n")
            (root / "REVIEW.md").write_text("mine", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "REVIEW.md"):
                install(root, True, append=True)

    def test_license_travels_with_the_code(self):
        self.assertEqual((ROOT / "sdlc/LICENSE").read_bytes(), (ROOT / "LICENSE").read_bytes())

    def test_one_client(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for client, mine, other in (("claude", ".claude/agents/sdlc-sre.md", ".codex/agents/sdlc-sre.toml"),
                                        ("codex", ".codex/agents/sdlc-sre.toml", ".github/agents/sdlc-sre.agent.md"),
                                        ("copilot", ".github/agents/sdlc-sre.agent.md", "CLAUDE.md")):
                names = install(root, clients=[client])
                self.assertIn(mine, names)
                self.assertNotIn(other, names)
                self.assertIn(".agents/skills/sdlc-setup/SKILL.md", names)
