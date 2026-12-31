from binascii import crc32
import math
from pathlib import Path
from statistics import median
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts.studio_render import fixture, inventory, motion_bake, motion_check, motion_fixture, parity


class MotionChecks(TestCase):
    def test_validator_scope(self):
        scratch = motion_check.HERE / "target" / "motion-b3"
        scratch.mkdir(exist_ok=True, parents=True)
        marker = "MOTION_PARENT_MARKER"
        with TemporaryDirectory(dir=scratch) as directory, patch.dict("os.environ", {marker: "control"}):
            root = Path(directory) / "scene"
            fixture.generate(root)
            with patch.object(sys, "path", [str(motion_check.HERE), *sys.path]), patch(
                    "subprocess.run", wraps=subprocess.run) as runner:
                motion_check.validate_rig("drop", root)
            options = runner.call_args.kwargs
            self.assertTrue("env" in options and marker not in options["env"])
            self.assertEqual(options["cwd"], root)
            self.assertEqual(inventory.read(root / "qa.json")["path"], "scene.glb")

    def test_matrix_contract(self):
        matrix = inventory.read(inventory.MATRIX)
        inventory.validate(matrix)
        for profile in ("cpu", "gpu"):
            fields = matrix["native_signatures"][profile]["render"]["keys"]
            fields.remove("time")
            with self.assertRaisesRegex(ValueError, "motion fields"):
                inventory.validate(matrix)
            fields.append("time")
        row = next(row for row in matrix["workflows"] if row["call"] == "evaluated mesh")
        row["call"] = "anonymous"
        with self.assertRaisesRegex(ValueError, "incomplete workflow"):
            inventory.validate(matrix)

    def test_evidence(self):
        record = inventory.read(motion_check.HERE / "motion_evidence.json")
        self.assertEqual(record["release"], inventory.read(inventory.MATRIX)["revision"])
        self.assertEqual(record["gates"], {**parity.GATES, "max_corner_m": motion_check.TOLERANCE})
        for name, frames in motion_check.FRAMES.items():
            fixture = record["fixtures"][name]
            if name == "drop":
                self.assertLessEqual(fixture["max_bake_error_m"], 1e-5)
            for backend in ("cpu", "gpu"):
                proof = fixture[backend]
                self.assertEqual(proof["frames"], frames)
                self.assertEqual(proof["triangles"], 1008 if name == "drop" else 1880)
                self.assertEqual(proof["corners"], 3*proof["triangles"]*len(frames))
                self.assertLessEqual(proof["max_corner_m"], motion_check.TOLERANCE)
                self.assertLessEqual(proof["max_bounds_m"], parity.GATES["bbox_max"])
                parity.validate(proof["worst"])
        midway = record["fixtures"]["midway"]
        self.assertEqual(midway["glb_sha256"], record["fixtures"]["picker"]["glb_sha256"])
        self.assertEqual(midway["subframe"], .5)
        self.assertEqual(midway["cpu"]["frames"], list(range(24)))
        for key, backend in [("cycles_cpu", "cpu"), ("workbench_vulkan", "gpu")]:
            data = record[key]
            self.assertEqual(data["status"], "PASS")
            self.assertTrue(data["settings"]["motion"])
            self.assertEqual(data["binary_sha256"], record["fixtures"]["picker"][backend]["binary_sha256"])
            self.assertEqual(data["source_sha256"], record["fixtures"]["picker"]["glb_sha256"])
            self.assertLessEqual(max(data["max_pose_error_m"].values()), motion_check.TOLERANCE)
            parity.validate(data["worst"])
            self.check_trials(data, backend)

    def check_trials(self, data, backend):
        for mode in ("cold", "warm", "batch"):
            rows = [r for r in data["rows"] if r["mode"] == mode]
            self.assertEqual(len(rows), data["settings"]["cold" if mode == "cold" else "warm"])
            self.assertGreater(len({r["order"][0] for r in rows}), 1)
            section = data["summary"][mode]
            for name in ("blender", backend):
                wall = sorted(row[name][0] for row in rows)
                self.assertGreater(min(wall), 0)
                self.assertEqual(median(wall), section[name]["wall_ms"]["median"])
                self.assertEqual(wall[math.ceil(.95*len(wall))-1], section[name]["wall_ms"]["p95"])
                for i, row in enumerate(rows):
                    slots = [(i+j) % 4 for j in range(4 if mode == "batch" else 1)]
                    frames = row[name][-1]
                    self.assertEqual([f[6] for f in frames], [slot/4 for slot in slots])
                    self.assertTrue(all(f[0] == f[5] == 0 and min(f[1], f[3], f[7]) > 0 for f in frames))
            ratio = section["blender"]["wall_ms"]["median"] / section[backend]["wall_ms"]["median"]
            self.assertAlmostEqual(ratio, section[backend]["median_ratio"])

    def test_picker_draws(self):
        body = motion_fixture.picker()
        self.assertEqual(len(set(body.colors)), 4)
        self.assertLessEqual(len(body.faces), 2048)
        self.assertTrue(any(len(w) > 1 for w in body.weights))
        self.assertTrue(all(math.isclose(sum(w.values()), 1) for w in body.weights))
        self.assertEqual({key for w in body.weights for key in w}, {"base", "lift", "reach", "wrist"})
        for color in set(body.colors):
            moved = any(body.grip[i] for tri, paint in zip(body.faces, body.colors, strict=True)
                        if paint == color for i in tri)
            self.assertTrue(moved, color)

    def test_collision_origin(self):
        base = motion_bake.platform_parts(motion_fixture.Parts, motion_fixture.panel)
        motion_bake.check_center(base.points)
        with self.assertRaisesRegex(ValueError, "collider"):
            motion_bake.check_center([(x, y, z-.12) for x, y, z in base.points])

    def test_depth_low_byte(self):
        ihdr = b"IHDR" + struct.pack(">IIBBBBB", 2, 1, 16, 4, 0, 0, 0)
        buf = bytes(12)+ihdr+struct.pack(">I", crc32(ihdr))+b"unchanged"
        stream = motion_check.depth_stream(buf).getvalue()
        self.assertEqual(stream[24:26], bytes([8, 6]))
        self.assertEqual(stream[33:], buf[33:])
        self.assertEqual(crc32(stream[12:29]), int.from_bytes(stream[29:33]))
        self.assertEqual([motion_check.depth_codes(2, low) for low in (6, 12)], [518, 524])
        for wrong in (stream, buf[:29]+bytes(4), b""):
            with self.assertRaises(ValueError):
                motion_check.depth_stream(wrong)

    def test_geometry_gate(self):
        a, b, c, d = (0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 0)
        expected = [a, b, c, b, d, c]
        self.assertEqual(motion_check.check_mesh(expected, [d, c, b, c, a, b]), 0)
        err = motion_check.check_mesh(expected, [(0, 0, .00009), b, c, b, d, c])
        self.assertAlmostEqual(err, .00009)
        for points in ([], expected[:-1], expected[:3]*2, [c, b, a, b, d, c], [a, b, d, b, c, c],
                       [(.05, 0, 0), *expected[1:]], [(float("nan"), 0, 0), *expected[1:]]):
            with self.subTest(points=points), self.assertRaises(ValueError):
                motion_check.check_mesh(expected, points)

    def test_half_frame_timestamps(self):
        samples = [{"frame": i, "time": (i+.5)/24} for i in range(24)]
        motion_check.validate_timeline("midway", {"fps": 24, "samples": samples})
        for index, direction in [(2, 1), (5, 0)]:
            t = samples[index]["time"]
            motion_check.verify_pose({"animation": 0, "time": t, "sample_ms": .1}, t)
            wrong = math.nextafter(t, direction)
            with self.assertRaisesRegex(ValueError, "metadata"):
                motion_check.verify_pose({"animation": 0, "time": wrong, "sample_ms": .1}, t)
        for s in samples:
            s["time"] = s["frame"]/24
        with self.assertRaisesRegex(ValueError, "invalid sample times"):
            motion_check.validate_timeline("midway", {"fps": 24, "samples": samples})

    def test_sample_coverage_and_solver(self):
        samples = [{"frame": i, "time": i/24} for i in range(0, 37, 4)]
        tracks = dict.fromkeys("abc", [2., .41, .82]+[.35]*34)
        data = {"fps": 24, "samples": samples, "solver": {"heights": tracks, "max_bake_error_m": 0}}
        motion_check.validate_timeline("drop", data)
        for bad in (samples[1:], samples[::-1], [*samples, samples[-1]]):
            with self.assertRaisesRegex(ValueError, "timeline"):
                motion_check.validate_timeline("drop", dict(data, samples=bad))
        for bad in ([.9]*37, [2.] + [.40]*36, [2., .1, .9]):
            tracks["c"] = bad
            with self.assertRaises(ValueError):
                motion_check.validate_timeline("drop", data)
