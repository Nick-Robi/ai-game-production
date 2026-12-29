import sys
import unittest
from pathlib import Path
import json
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import ue_version_guards as app


class Regression(unittest.TestCase):
    def test_endpoint_syntax(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".mcp.json"
            for endpoint, valid in [("http://[bad", False), ("http://localhost:bad", False), ("http://localhost:8080", True)]:
                path.write_text(json.dumps({"mcpServers": {"Unreal": {"url": endpoint}}}))
                try:
                    errors, _, _ = app.audit_unreal_version_and_acp(path.parent, set(), [], None)
                except ValueError:
                    self.fail("URL parse failure escaped the configuration diagnostic")
                self.assertEqual(not errors, valid)
                if not valid:
                    self.assertIn(".mcp.json", errors[0])


if __name__ == "__main__":
    unittest.main()
