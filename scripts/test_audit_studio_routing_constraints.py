import sys
import unittest
from pathlib import Path
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import skill_routing as app


class Regression(unittest.TestCase):
    def test_local_restrictions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / ".agents/skills/demo/SKILL.md"
            path.parent.mkdir(parents=True)
            path.write_text("---\nname: demo\ndescription: local guidance\n---\n")
            gate = "paid_scenario_api_m0_required"
            section = app.CATALOG_SECTIONS[0][0]
            catalog = {section: [dict(name="demo", engine="unreal", api_gate=gate)]}
            entry = app.load_skill_index(root, {}, catalog)["demo"]
            self.assertEqual(entry["source"], "local_skill")
            self.assertEqual(entry["description"], "local guidance")
            self.assertFalse(app._engine_allowed(entry["engine"], "godot"))
            self.assertTrue(app._engine_allowed(entry["engine"], "unreal"))
            self.assertEqual(entry["api_gate"], gate)


if __name__ == "__main__":
    unittest.main()
