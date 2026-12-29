import sys
import unittest
from pathlib import Path
import json
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import check_repository as app


class Regression(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def manifest(self, path):
        doc = {"repositories": [dict(id="a", local_path=path)]}
        (self.root / "manifest.json").write_text(json.dumps(doc))
        return " ".join(app._validate_tool_manifest(self.root, "manifest.json", "tools"))

    def test_quarantine(self):
        for path in ("/tools/a", "C:/tools/a", "\\\\server\\share\\a", "../tool"):
            self.assertIn("escapes repository", self.manifest(path))
        self.assertIn("must live outside", self.manifest("Game/Assets/tool"))
        self.assertNotIn("escapes repository", self.manifest("tools/game"))
        (self.root / ".gitmodules").write_text('[submodule "a"]\npath = ./Game/tools\n')
        self.assertIn("must live outside", self.manifest("tools/game"))

    def test_gitlinks(self):
        self.assertNotIn("failed to read Git gitlinks", self.manifest("tools/demo"))
        (self.root / ".git").mkdir()
        with patch.object(app.subprocess, "run", side_effect=OSError):
            self.assertIn("failed to read Git gitlinks", self.manifest("tools/demo"))
        with patch.object(app.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout="")):
            self.assertNotIn("failed to read Git gitlinks", self.manifest("tools/demo"))

    def test_links(self):
        wiki = self.root / "wiki"
        wiki.mkdir(parents=True)
        (wiki / "demo.md").write_text("[a](unavailable.md) [b](https://example.invalid) [c](demo.md#ok)")
        errors = " ".join(app.validate_wiki_docs(self.root))
        self.assertIn("unavailable.md", errors)
        self.assertNotIn("https://example.invalid", errors)
        self.assertNotIn("demo.md#ok", errors)

    def test_package(self):
        path = self.root / "game/package.json"
        path.parent.mkdir()
        for content, message in (("null", "root must"), ("!", "invalid JSON"), ('{"version":"1.2.3"}', "")):
            path.write_text(content)
            errors = app.validate_versions(self.root)
            if message:
                self.assertIn(message, " ".join(errors))
            else:
                self.assertFalse(errors)


if __name__ == "__main__":
    unittest.main()
