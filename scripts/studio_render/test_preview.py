import copy
import hashlib
import json
from math import ceil
from pathlib import Path
from statistics import median
import struct
import tempfile
from unittest import TestCase
from unittest.mock import patch
import zlib

from scripts.studio_render import inventory, parity, preview

HERE = Path(__file__).resolve().parent


class PreviewEvidence(TestCase):
    def test_signatures(self):
        matrix = inventory.read(inventory.MATRIX)
        inventory.validate(matrix)
        for profile in ("cpu", "gpu"):
            for name in ("render", "turntable"):
                changed = copy.deepcopy(matrix)
                changed["native_signatures"][profile][name]["choices"]["shading"].remove("shadowed")
                with self.assertRaisesRegex(ValueError, "shading contract"):
                    inventory.validate(changed)
        row = next(w for w in matrix["workflows"] if w["call"] == "render-time Blender snapshot")
        row["backend"] = "native"
        with self.assertRaisesRegex(ValueError, "preview workflow"):
            inventory.validate(matrix)

    def test_evidence(self):
        doc = inventory.read(HERE/"preview_evidence.json")
        matrix = inventory.read(inventory.MATRIX)
        self.assertEqual(doc["status"], "PASS")
        self.assertEqual(doc["size"], [960, 540])
        for name, h in doc["scripts"].items():
            self.assertEqual(hashlib.sha256((HERE/name).read_bytes().replace(b"\r\n", b"\n")).hexdigest(), h)
        for backend in ("cpu", "gpu"):
            expected = {k: v["schema_sha256"] for k, v in matrix["native_signatures"][backend].items()}
            self.assertEqual(doc["profiles"][backend]["signatures"], expected)
        for key, paired in (("clock","flat"), ("gpu","flat"), ("rotor","rotor_ref")):
            saved, other = (doc["captures"][k] for k in (key, paired))
            self.assertEqual(saved["source"], other["source"])
            self.assertEqual(saved["source"], doc["sources"]["rotor.blend" if key == "rotor" else "observatory.blend"])
            self.assertEqual(saved["renderer"]["sha256"], doc["profiles"][saved["renderer"]["backend"]]["binary"])
            self.assertEqual(len(doc["views"][key]), 1 if key == "rotor" else 4)
            self.assertTrue(saved["warnings"])
            self.assertEqual([frame["frame"] for frame in saved["frames"]], [17] if key == "rotor" else [1, 25])
            for frame in saved["frames"]:
                self.assertEqual(frame["evaluation"], "RENDER")
                self.assertEqual(frame["cameras"], ["Rotor"] if key == "rotor" else ["Gallery", "Plan"])
                self.assertGreater(frame["triangles"], 2000 if key == "rotor" else 100000)
            for row in doc["views"][key]:
                flat = row["flat"]
                parity.validate({k: flat[k] for k in ("rgb_mae", "alpha_mae", "psnr_db", "iou")})
                self.assertGreater(flat["coverage"], .05)
                if key != "gpu":
                    self.assertGreater(row["lighting"]["fraction_darker_over_8"], .005)
                if row["frame"] == 25:
                    self.assertGreater(row["fraction_moved"], .001)
        self.assertEqual(doc["captures"]["auto"]["frames"][0]["cameras"], ["[Auto]"])
        self.assertEqual(doc["captures"]["marker"]["frames"][0]["cameras"], ["Helios"])
        self.assertEqual(doc["captures"]["rotor"]["frames"][0]["instances"], 9)
        self.assertEqual(doc["captures"]["cycles"]["source"], doc["captures"]["clock"]["source"])
        self.assertGreater(doc["clock_cycles"]["visible_rgb_mae"], 0)
        self.assertFalse(doc["replay"]["blender_in_path"])
        self.assertEqual(len(doc["replay"]["changed"]), 3)
        self.assertTrue(doc["replay"]["stable"])
        alpine = doc["world"]
        self.assertEqual(alpine["scene_sha256"], inventory.read(HERE/"world_evidence.json")["controls"]["scene"]["sha256"])
        self.assertEqual(alpine["triangles"], 467237)
        self.assertGreater(alpine["lit"]["cpu_ratio"], 1.)
        self.assertLess(alpine["shadowed"]["cpu_ratio"], .8)
        self.assertEqual([alpine["shadowed"][k] for k in ("blocked", "exposed")], [104, 203])

    def test_timings(self):
        data = inventory.read(HERE/"preview_evidence.json")["benchmark"]
        rows = data["samples"]
        self.assertGreaterEqual(len(rows), 4)
        for i, row in enumerate(rows):
            self.assertEqual(row["order"][0], "blender" if i%2 else "rust")
            self.assertEqual(len(row["views"]), 4)
            for view in row["views"]:
                parity.validate({k: view["flat"][k] for k in ("rgb_mae", "alpha_mae", "psnr_db", "iou")})
            self.assertEqual(len(row["rust"]["views"]), 2)
            self.assertTrue(row["rust"]["adapter"])
            for frame in row["rust"]["views"]:
                self.assertEqual(len(frame["rust_ms"]), 2)
                self.assertGreater(frame["import_ms"], 0)
                self.assertTrue(all(min(times) >= 0 and times[0] > 0 for times in frame["rust_ms"]))
        for route in ("rust", "blender"):
            times = sorted(row[route]["command_ms"] for row in rows)
            self.assertGreater(min(times), 0)
            self.assertEqual(data["summary"][route]["median_ms"], median(times))
            self.assertEqual(data["summary"][route]["p95_ms"], times[ceil(.95*len(times))-1])


class PreviewTests(TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.here = self.root/"scripts"/"studio_render"
        replacements = patch.multiple(preview, ROOT=self.root, HERE=self.here)
        replacements.start()
        self.addCleanup(replacements.stop)

    def test_cargo_release(self):
        for backend in ("cpu", "gpu"):
            base = self.here/"target"/("wgpu" if backend == "gpu" else "")/"release"
            out = base/"build"/"studio-render"/"abc123"/"out"
            out.mkdir(parents=True)
            suffix = ".exe" if preview.os.name == "nt" else ""
            compiled = out/("studio_render"+suffix)
            compiled.write_bytes(b"local cargo build")
            binary = base/("studio-render"+suffix)
            binary.hardlink_to(compiled)
            self.assertEqual(preview.release(backend), binary)
            scene = self.root/(backend+".blend")
            scene.hardlink_to(compiled)
            with self.assertRaisesRegex(ValueError, "unlinked"):
                preview.local(scene)

    def test_paths(self):
        src = self.root/"source file.blend"
        src.write_bytes(b"studio scene")
        self.assertEqual(preview.local(src.name), src)
        for path in (self.root.parent/src.name, "../file.blend", "tools/scene.glb", "source file.blend:ads"):
            with self.assertRaises(ValueError):
                preview.local(path)
        with self.assertRaisesRegex(ValueError, "size"):
            preview.local(src, max_bytes=2)
        try:
            (self.root/"via").symlink_to(self.root, target_is_directory=True)
        except OSError:
            return
        with self.assertRaisesRegex(ValueError, "links"):
            preview.local("via/"+src.name)

    def test_launch(self):
        source = self.root/"two words.blend"
        flags = preview.launch("blender", source)
        for key in ("--offline-mode", "--factory-startup", "--disable-autoexec", "--background"):
            self.assertIn(key, flags)
            self.assertLess(flags.index(key), flags.index(source))
        self.assertEqual(flags[-4:], ["--python-exit-code", "1", "--python", self.here/"blend_capture.py"])
        self.assertNotIn("--python-expr", flags)

    def test_request_limits(self):
        self.assertEqual(preview.parse(["x.blend"]).passes, ["lit"])
        self.assertEqual(preview.parse(["x.glb", "--gpu"]).passes, ["flat"])
        for args in ("x.glb --cameras Plan", "x.glb --engine cycles", "x.blend --frames 1 1",
                     "x.blend --engine workbench --passes flat", "x.glb --frames 3",
                     "x.blend --width 0", "x.blend --height 3", "x.blend --gpu --passes shadowed",
                     "x.blend --width 2048 --height 2048 --frames 1 2 3 --passes flat lit",
                     "x.blend --cameras A B C D E F --frames 1 2 3 4 5 6 --width 64 --height 64"):
            with self.subTest(args=args), self.assertRaises(ValueError):
                preview.parse(args.split())

    def test_mislabeled_capture(self):
        settings = {"engine": "rust", "frames": [7], "cameras": ["Test"]}
        capture = {"blender": "5.3", "engine": "rust",
                   "frames": [{"frame": 7, "cameras": ["Test"], "warnings": [], "capture_ms": 5, "evaluation": "RENDER"}]}
        preview.validate_capture(capture, settings)
        for field, wrong in (("frame", 8), ("cameras", ["Other"]), ("capture_ms", float("nan")), ("evaluation", "VIEWPORT")):
            bad = copy.deepcopy(capture)
            bad["frames"][0][field] = wrong
            with self.assertRaises(ValueError):
                preview.validate_capture(bad, settings)

    def test_baseline(self):
        expected = {"schema": 1, "status": "PASS", "settings": {"width": 128},
                    "frames": [{"frame": 1, "cameras": ["A"],
                                "images": [{"output": "flat.png", "sha256": "1"*64}]}]}
        report = copy.deepcopy(expected)
        self.assertEqual(preview.compare(report, expected), [])
        report["frames"][0]["images"][0]["sha256"] = "2"*64
        self.assertEqual(preview.compare(report, expected), ["flat.png"])
        report["frames"][0]["cameras"][0] = "B"
        with self.assertRaisesRegex(ValueError, "view"):
            preview.compare(report, expected)
        expected["status"] = "FAIL"
        with self.assertRaisesRegex(ValueError, "incompatible"):
            preview.compare(report, expected)

    def test_invalid_baseline(self):
        source = self.root/"test.glb"
        source.write_bytes(b"never rendered")
        output = self.root/"artifacts"/"renderer"/"previews"
        report = output/"run-prior"/"report.json"
        report.parent.mkdir(parents=True)
        args = preview.parse([str(source), "--baseline", str(report)])
        with patch.object(preview, "OUTPUT", output), patch.object(preview, "render") as render:
            for value in ("null", "[]", "{}", '{"status":"PASS","frames":[]}', '{"status":1,"status":2}'):
                report.write_text(value)
                with self.subTest(value=value), self.assertRaisesRegex(ValueError, "baseline"):
                    preview.preview(args)
            render.assert_not_called()

    def test_transparent(self):
        def chunk(tag, data):
            return struct.pack(">I", len(data))+tag+data+struct.pack(">I", zlib.crc32(tag+data))

        head = b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0))
        path = self.root/"one.png"
        for alpha in (255, 0):
            path.write_bytes(head+chunk(b"IDAT", zlib.compress(bytes([2, 255, 255, 255, alpha])))+chunk(b"IEND", b""))
            if alpha:
                self.assertEqual(preview.png(self.root, path.name, 1, 1, "flat")["sha256"], preview.digest(path))
            else:
                with self.assertRaisesRegex(ValueError, "transparent"):
                    preview.png(self.root, path.name, 1, 1, "flat")
