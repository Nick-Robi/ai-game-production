from __future__ import annotations

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import pipeline_dag_cache as cache


class ArtifactPublicationTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.args = (self.root, "draped_raw", "a" * 64)

    def test_artifact_aliases(self):
        with self.assertRaises(ValueError):
            cache.cache_store(*self.args, {"./manifest.json": b"reserved"})
        with self.assertRaises(ValueError):
            cache.cache_store(*self.args, {"./mesh": b"first", "mesh": b"second"})
        self.assertIsNone(cache.cache_lookup(*self.args))
        result = cache.cache_store(*self.args, {"nested/mesh": b"ok"})
        self.assertEqual(cache.cache_lookup(*self.args), result)

    def test_invalid_size(self):
        entry = cache.cache_store(*self.args, {"mesh": b"x"})
        path = entry / cache.MANIFEST_NAME
        doc = json.loads(path.read_text())
        self.assertEqual(cache.cache_lookup(*self.args), entry)
        doc["artifacts"]["mesh"]["bytes"] = True
        path.write_text(json.dumps(doc))
        self.assertIsNone(cache.cache_lookup(*self.args))

    def test_interrupted_replacement(self):
        entry = cache.cache_store(*self.args, {"mesh": b"previous"})
        (entry / cache.MANIFEST_NAME).write_text("[]")
        unrelated = entry.parent / f".stale-{'a' * 12}-{os.getpid()}"
        unrelated.mkdir()
        marker = unrelated / "sentinel"
        marker.write_bytes(b"keep")
        replace = os.replace

        def interrupt(src, dst):
            if Path(src).name.startswith(".tmp-"):
                raise OSError("publication failed")
            return replace(src, dst)

        with patch.object(cache.os, "replace", side_effect=interrupt):
            with self.assertRaisesRegex(OSError, "publication failed"):
                cache.cache_store(*self.args, {"mesh": b"updated"})
        self.assertTrue((entry / "mesh").is_file())
        self.assertEqual((entry / "mesh").read_bytes(), b"previous")
        self.assertEqual(marker.read_bytes(), b"keep")
        cache.cache_store(*self.args, {"mesh": b"updated"})
        self.assertEqual((entry / "mesh").read_bytes(), b"updated")
        self.assertEqual(marker.read_bytes(), b"keep")
