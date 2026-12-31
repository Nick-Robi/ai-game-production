import json
import math
import struct
from unittest import TestCase
from unittest.mock import patch
import zlib

from scripts.studio_render import alpine, parity, world_check, world_scene


class WorldTests(TestCase):
    def test_scene(self):
        world = alpine.build()
        doc = world.doc
        counts = world_check.layout(doc)
        self.assertEqual(counts["cameras"], 5)
        self.assertGreater(counts["objects"], 1000)
        self.assertGreater(counts["triangles"], 400000)
        self.assertLessEqual(counts["triangles"], 500000)
        self.assertNotIn("textures", doc)
        cameras = [n for n in doc["nodes"] if "camera" in n]
        cameras[1]["matrix"] = cameras[0]["matrix"]
        with self.assertRaisesRegex(ValueError, "baseline"):
            world_check.layout(doc)
        heavy = world_check.layout(alpine.build(over_limit=True).doc)
        self.assertGreater(heavy["triangles"], 500000)

    def test_panel_intersections(self):
        boxes = []
        original = world_scene.Model.box

        def record(model, material, center, size):
            limits = [tuple(round(c+i*s, 6) for i in (-.5, .5)) for c, s in zip(center, size, strict=True)]
            boxes.append((model, material, limits))
            original(model, material, center, size)

        with patch.object(world_scene.Model, "box", record):
            world = world_scene.World()
            alpine.railway(world)
            alpine.houses(world)
        self.assertGreater(len(boxes), 70)
        for index, (mesh, paint, bounds) in enumerate(boxes):
            for other, color, extents in boxes[:index]:
                if other is not mesh or paint == color:
                    continue
                for axis in range(3):
                    shared = any(a == b for a, b in zip(bounds[axis], extents[axis], strict=True))
                    overlap = all(min(bounds[i][1], extents[i][1]) > max(bounds[i][0], extents[i][0])
                                  for i in range(3) if i != axis)
                    with self.subTest(paints=(paint, color), axis=axis):
                        self.assertFalse(shared and overlap, (bounds, extents))

    def test_cpu_only(self):
        model = {"batches": {"cpu": {"wall_ms": 1, "frames": [{"render_ms": 1, "adapter": None}]}}}
        info = world_check.summary({"models": {"cpu": model}, "images": {}})
        self.assertNotIn("Vulkan", " ".join(info["method"]))
        self.assertFalse(any("gpu" in row for row in info["commands"]))
        self.assertEqual(set(info["models"]), {"cpu"})

    def test_texture_portability(self):
        data = world_check.textured(alpine.build())
        offset = data.rindex(b"IDAT")
        size, = struct.unpack_from(">I", data, offset-4)
        block = data[offset+4:offset+4+size]
        self.assertEqual(block[2] & 6, 0)
        self.assertEqual(zlib.decompress(block), bytes.fromhex("00 3abcc6 178693 00 178693 3abcc6"))

    def test_evidence(self):
        report = json.loads((world_check.HERE/"world_evidence.json").read_bytes())
        checks = report["checks"]
        self.assertEqual(report["schema"], 1)
        self.assertEqual(report["size"], [1280, 720])
        scene = alpine.build()
        self.assertEqual(report["scene"], world_check.layout(scene.doc))
        world_check.verify_inputs(scene, report)
        self.assertEqual(report["controls"]["texture"]["textures"], 1)
        self.assertGreater(report["controls"]["heavy"]["triangles"], 500000)
        self.assertEqual(report["visibility"]["extra_triangles"], 108)
        self.assertEqual(report["outputs"], 38)
        for name in ("cpu", "gpu"):
            self.assertEqual(len(checks[name]), 5)
            for frame in checks[name]:
                parity.validate(frame)
            model = report["models"][name]
            self.assertEqual(model["limits"]["texture"], "images and textures unsupported")
            self.assertEqual(model["limits"]["heavy"], "invalid or excessive geometry")
            first, second = report["visibility"][name]
            self.assertEqual(len(first), 64)
            self.assertEqual(first, second)
            self.assertEqual(len(model["binary_sha256"]), 64)
            for batch in model["batches"].values():
                self.assertEqual(len(batch["render_ms"]), 5)
                self.assertTrue(all(t > 0 and math.isfinite(t) for t in batch["render_ms"]))
        self.assertEqual(report["models"]["gpu"]["limits"]["lit"], "GPU supports only flat color")
        self.assertLessEqual(checks["bounds_error"], parity.GATES["bbox_max"])
        self.assertTrue(report["light_change"]["flat_unchanged"])
        self.assertGreater(report["light_change"]["fraction_darker_by_over_8"], .2)
        self.assertEqual(len(checks["rays"]), 5)
        for ray in checks["rays"]:
            self.assertEqual(ray["samples"], 2304)
            self.assertGreaterEqual(ray["match_rate"], .99)
            self.assertGreaterEqual(ray["occluded_rate"], .98)
        self.assertGreaterEqual(checks["parallax"]["near_px"]-checks["parallax"]["far_px"], 2)
        self.assertGreater(checks["cycles"]["visible_rgb_mae"], 0)
        self.assertGreater(min(checks["river"]["blocked"], checks["river"]["exposed"]), 0)

    def test_fixture_identity(self):
        report = json.loads((world_check.HERE/"world_evidence.json").read_bytes())
        world = alpine.build()
        world.lights[0]["intensity"] *= .5
        with self.assertRaisesRegex(ValueError, "scene content mismatch"):
            world_check.verify_inputs(world, report)
        report["controls"]["scene"]["sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError, "Blender input hash mismatch"):
            world_check.verify_inputs(world, report)
