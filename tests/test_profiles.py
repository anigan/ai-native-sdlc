import json
from pathlib import Path
import tomllib
import unittest

from sdlc.engine import FLOW, POLICY, ROOT, load
from tools.render import outputs


class Catalog(unittest.TestCase):
    def test_generated_files(self):
        for path, expected in outputs():
            actual = (ROOT / path).read_text(encoding="utf-8")
            self.assertEqual(actual, expected, path)
            if path.endswith(".toml"):
                data = tomllib.loads(actual)
                self.assertEqual(data["name"], Path(path).stem)
                self.assertIn("AGENTS.md", data["developer_instructions"])

    def test_routes(self):
        roles = load(ROOT / "policies/roles.json")
        self.assertEqual(len(roles), 9)
        self.assertEqual(list(FLOW), ["intent","design","plan","build","test","review","release","observe"])
        self.assertEqual(set(FLOW), set(POLICY["roles"]))
        skills = {n for _, _, names in roles.values() for n in names}
        self.assertEqual(len(skills), 11)
        for stage in FLOW.values():
            self.assertIn(stage["skill"], roles[stage["agent"]][2])
            self.assertTrue((ROOT / "templates" / stage["file"]).is_file())
        for skill in skills:
            name = "sdlc-" + skill
            text = (ROOT / ".agents/skills" / name / "SKILL.md").read_text(encoding="utf-8")
            self.assertTrue(text.startswith(f"---\nname: {name}\ndescription: "))
            self.assertTrue(json.loads(text.splitlines()[2].removeprefix("description: ")))
            self.assertEqual(text.splitlines()[3], "---")
