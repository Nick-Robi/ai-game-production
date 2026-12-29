from __future__ import annotations

from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.test_extract_humanoit_cleanroom import CleanroomFixture, extractor, tree


class PublicationTests(CleanroomFixture):
    def test_windows_aliases_do_not_bypass_output_boundaries(self):
        def extended(path):
            return Path("\\\\?\\" + str(path)) if sys.platform == "win32" else path

        before = tree(self.root)
        with self.assertRaises(ValueError):
            self.extract(extended(self.source / "nested"))
        self.assertEqual(tree(self.root), before)
        self.extract()
        before = tree(self.dest)
        with self.assertRaises(ValueError):
            extractor.emit_sbom(self.dest, extended(self.dest / "other.json"), allowlist_path=self.allowlist)
        with self.assertRaises(ValueError):
            extractor.load_allowlist(self.allowlist, dest=extended(self.root))
        extractor.emit_sbom(self.dest, extended(self.sbom), allowlist_path=self.allowlist)
        self.assertEqual(tree(self.dest), before)

    def test_temporary_windows_lock_during_publish_and_restore(self):
        self.extract()
        before = tree(self.dest)
        (self.source / "LICENSE").write_bytes(b"replacement")
        rename = Path.rename
        locked = set()
        def transient_lock(path, target):
            if path not in locked:
                locked.add(path)
                error = PermissionError("temporary sharing violation")
                error.winerror = 5
                raise error
            if path.name == "new":
                raise OSError("install rejected")
            return rename(path, target)

        with patch.object(Path, "rename", transient_lock), self.assertRaisesRegex(OSError, "install rejected"):
            self.extract()
        self.assertEqual(len(locked), 3)
        self.assertEqual(tree(self.dest), before)
        self.extract()
        self.assertEqual((self.dest / "LICENSE").read_bytes(), b"replacement")

    def test_interruption_after_install_restores_only_our_publication(self):
        self.extract()
        before = tree(self.dest)
        (self.source / "LICENSE").write_bytes(b"replacement")
        rename = Path.rename
        def interrupt(path, target):
            result = rename(path, target)
            if path.name == "new":
                raise KeyboardInterrupt()
            return result

        with patch.object(Path, "rename", interrupt), self.assertRaises(KeyboardInterrupt):
            self.extract()
        self.assertEqual(tree(self.dest), before)
        self.extract()
        self.assertEqual((self.dest / "LICENSE").read_bytes(), b"replacement")

    def test_blocked_restore_reports_previous_tree_and_preserves_arrival(self):
        self.extract()
        before = tree(self.dest)
        (self.source / "LICENSE").write_bytes(b"replacement")
        rename = Path.rename
        def block_restore(path, target):
            if path.name == "new":
                self.dest.mkdir()
                (self.dest / "arrival").write_bytes(b"other writer")
                raise OSError("install rejected")
            return rename(path, target)

        with patch.object(Path, "rename", block_restore), self.assertRaisesRegex(RuntimeError, "previous") as failure:
            self.extract()
        self.assertEqual(tree(self.dest), {Path("arrival"): b"other writer"})
        backups = list(self.root.glob("*.previous"))
        self.assertEqual(len(backups), 1)
        self.assertIn(str(backups[0]), str(failure.exception))
        self.assertEqual(tree(backups[0]), before)

    def test_new_empty_directory_during_staging_is_not_ours(self):
        self.dest.mkdir()
        make = extractor._manifest
        def swap(root, commit, catalog, custom, stage=None):
            if stage is not None:
                self.dest.rename(self.root / "old")
                self.dest.mkdir()
            return make(root, commit, catalog, custom, stage)

        with patch.object(extractor, "_manifest", swap), self.assertRaisesRegex(OSError, "changed"):
            self.extract()
        self.assertEqual(tree(self.dest), {})
        self.assertEqual(tree(self.root / "old"), {})

    def test_post_install_arrival_prevents_rollback_of_changed_tree(self):
        self.extract()
        before = tree(self.dest)
        (self.source / "LICENSE").write_bytes(b"replacement")
        rename = Path.rename
        def arrive(path, target):
            result = rename(path, target)
            if path.name == "new":
                (target / "arrival").write_bytes(b"preserve")
                raise KeyboardInterrupt()
            return result

        with patch.object(Path, "rename", arrive), self.assertRaisesRegex(RuntimeError, "previous") as failure:
            self.extract()
        self.assertEqual((self.dest / "arrival").read_bytes(), b"preserve")
        backups = list(self.root.glob("*.previous"))
        self.assertEqual(len(backups), 1)
        self.assertIn(str(backups[0]), str(failure.exception))
        self.assertEqual(tree(backups[0]), before)


if __name__ == "__main__":
    unittest.main()
