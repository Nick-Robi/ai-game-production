import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts.studio_render import fixture, inventory, preview
from scripts.visual_pipeline import decode_png


def average(samples):
    def linear(value):
        x = value / 255
        return x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4

    def srgb(x):
        return round(255 * (12.92*x if x <= .0031308 else 1.055*x**(1/2.4) - .055))

    alpha = sum(s[3] for s in samples)
    if not alpha:
        return (0, 0, 0, 0)
    rgb = [srgb(sum(linear(s[c])*s[3] for s in samples)/alpha) for c in range(3)]
    return (*rgb, round(alpha/4))


class SamplingTests(unittest.TestCase):
    def test_options(self):
        for name in ("asset.glb", "asset.blend"):
            self.assertFalse(preview.parse([name]).antialias)
            args = preview.parse([name, "--materials", "--antialias", "--passes", "lit", "shadowed"])
            self.assertTrue(args.antialias)
            for invalid in ("--gpu", "--passes depth", "--passes flat ids", "--passes normals"):
                with self.assertRaisesRegex(ValueError, "color passes"):
                    preview.parse([name, "--antialias", *invalid.split()])
        for engine in ("cycles", "workbench"):
            with self.assertRaisesRegex(ValueError, "color passes"):
                preview.parse(["asset.blend", "--engine", engine, "--antialias"])

    def test_sample_budget(self):
        args = ["asset.blend", "--antialias", "--width", "1024", "--height", "1024"]
        batch = [*args, "--cameras", "A", "B", "--frames", "1", "2"]
        self.assertEqual(preview.parse(batch).frames, [1, 2])
        with self.assertRaisesRegex(ValueError, "16 Mi"):
            preview.parse([*batch, "3"])
        for dim in ("--width", "--height"):
            with self.assertRaisesRegex(ValueError, "1024"):
                preview.parse(["asset.glb", "--antialias", dim, "1025"])
        self.assertEqual(preview.parse(["asset.glb", "--width", "2048"]).width, 2048)

    def test_sampling_contract(self):
        doc = inventory.read(inventory.MATRIX)
        inventory.validate(doc)
        for profile in ("cpu", "gpu"):
            for tool in ("render", "turntable"):
                schema = doc["native_signatures"][profile][tool]
                self.assertIn("antialias", schema["keys"])
                schema["required"].append("antialias")
                with self.assertRaisesRegex(ValueError, "sampling contract"):
                    inventory.validate(doc)
                schema["required"].remove("antialias")

    def test_default_settings_and_baseline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            fixture.generate(root/"sample")
            output = root/"previews"
            args = ["sample/scene.glb", "--width", "128", "--height", "128"]
            with patch.multiple(preview, ROOT=root, OUTPUT=output), patch.object(preview, "render", return_value={}):
                old = preview.preview(preview.parse(args))
                new = preview.preview(preview.parse([*args, "--antialias"]))
            self.assertNotIn("antialias", old["settings"])
            self.assertEqual(new["settings"], {**old["settings"], "antialias": True})
            with self.assertRaisesRegex(ValueError, "incompatible baseline"):
                preview.compare(new, old)

    def test_transfer_and_straight_alpha(self):
        clear = (255, 255, 255, 0)
        red, black = (255, 0, 0, 255), (0, 0, 0, 255)
        self.assertEqual(average([clear]*4), (0, 0, 0, 0))
        self.assertEqual(average([red, clear, clear, clear]), (255, 0, 0, 64))
        self.assertEqual(average([red, black, clear, clear]), (188, 0, 0, 128))


def smoke():
    case = unittest.TestCase()
    side = 135
    output = preview.inspect_path(preview.OUTPUT, directory=True)[0]
    with tempfile.TemporaryDirectory(dir=output) as tmp:
        source = Path(tmp)/"sample"
        fixture.generate(source)

        def run(size, *flags):
            cmd = [sys.executable, "-B", preview.HERE/"preview.py", source/"scene.glb",
                   "--width", str(size), "--height", str(size), "--passes", "flat", *flags]
            result = subprocess.run(cmd, cwd=preview.ROOT, capture_output=True, timeout=60, check=True)
            directory = preview.ROOT/json.loads(result.stdout)["directory"]
            return directory, decode_png(directory/"f0-c0-flat.png")["pixels"]

        _, high = run(side*2)
        directory, actual = run(side, "--antialias")
        _, repeated = run(side, "--antialias", "--baseline", directory/"report.json")
        case.assertEqual(repeated, actual)
        case.assertEqual(len(actual), side*side)
        case.assertEqual({p[3] for p in actual}, {0, 64, 128, 191, 255})
        for i, pixel in enumerate(actual):
            y, x = divmod(i, side)
            start = y*side*4 + 2*x
            expected = average([high[start+j] for j in (0, 1, 2*side, 2*side+1)])
            if max(abs(a-b) for a,b in zip(pixel, expected, strict=True)) > 1:
                case.fail(f"Pixel {(x,y)} was {pixel}, expected {expected}")
        print("PASS", len(actual), "pixels", directory.name)


if __name__ == "__main__":
    if sys.argv[1:] == ["--smoke"]:
        smoke()
    else:
        unittest.main()
