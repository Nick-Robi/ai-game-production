from __future__ import annotations

import json
from pathlib import Path
import random
from tempfile import TemporaryDirectory
import unittest

from scripts import pipeline_dag_cache as api


class PipelineCacheAudit(unittest.TestCase):
    def test_manifest(self):
        with TemporaryDirectory() as folder:
            args = (Path(folder), "oracle_renders", "b" * 64)
            entry = api.cache_store(*args, {"result.json": b"{}"})
            manifest = entry / api.MANIFEST_NAME
            original = json.loads(manifest.read_text())
            self.assertEqual(entry, api.cache_lookup(*args))
            for broken in (dict(original, artifacts={}), [], None, dict(original, schema_version="unknown")):
                with self.subTest(broken=broken):
                    manifest.write_text(json.dumps(broken))
                    self.assertIsNone(api.cache_lookup(*args))
                    api.cache_store(*args, {"result.json": b"{}"})
                    self.assertEqual(original, json.loads(manifest.read_text()))
            manifest.write_bytes(b"\xff")
            self.assertIsNone(api.cache_lookup(*args))
            api.cache_store(*args, {"result.json": b"[]"})
            self.assertEqual(api.cache_lookup(*args), entry)
            api.cache_store(*args, {"result.json": b"changed"})
            self.assertEqual((entry / "result.json").read_bytes(), b"[]")

    def test_empty_store(self):
        with TemporaryDirectory() as folder:
            args = (Path(folder), "draped_raw", "a" * 64)
            with self.assertRaises(ValueError):
                api.cache_store(*args, {})
            self.assertIsNone(api.cache_lookup(*args))
            entry = api.cache_store(*args, {"empty.bin": b""})
            self.assertEqual(entry, api.cache_lookup(*args))

    def test_grid(self):
        for step, point in ((0.25, 0.75), (1.5, 4.5), (0.025, 0.075), (1e-5, 0.12345)):
            with self.subTest(step=step):
                vertex = (point, -point, 0.0)
                actual = api.quantize_coords([(point + step / 4, -point, -0.0)], step)
                self.assertEqual(actual, [vertex])
                self.assertEqual(api.quantize_coords(actual, step), actual)
                self.assertEqual(str(actual[0][2]), "0.0")

    def test_seams(self):
        vertices = [(0, 0, 0)] * 2 + [(1, 0, 0), (0, 1, 0), (0, 0, 1)]
        faces = [(0, 2, 3), (1, 3, 4)]
        first = api.canonicalize_mesh_order(vertices, faces)
        self.assertEqual(len(first.vertices), 5)
        self.assertEqual(first, api.canonicalize_mesh_order(vertices, [(1, 2, 3), (0, 3, 4)]))
        self.assertNotEqual(first, api.canonicalize_mesh_order(vertices, [(1, 2, 3), (1, 3, 4)]))
        self.assertNotEqual(first, api.canonicalize_mesh_order(vertices, [(0, 3, 2), (1, 3, 4)]))

    def test_coincident_layers(self):
        rng = random.Random(129)
        vertices = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 0)] * 4
        faces = [(a, b, c) for k in range(0, 16, 4) for a, b, c in ((k, k+1, k+2), (k+1, k+3, k+2))]
        for materials in (None, [1, 1, 1, 2, 1, 1, 1, 2]):
            expected = api.hash_canonical_mesh(vertices, faces, materials)
            for _ in range(10):
                indices = list(range(len(vertices)))
                rng.shuffle(indices)
                order = list(range(len(faces)))
                rng.shuffle(order)
                moved = [[indices.index(v) for v in faces[f]] for f in order]
                moved = [face[1:] + face[:1] for face in moved]
                mats = [materials[i] for i in order] if materials else None
                self.assertEqual(api.hash_canonical_mesh([vertices[i] for i in indices], moved, mats), expected)
