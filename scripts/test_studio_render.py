import json
import math
from pathlib import Path
import shutil
from statistics import median
import subprocess
import sys
import tempfile
from unittest import TestCase

from scripts.studio_render import inventory, parity
from scripts.studio_render.fixture import COLORS, generate, write_new
from scripts.visual_pipeline import decode_png

ROOT = Path(__file__).resolve().parents[1]
CRATE = ROOT / "scripts" / "studio_render"


class StudioRender(TestCase):
    def test_missing_probe_target(self):
        usage = subprocess.run([sys.executable, "-B", CRATE / "probe.py"], cwd=ROOT,
                               text=True, capture_output=True, timeout=10)
        self.assertEqual(usage.returncode, 2)
        self.assertIn("specify at least one", usage.stderr)
        self.assertEqual(usage.stdout, "")

    def test_exclusive_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = root / "sentinel"
            original.write_bytes(b"preserve")
            old = root / "existing"
            old.mkdir()
            for name in ("scene.glb", "scene.bin", "scene.gltf", "inline.gltf"):
                (old / name).hardlink_to(original)
                with self.assertRaises(FileExistsError):
                    write_new(old / name, b"replacement")
            with self.assertRaises(FileExistsError):
                generate(old)
            self.assertEqual(original.read_bytes(), b"preserve")
            generate(root / "new")
            self.assertEqual((root / "new" / "scene.glb").read_bytes()[:4], b"glTF")

    def test_matrix(self):
        doc = inventory.read(inventory.MATRIX)
        inventory.validate(doc)
        prior, latest = [doc["discovery"][k]["tools"] for k in inventory.GUARDED]
        self.assertNotIn("instance", prior["batch"]["keys"])
        self.assertIn("instance", latest["batch"]["keys"])
        self.assertNotIn("post", prior["render"]["choices"]["action"])
        self.assertIn("post", latest["render"]["choices"]["action"])
        self.assertIn("scripts/character_studio/views.py", doc["references"])
        del doc["routes"]["rust_blender"]["animate"]
        with self.assertRaisesRegex(ValueError, "missing discovery"):
            inventory.validate(doc)
        doc = inventory.read(inventory.MATRIX)
        del doc["workflows"][0]
        with self.assertRaisesRegex(ValueError, "incomplete workflow"):
            inventory.validate(doc)

    def test_benchmark_guards(self):
        metrics = {"iou": 1, "rgb_mae": 0, "alpha_mae": 0, "psnr_db": 60}
        parity.validate(metrics)
        for key, value in [("iou", 0), ("rgb_mae", 32), ("alpha_mae", 9), ("psnr_db", 10), ("iou", float("nan"))]:
            with self.assertRaisesRegex(ValueError, "pixel mismatch"):
                parity.validate({**metrics, key: value})
        parity.unique(["a", "b"])
        with self.assertRaisesRegex(ValueError, "repeated"):
            parity.unique(["a", "a"])
        source = {"bounds": [[-1, -1, -1], [1, 1, 1]], "objects": 1, "lights": 1, "cameras": 1, "triangles": 12}
        self.assertEqual(parity.geometry(source, source), 0)
        for key, value in [("triangles", 11), ("bounds", [[-1, -1, -1], [1, 3, 1]])]:
            with self.assertRaisesRegex(ValueError, "differ"):
                parity.geometry({**source, key: value}, source)

    def test_recorded_samples(self):
        series = inventory.read(CRATE / "measurements.json")
        for key, backend in [("cycles_cpu", "cpu"), ("workbench_vulkan", "gpu")]:
            data = series[key]
            self.assertEqual(data["status"], "PASS")
            self.assertLessEqual(data["max_bounds_error"], parity.GATES["bbox_max"])
            parity.validate(data["worst"])
            for mode in ("cold", "warm", "batch"):
                rows = [row for row in data["rows"] if row["mode"] == mode]
                self.assertEqual(len(rows), data["settings"]["cold" if mode == "cold" else "warm"])
                self.assertGreater(len({row["order"][0] for row in rows}), 1)
                summary = data["summary"][mode]
                for name in ("blender", backend):
                    wall = [row[name][0] for row in rows]
                    self.assertGreater(min(wall), 0)
                    self.assertEqual(median(wall), summary[name]["wall_ms"]["median"])
                    self.assertEqual(sorted(wall)[math.ceil(.95*len(wall))-1], summary[name]["wall_ms"]["p95"])
                    for row in rows:
                        frames = row[name][-1]
                        self.assertEqual(len(frames), 4 if mode == "batch" else 1)
                        self.assertTrue(all(f[1] > 0 and f[3] > 0 for f in frames))
                        self.assertEqual([f[0] for f in frames], [f[0] for f in row["blender"][-1]])
                ratio = summary["blender"]["wall_ms"]["median"] / summary[backend]["wall_ms"]["median"]
                self.assertAlmostEqual(ratio, summary[backend]["median_ratio"])

    def test_native_stdio_and_fixture(self):
        if shutil.which("cargo") is None:
            self.skipTest("cargo not available on PATH")
        for command in ("test", "build"):
            subprocess.run(["cargo", command, "--locked", "--manifest-path", str(CRATE / "Cargo.toml"),
                            "--target-dir", str(CRATE / "target")], check=True, cwd=ROOT, timeout=300)
        binary = CRATE / "target" / "debug" / ("studio-render.exe" if sys.platform == "win32" else "studio-render")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "scene"
            data = generate(root)
            data["extensions"]["KHR_lights_punctual"]["lights"][0]["intensity"] = 0
            write_new(root / "dark.gltf", json.dumps(data).encode())
            self.check_fixture(binary, root)

    def check_fixture(self, binary, root):
        inputs = ("scene.gltf", "inline.gltf", "scene.glb")
        calls = [{"op": "load", "path": name} for name in inputs]
        view = {"op": "render", "width": 128, "height": 128}
        for name in ("depth", "ids", "normals", "color"):
            calls.append({**view, "pass": name, "output": name + ".png"})
        calls.extend([{**view, "shading": "lit", "output": "lit.png"},
                      {**view, "output": "repeat.png"}, {"op": "load", "path": "dark.gltf"},
                      {**view, "shading": "lit", "output": "dark.png"}])
        stream = "".join(json.dumps(call) + "\n" for call in calls)
        proc = subprocess.run([binary, "--root", root], text=True, input=stream, capture_output=True,
                              check=True, timeout=30)
        replies = [json.loads(line) for line in proc.stdout.splitlines()]
        self.assertEqual(len(replies), len(calls))
        self.assertTrue(all(r["ok"] for r in replies), replies)
        for reply in replies[:3]:
            scene = reply["result"]
            self.assertEqual([scene[k] for k in ("objects", "triangles", "cameras", "lights")], [30, 3432, 4, 1])
            self.assertAlmostEqual(scene["bounds"][1][0], 1.451768, places=5)
        images = {file.stem: decode_png(file)["pixels"] for file in root.glob("*.png")}
        flat = images["color"]
        self.assertEqual(images["repeat"], flat)
        mask = [p[3] for p in flat]
        self.assertEqual(set(mask), {0, 255})
        self.assertTrue(.15 < mask.count(255) / len(mask) < .65)
        for pixels in images.values():
            self.assertEqual([p[3] for p in pixels], mask)
        self.assertNotEqual(images["lit"], flat)
        self.assertNotEqual(images["lit"], images["dark"])
        palette = {tuple(bytes.fromhex(c)) for c in COLORS}
        self.assertTrue({p[:3] for p in flat if p[3]} <= palette)
        ids = {r + 256*g + 65536*b for r, g, b, a in images["ids"] if a}
        self.assertTrue(len(ids) > 15 and ids <= set(range(2, 32)))
        for r, g, b, a in set(images["normals"]):
            if a:
                self.assertAlmostEqual(sum((v/127.5 - 1)**2 for v in (r, g, b)), 1, delta=.02)
        self.assertEqual((root / "depth.png").read_bytes()[24:26], bytes([16, 4]))
        self.assertGreater(len({r for r, _, _, a in images["depth"] if a}), 1)
