import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import asset_kit_retarget as app


class Kit(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.kit = self.root / "kit"
        self.kit.mkdir()
        self.catalog = self.root / "catalog.json"
        self.original = '{"kits":[{"kit_name":"sample","sentinel":true}]}'
        self.catalog.write_text(self.original)

    def test_permission_flags(self):
        for flag, arg in (("allowExcessivelyViolentUsage", "project_has_violence"),
                          ("allowExcessivelySexualUsage", "project_has_sexual"),
                          ("allowPoliticalOrReligiousUsage", "project_has_political")):
            for value in ("false", 1, True, False):
                doc = {"extensions": {"VRMC_vrm": {"meta": {"commercialUsage": "corporation", flag: value}}}}
                self.assertEqual(app.audit_vrm_meta(doc, **{arg: True})["allowed"], value is True)

    def inspect(self, doc, values=()):
        with patch.object(app.rp, "load_gltf_container", return_value=(doc, [])), \
                patch.object(app.rp, "read_accessor", return_value=values), \
                patch.object(app.rp, "inspect_rig", return_value={"valid": True, "warnings": [], "errors": []}):
            return app.inspect_3d_asset(self.root / "sample.glb")

    def test_triangle_modes(self):
        for mode, expected in ((5, 4), (6, 4), (4, 2), (0, 0), (1, 0), (2, 0), (3, 0)):
            for indexed in (False, True):
                primitive = {"mode": mode, "attributes": {"POSITION": 0}}
                if indexed:
                    primitive["indices"] = 1
                doc = {"meshes": [{"primitives": [primitive]}], "accessors": [{"count": 6}, {"count": 6}]}
                self.assertEqual(self.inspect(doc)["triangles"], expected)

    def test_root_keys(self):
        sampler = {"input": 0, "output": 1, "interpolation": "CUBICSPLINE"}
        channel = {"sampler": 0, "target": {"node": 0, "path": "translation"}}
        doc = {"accessors": [{"max": [1]}, {}], "nodes": [{"name": "Root"}], "skins": [{"joints": [0]}],
               "animations": [{"samplers": [sampler], "channels": [channel]}]}
        zero, delta = (0, 0, 0), (1, 0, 0)
        for values, expected in (([zero, zero, zero, zero, delta, zero], True),
                                 ([zero, zero, zero, zero, zero, delta], False)):
            self.assertEqual(self.inspect(doc, values)["clips"][0]["has_root_motion"], expected)
        sampler["interpolation"] = "LINEAR"
        self.assertTrue(self.inspect(doc, [zero, delta])["clips"][0]["has_root_motion"])

    def test_cubic_tracks(self):
        zero, delta = (0, 0, 0), (1, 0, 0)
        values = [zero, zero, delta, zero, zero, zero]
        for length in (1, 2):
            result = app._sample_gltf_track([0, length], values, length / 2, path="translation", interpolation="CUBICSPLINE")
            self.assertEqual(result, (length / 8, 0, 0))
        identity, tangent, none = (0, 0, 0, 1), (1, 0, 0, 0), (0, 0, 0, 0)
        rotation = [none, identity, tangent, none, identity, none]
        result = app._sample_gltf_track([0, 1], rotation, 0.5, path="rotation", interpolation="CUBICSPLINE")
        self.assertAlmostEqual(math.hypot(*result), 1)
        self.assertGreater(result[0], 0)
        self.assertEqual(app._sample_gltf_track([0, 1], [zero, delta], 0.5, path="translation"), (0.5, 0, 0))

    def test_clamped_channels(self):
        pixels = [(0, 128, 128, 255), (128, 251, 128, 255), (127, 128, 129, 255), (255, 0, 0, 0)]
        with patch.object(app, "decode_png", return_value={"width": 4, "height": 1, "pixels": pixels}), \
                patch.object(app, "_encode_png_rgba") as encode:
            result = app.normalize_style_to_m0(self.root / "in", self.root / "out", m0_reference={}, strength=0)
        self.assertEqual(result["metrics"]["pbr_out_of_bounds_pixels_fixed"], 2)
        self.assertEqual(encode.call_args.args[3][-1], pixels[-1])

    def normalize(self, execute):
        return app.normalize_modular_kit(self.kit, kit_name="sample", project_root=self.root, execute=execute,
                                         blender_bin="fixture", output_catalog_path=self.catalog)

    def test_piece_collision(self):
        for relative in ("a/wall.gltf", "b/wall.glb"):
            item = self.kit / relative
            item.parent.mkdir()
            item.write_text("sample")
        with patch.object(app, "inspect_3d_asset", return_value={"is_gltf": True}), \
                patch.object(app.subprocess, "run") as run:
            for execute in (False, True):
                self.assertFalse(self.normalize(execute)["valid"])
                self.assertEqual(self.catalog.read_text(), self.original)
            run.assert_not_called()

    def test_failed_catalog(self):
        source = self.kit / "wall.glb"
        source.write_text("input")
        previous = self.kit / "normalized/wall.glb"
        previous.parent.mkdir()
        previous.write_text("prior")
        with patch.object(app, "inspect_3d_asset", return_value={"is_gltf": False}) as inspect, \
                patch.object(app.subprocess, "run") as run:
            self.assertFalse(self.normalize(False)["valid"])
            self.assertEqual(self.catalog.read_text(), self.original)
            inspect.side_effect = lambda path, **kw: {"is_gltf": path.read_text() in ("input", "good")}
            for case in ("failure", "missing", "bad", "good"):
                def worker(args, **kw):
                    if case in ("bad", "good"):
                        if "--manifest" in args:
                            dest = json.loads(Path(args[-1]).read_text())[0]["dst_glb"]
                        else:
                            dest = args[args.index("--") + 2]
                        Path(dest).write_text(case)
                    return SimpleNamespace(returncode=int(case == "failure"), stdout="", stderr="")

                run.side_effect = worker
                result = self.normalize(True)
                self.assertEqual(result["valid"], case == "good", case)
                self.assertEqual(result["normalized_count"], int(case == "good"))
                if case != "good":
                    self.assertEqual(self.catalog.read_text(), self.original)
                    self.assertEqual(previous.read_text(), "prior")
            self.assertEqual(previous.read_text(), "good")
            self.assertEqual(json.loads(self.catalog.read_text())["kits"][0]["piece_count"], 1)


if __name__ == "__main__":
    unittest.main()
