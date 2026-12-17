import io
import json
import struct
import sys
import tempfile
import unittest
import zlib
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import character_art as art
from scripts import studio_orchestrator as studio


def png(index):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", 64, 64, 8, 0, 0, 0, 0)
    rows = bytes([0, index] + list(range(63))) * 64
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


class CharacterArtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.root = Path(directory.name).resolve()
        cls.packet = art.template()
        cls.packet["character"] = "unit-1"
        stages = cls.packet["stages"]
        stages[1]["selected"] = "b"
        turn = stages[2]
        turn["mode"] = "orthos"
        del turn["files"]["video"]
        for view in turn["heights"]:
            turn["heights"][view] = dict(eyes=.92, shoulders=.8, hips=.52, knees=.25)
        number = 0
        for row in stages:
            row.update(author="Alex", recipe="manual pencil 2B at 300dpi")
            for raw in row["files"].values():
                number += 1
                path = cls.root / raw
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(png(number))
            review = row["review"]
            review.update(reviewer="Sam", decision="PASS")
            for key in review["observations"]:
                review["observations"][key] = f"{next(iter(row['files']))} shows clear {key} at scale"
            review["digest"] = art.check(cls.packet, cls.root, row["stage"], True)["digest"]

    def cli(self, packet, *args):
        path = self.root / "character.json"
        path.write_text(json.dumps(packet), encoding="utf-8")
        with redirect_stdout(io.StringIO()) as out:
            code = art.main([str(path), *args])
        result = json.loads(out.getvalue())
        self.assertEqual(code, int(result["status"] != "PASS"))
        return result

    def test_template_and_malformed_packet(self):
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(art.main(["--template"]), 0)
        packet = json.loads(out.getvalue())
        self.assertEqual(self.cli(packet)["status"], "FAIL")
        for malformed in (None, [], {}, {"character": "unit", "stages": [None]}):
            self.assertEqual(self.cli(malformed)["status"], "FAIL")

    def test_complete_and_prefix(self):
        self.assertEqual(self.cli(self.packet)["status"], "PASS")
        packet = deepcopy(self.packet)
        del packet["stages"][6:]
        self.assertEqual(self.cli(packet, "--through", "retopo")["status"], "PASS")
        self.assertEqual(self.cli(packet, "--through", "uv")["status"], "FAIL")
        self.assertEqual(self.cli(packet, "--through", "retopo", "--prepare")["status"], "HOLD")

    def test_stages_cannot_be_skipped_or_reordered(self):
        for index in range(len(art.GATES)):
            with self.subTest(index=index):
                packet = deepcopy(self.packet)
                del packet["stages"][index]
                self.assertEqual(self.cli(packet)["status"], "FAIL")
        packet = deepcopy(self.packet)
        packet["stages"][5:7] = reversed(packet["stages"][5:7])
        self.assertIn("retopo", self.cli(packet)["error"])

    def test_review_mutations(self):
        for field, bad in (("reviewer", " ALEX "), ("role", "character_artist"), ("decision", "HOLD"),
                           ("decision", "FAIL"), ("digest", ""), ("observations", {})):
            packet = deepcopy(self.packet)
            packet["stages"][0]["review"][field] = bad
            self.assertEqual(self.cli(packet)["status"], "FAIL", field)

    def test_submission_mutations_before_approval(self):
        for index, key, value in [(0, "files", {}), (1, "selected", "z"), (2, "mode", "orbit")]:
            packet = deepcopy(self.packet)
            stage = packet["stages"][index]
            stage[key] = value
            self.assertEqual(self.cli(packet, "--through", stage["stage"], "--prepare")["status"], "FAIL")
        for bad in (True, .4, None, float("nan"), .96):
            packet = deepcopy(self.packet)
            packet["stages"][2]["heights"]["left"]["eyes"] = bad
            self.assertEqual(self.cli(packet, "--through", "turnaround", "--prepare")["status"], "FAIL")

    def test_orbit_requires_readable_video(self):
        packet = deepcopy(self.packet)
        turn = packet["stages"][2]
        turn["mode"] = "orbit"
        turn["files"]["video"] = "orbit.mp4"
        (self.root / "orbit.mp4").write_bytes(b"1234ftyp")
        with patch.object(art.subprocess, "run", side_effect=FileNotFoundError):
            self.assertEqual(self.cli(packet, "--through", "turnaround", "--prepare")["status"], "FAIL")
        with patch.object(art.subprocess, "run") as probe:
            probe.return_value.stderr = ""
            probe.return_value.stdout = "7"
            self.assertEqual(self.cli(packet, "--through", "turnaround", "--prepare")["status"], "FAIL")
            probe.return_value.stdout = "96"
            turn["review"]["digest"] = art.check(packet, self.root, "turnaround", True)["digest"]
            self.assertEqual(self.cli(packet, "--through", "turnaround")["status"], "PASS")

    def test_bad_files_and_refreshed_upstream_invalidate_review(self):
        packet = deepcopy(self.packet)
        first = packet["stages"][0]
        for bad in ("sketches/b.png", "missing.png", "../", "character.json"):
            first["files"]["a"] = bad
            self.assertEqual(self.cli(packet, "--through", "sketches", "--prepare")["status"], "FAIL")
        (self.root / "new.png").write_bytes(png(170))
        first["files"]["a"] = "new.png"
        self.assertIn("sketches: stale", self.cli(packet)["error"])
        first["review"]["digest"] = art.check(packet, self.root, "sketches", True)["digest"]
        self.assertIn("design: stale", self.cli(packet)["error"])

    def test_route(self):
        stages = studio.route_pipeline(ROOT, "3d-character")["stages"]
        commands = [[cmd.split()[-1] for cmd in stage["oracle_commands"] if "character_art.py" in cmd]
                    for stage in stages]
        self.assertEqual(commands, [["sketches", "design", "turnaround"], ["clay", "sculpt"],
                                    ["retopo", "uv", "bake", "texture"], ["skin", "animation"],
                                    ["engine"], ["character.json"]])


if __name__ == "__main__":
    unittest.main()
