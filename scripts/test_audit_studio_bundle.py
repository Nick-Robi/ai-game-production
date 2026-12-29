import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import sync_terminology as sync


class Bundle(unittest.TestCase):
    def test_source_overlap(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(sync.shutil, "rmtree") as remove, \
                patch.object(sync.shutil, "copytree") as copy, patch.object(sync.vt, "build_vocab_index", return_value={"counts": {}}):
            root = Path(temp)
            vocabulary = root / "studio/vocabulary"
            skill = root / ".agents/skills/mm-terminology"
            for src in (vocabulary, skill):
                src.mkdir(parents=True)
            for target in (vocabulary.parent, skill.parent, vocabulary / "child", root):
                with self.assertRaisesRegex(ValueError, "overlap"):
                    sync.export_bundle(root, target)
            remove.assert_not_called()
            copy.assert_not_called()
            self.assertFalse((vocabulary / "child").exists())
            with patch.object(sync, "sync_all") as regenerate:
                with self.assertRaisesRegex(ValueError, "overlap"):
                    sync.main(["--project-root", str(root), "--export-bundle", str(vocabulary.parent)])
                regenerate.assert_not_called()
            self.assertTrue(sync._bundle_pairs(root, root / "dist"))

    def test_check_export(self):
        with patch.object(sync, "sync_all") as regenerate, patch.object(sync, "export_bundle", return_value={}), \
                contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as error:
                sync.main(["--check", "--export-bundle", "unused"])
            self.assertEqual(error.exception.code, 2)
            regenerate.assert_not_called()
            regenerate.return_value = {"in_sync": False}
            self.assertEqual(sync.main(["--check"]), 1)
            regenerate.assert_called_once_with(sync.REPO_ROOT.resolve(), check_only=True)


if __name__ == "__main__":
    unittest.main()
