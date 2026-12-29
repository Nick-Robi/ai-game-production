from __future__ import annotations

from pathlib import Path
import unittest
from unittest.mock import patch

from scripts import rig_pipeline as api


import struct


class RigAudit(unittest.TestCase):
    def inspect(self, **doc):
        with patch.object(api, "load_gltf_container", return_value=(doc, [])):
            return api.inspect_rig(Path("synthetic.gltf"), max_influences=8)

    def test_cycles(self):
        self.assertTrue(self.inspect(nodes=[{"children": [1]}, {}])["valid"])
        result = self.inspect(nodes=[{"children": [1]}, {"children": [0]}])
        self.assertIn("cycle", " ".join(result["errors"]))
        with patch.object(api, "_node_has_non_identity_trs", side_effect=[False] * 4):
            result = self.inspect(nodes=[{"children": [0], "mesh": 0, "skin": 0}])
        self.assertIn("cycle", " ".join(result["errors"]))

    def test_views(self):
        data = struct.pack("<ff", 1, 9) + b"\x00"
        acc = dict(type="SCALAR", componentType=5126, count=2, bufferView=0)
        view = dict(buffer=0, byteLength=8)
        doc = dict(accessors=[acc], bufferViews=[view])
        self.assertEqual(api.read_accessor(doc, [data], 0), [(1,), (9,)])
        view["byteLength"] = 4
        with self.assertRaises(ValueError):
            api.read_accessor(doc, [data], 0)
        del acc["bufferView"]
        indices = dict(buffer=0, byteLength=1, byteOffset=8)
        doc["bufferViews"].append(indices)
        acc["sparse"] = dict(count=1, indices=dict(componentType=5121, bufferView=1), values=dict(bufferView=0))
        self.assertEqual(api.read_accessor(doc, [data], 0), [(1,), (0,)])
        for key in ("indices", "values"):
            acc["sparse"][key]["byteOffset"] = 1
            with self.assertRaises(ValueError):
                api.read_accessor(doc, [data + b"\x00"], 0)
            del acc["sparse"][key]["byteOffset"]

    def test_streams(self):
        attrs = dict(POSITION=0, JOINTS_0=1, WEIGHTS_0=2, WEIGHTS_1=4)
        mesh = dict(primitives=[dict(attributes=attrs)], extras=dict(targetNames=["smile"]))
        doc = dict(nodes=[dict(skin=0, mesh=0), {}], meshes=[mesh, dict(extras=dict(targetNames=["blink"]))],
                   skins=[dict(joints=[1])], accessors=[dict(count=2) for _ in range(5)])

        def rows(_, buffers, idx):
            value = 0.5 if idx in (2, 4) else 0
            return [(value, 0, 0, 0)] * doc["accessors"][idx]["count"]

        with patch.object(api, "read_accessor", side_effect=rows):
            self.assertIn("JOINTS_1", " ".join(self.inspect(**doc)["errors"]))
            attrs["JOINTS_1"] = 3
            result = self.inspect(**doc)
            self.assertEqual(result["summary"]["morph_targets_named"], 2)
            self.assertFalse(any("count mismatch" in msg for msg in result["errors"]))
            for idx in (0, 3, 4):
                doc["accessors"][idx]["count"] = 1
                self.assertIn("count mismatch", " ".join(self.inspect(**doc)["errors"]))
                doc["accessors"][idx]["count"] = 2

    def test_duplicates(self):
        def clips(*names):
            return self.inspect(animations=[dict(name=n) for n in names])

        duplicate = clips("Walk.001", "Walk.001")
        self.assertEqual(len(duplicate["summary"]["animations"]), 2)
        self.assertIn("Duplicate", " ".join(duplicate["errors"]))
        self.assertIn("Split animation", " ".join(clips("Walk.001", "Walk.002")["errors"]))
