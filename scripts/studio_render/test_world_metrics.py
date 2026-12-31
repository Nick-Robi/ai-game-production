from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.studio_render import world_metrics as metrics


def two_planes():
    view = {"name": "View0", "near": 1, "far": 100, "focal_px": 200, "eye": [0, 0, 0],
            "axes": [[1, 0, 0], [0, 1, 0], [0, 0, 1]], "rays": []}
    ref = {"geometry": {"mesh_nodes": [1, 256, 257]},
           "lights": [{"kind": "SUN", "vector": [0, 0, 1], "power": [.88]*3}],
           "materials": {"stone": {"base": [.25]*3, "emissive": [0]*3}}}
    left = {name: {} for name in ("ids", "depth", "normals", "lit")}
    right = {"ids": defaultdict(int), "depth": defaultdict(int)}
    for x, y in metrics.GRID:
        node, z, code, shift = (257, 4, 49648, 50) if y < 360 else (2, 20, 62887, 10)
        layers = [[node, z], [258, 30]] if y == 10 else [[node, z]]
        point = [(x+.5-640)*z/200, (360-y-.5)*z/200, -z]
        view["rays"].append({"x": x, "y": y, "point": point, "layers": layers,
                             "normal": [0, 0, 1], "material": "stone"})
        left["ids"][y, x], left["depth"][y, x] = node, code
        left["normals"][y, x], left["lit"][y, x] = [128, 128, 255], [137]*3
        right["ids"][y, x-shift], right["depth"][y, x-shift] = node, code
    return ref, view, left, right


class WorldMetricTests(TestCase):
    def test_nearest_surface(self):
        ref, view, left, _ = two_planes()
        rates = metrics.check_rays(ref, view, left)
        self.assertEqual((rates["samples"], rates["occluded"], rates["match_rate"]), (2304, 64, 1.))
        for name, wrong in (("ids", 258), ("depth", 63990), ("normals", [128, 255, 128]), ("lit", [140]*3)):
            with self.subTest(name=name):
                stale = {**left, name: {p: wrong if p[0] == 10 else v for p, v in left[name].items()}}
                with self.assertRaisesRegex(ValueError, "nearest surface mismatch"):
                    metrics.check_rays(ref, view, stale)

    def test_occluded_subset_is_gated_separately(self):
        ref, view, left, _ = two_planes()
        left["ids"][10, 10] = 258
        self.assertEqual(metrics.check_rays(ref, view, left)["occluded_rate"], 63/64)
        left["ids"][10, 30] = 258
        with self.assertRaisesRegex(ValueError, "nearest surface"):
            metrics.check_rays(ref, view, left)

    def test_depth_quantization(self):
        ref, view, left, _ = two_planes()
        self.assertEqual([metrics.depth_code(view, z) for z in (1, 4, 20, 100)], [0, 49648, 62887, 65535])
        for p in left["depth"]:
            left["depth"][p] += 1
        self.assertEqual(metrics.check_rays(ref, view, left)["depth_rate"], 1.)
        for p in left["depth"]:
            left["depth"][p] += 1
        with self.assertRaisesRegex(ValueError, "nearest surface"):
            metrics.check_rays(ref, view, left)

    def test_stale_rays(self):
        ref, view, left, _ = two_planes()
        with self.assertRaisesRegex(ValueError, "missing or repeated ray"):
            metrics.check_rays(ref, {**view, "rays": view["rays"][:-1]}, left)
        with self.assertRaisesRegex(ValueError, "wrong pixel"):
            metrics.check_rays(ref, {**view, "eye": [1, 0, 0]}, left)
        view["rays"][0]["layers"].reverse()
        with self.assertRaisesRegex(ValueError, "visibility layers"):
            metrics.check_rays(ref, view, left)

    def test_parallax(self):
        _, view, left, right = two_planes()
        other = {**view, "eye": [1, 0, 0]}
        result = metrics.parallax(view, other, left, right)
        self.assertEqual((result["near_px"], result["far_px"]), (50, 10))
        with self.assertRaisesRegex(ValueError, "translation"):
            metrics.parallax(view, view, left, right)
        with self.assertRaisesRegex(ValueError, "correspondences"):
            metrics.parallax(view, other, {**left, "ids": defaultdict(int)}, right)
        with self.assertRaisesRegex(ValueError, "depth-dependent"):
            metrics.parallax({**view, "rays": view["rays"][:1152]}, other, left, right)

    def test_lighting(self):
        hit = {"normal": [0, 0, 1], "point": [2, 0, 3]}
        paint = {"base": [1, .5, 0], "emissive": [0, 0, .25]}
        point = {"kind": "POINT", "vector": [2, 0, 5], "power": [3.52, 1.52, 0]}
        back = {"kind": "SUN", "vector": [0, 0, -1], "power": [1]*3}
        self.assertEqual(metrics.lighting(hit, paint, [point, back]), [255, 137, 137])
        self.assertEqual(metrics.lighting(hit, paint, [back]), [97, 69, 137])

    def test_shadow_contrast(self):
        self.assertAlmostEqual(metrics.luminance((255, 0, 0)), .2126)
        self.assertAlmostEqual(metrics.luminance((128, 128, 128, 255)), .2158605, places=6)
        groups = {"exposed": [(.4, .2), (.4, .6), (.4, .2)], "blocked": [(.5, .1)]}
        contrast = metrics.contrast(groups)
        self.assertEqual((contrast["exposed"], contrast["blocked"]), (3, 1))
        self.assertAlmostEqual(contrast["cycles_ratio"], .5)
        self.assertAlmostEqual(contrast["cpu_ratio"], 1.25)
        with self.assertRaisesRegex(ValueError, "water samples"):
            metrics.contrast({**groups, "blocked": []})

    def test_stale_images_and_source(self):
        scratch = Path(metrics.__file__).parent / "target" / "world-w2"
        scratch.mkdir(exist_ok=True, parents=True)
        with TemporaryDirectory(dir=scratch) as tmp:
            root = Path(tmp)
            hashes = {}
            for name in ("scene.glb", "cycles.png", *(f"reference{i}.png" for i in range(5))):
                (root / name).write_bytes(name.encode())
                hashes[name] = metrics.digest(root / name)
            for name in ("scene.glb", "cycles.png", "reference1.png"):
                (root / name).write_bytes(b"old scene")
                with self.assertRaisesRegex(ValueError, "stale reference"):
                    metrics.validate_source(root, hashes)
                (root / name).write_bytes(name.encode())
                metrics.validate_source(root, hashes)
