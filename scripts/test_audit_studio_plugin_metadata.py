import sys
import unittest
from pathlib import Path
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import option1_3d_guards as app


class Regression(unittest.TestCase):
    def test_plugin_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / ".agents/plugins/synthetic"
            folder.mkdir(parents=True)
            (folder / "mcp_config.json").write_text('{"mcpServers":{"probe":{}}}')
            for text in ["{", "[]", '{"disabled":"false"}', '{"disabled":true}']:
                (folder / "plugin.json").write_text(text)
                servers, errors = app.load_all_mcp_servers(root)
                if text.endswith("true}"):
                    self.assertTrue(servers["probe"]["opt_in_disabled"])
                    self.assertFalse(errors)
                else:
                    self.assertNotIn("probe", servers)
                    self.assertTrue(errors[0][0].endswith("plugin.json"))


if __name__ == "__main__":
    unittest.main()
