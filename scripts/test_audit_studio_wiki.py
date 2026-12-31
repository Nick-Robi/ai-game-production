import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import wiki_sync as app


class Regression(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_complete_block(self):
        start = "<!-- BEGIN GENERATED:counts -->\nstale\n"
        self.assertEqual(app.render_index(start, {"counts": "ok"})[1], ["counts"])
        page, missing = app.render_index(start + "<!-- END GENERATED:counts -->", {"counts": "ok"})
        self.assertEqual(missing, [])
        self.assertIn("\nok\n", page)

    def test_jobs(self):
        path = self.root / ".gitlab-ci.yml"
        jobs = "build:\n  script: echo\nverify:\n  stage: verify\n"
        for prefix in ("\n", ""):
            path.write_text(prefix + jobs)
            rows = app.load_ci_entry_points(self.root)
            self.assertEqual([row["trigger"].replace(chr(96), "") for row in rows], ["stage test", "stage verify"])

    def test_merge_group(self):
        root = self.root / ".github/workflows"
        root.mkdir(parents=True)
        (root / "ci.yml").write_text("on:\n  push:\n  merge_group:\n    types: [checks_requested]\n")
        self.assertEqual(app.load_ci_entry_points(self.root)[0]["trigger"], "push, merge_group")

    def test_fence(self):
        for char in ("~", chr(96)):
            link = "[file](one.py)"
            text = "\n".join((char * 4, char * 3, link, char * 4 + "test", link, char * 5, link))
            out = app.rewrite_markdown_links(text, self.root, self.root, "https://example.invalid/site", "main")
            self.assertEqual(out.splitlines()[2], link)
            self.assertEqual(out.splitlines()[4], link)
            self.assertIn("https://example.invalid", out.splitlines()[-1])

    def test_display_url(self):
        base = "https://user:example@example.invalid/studio"
        path = self.root / "wiki"
        path.mkdir(parents=True)
        (path / "README.md").write_text("example")
        pages = app.render_gitlab_pages(self.root, base)
        self.assertNotIn("user:example", str(pages))
        self.assertIn("https://example.invalid/studio", str(pages))
        with patch.dict(app.os.environ, CI_PROJECT_URL=base):
            self.assertEqual(app.detect_project_url(self.root), "https://example.invalid/studio")


if __name__ == "__main__":
    unittest.main()
