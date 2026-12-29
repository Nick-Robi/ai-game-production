from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import visual_pipeline as api


import struct
import zlib


class VisualAudit(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "project"
        self.root.mkdir()
        self.asset = self.root / "sample.png"
        self.asset.write_bytes(b"sample")
        self.prov = self.root / "game/assets/visual_provenance.json"
        self.ledger = self.root / "game/compliance/human_authorship_ledger.json"

    def record(self, asset="a", **options):
        return api.record_visual_provenance(self.root, asset_id=asset, asset_path=self.asset,
                                            generator_model="TRELLIS.2", c2pa_signed=True, **options)

    def png(self, kind, data, depth=8, **chunks):
        def chunk(tag, body):
            return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body))
        header = struct.pack(">IIBBBBB", 1, 1, depth, kind, 0, 0, 0)
        raw = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
        raw += b"".join(chunk(key.encode(), body) for key, body in chunks.items())
        self.asset.write_bytes(raw + chunk(b"IDAT", zlib.compress(b"\0" + data)) + chunk(b"IEND", b""))
        return api.decode_png(self.asset)["pixels"][0]

    def test_transparency(self):
        for kind, count in [(0, 1), (2, 3)]:
            key = b"\x12\x34" * count
            self.assertEqual(self.png(kind, key, 16, tRNS=key)[3], 0)
            self.assertEqual(self.png(kind, key[:-1] + b"\xff", 16, tRNS=key)[3], 255)

    def test_palette(self):
        self.assertEqual(self.png(3, b"\0", PLTE=b"abc")[:3], (97, 98, 99))
        with self.assertRaises(ValueError):
            self.png(3, b"\x01", PLTE=b"abc")
        with self.assertRaises(ValueError):
            self.png(3, b"\0")

    def test_wang(self):
        self.png(2, b"abc")
        valid = dict(tiles=[dict(E=1, W=1, S=2, N=2)])
        self.assertTrue(api.audit_sprite(self.asset, tile_size=1, wang_edges=valid)["valid"])
        for bad in (dict(valid, pairs=[None]), dict(valid, max_channel_delta=None), dict(tiles=[dict(col=None, row=1)])):
            self.assertFalse(api.audit_sprite(self.asset, tile_size=1, wang_edges=bad)["valid"])

    def test_lut(self):
        path = self.root / "lut.cube"
        for suffix in ("", "X"):
            path.write_text(f"LUT_3D_SIZE{suffix} 2\n" + "0 0 0\n" * 8)
            report = api.audit_cube_lut(path)
            self.assertEqual(any("LUT_3D_SIZE" in msg for msg in report["errors"]), bool(suffix))

    def test_signature(self):
        row = self.record()
        self.assertFalse(api.verify_visual_provenance(self.root, require_c2pa=True))
        self.prov.write_text(json.dumps(dict(records=[dict(row, c2pa_signed="false")])))
        self.assertTrue(api.verify_visual_provenance(self.root, require_c2pa=True))

    def test_publication(self):
        self.record()
        old = self.prov.read_bytes()
        self.ledger.write_text("{")
        with self.assertRaises(ValueError):
            self.record("b")
        self.assertEqual(self.prov.read_bytes(), old)
        self.ledger.write_text('{"entries":[]}')
        replace = Path.replace

        def fail_second(path, target):
            if target == self.ledger:
                raise OSError("synthetic publication failure")
            return replace(path, target)

        with patch.object(Path, "replace", fail_second), self.assertRaises(OSError):
            self.record("b")
        self.assertEqual(self.prov.read_bytes(), old)

    def test_actions(self):
        self.record(human_authorship_actions=["  "])
        entry = json.loads(self.ledger.read_text())["entries"][0]
        self.assertFalse(entry["copyrightable_human_selection_or_edit"])

    def test_svg(self):
        svg = self.asset.with_suffix(".svg")
        svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"/>')
        self.assertTrue(api.audit_image(svg)["valid"])
        self.assertFalse(api.audit_image(svg, capsule_slot="logo")["valid"])

    def test_alpha(self):
        self.png(6, b"abc\xff")
        self.assertTrue(api.audit_image(self.asset, check_alpha_coverage=True)["valid"])
        result = api.audit_image(self.asset, check_alpha_coverage=True, min_alpha_coverage=float("nan"))
        self.assertFalse(result["valid"])

    def test_albedo(self):
        for n in (500, 501):
            pixels = [(0, 0, 0, 255)] * n + [(128, 128, 128, 255)] * (25000 - n)
            image = dict(pixels=pixels, width=len(pixels), height=1, has_alpha=False)
            with patch.object(api, "decode_png", return_value=image):
                self.assertEqual(api.audit_image(self.asset, check_pbr_albedo=True)["valid"], n == 500)
    def test_shards(self):
        for key in ("hero/body", "hero_body", "hero/body"):
            self.record(key, shard_role="artist")
        ids = [json.loads(p.read_text())["records"][0]["asset_id"] for p in self.root.rglob("*.provenance.json")]
        self.assertCountEqual(ids, ["hero/body", "hero_body"])

    def test_flags(self):
        for iou, expected in [(0.69, True), (0.75, False), (None, False)]:
            report = dict(format="silhouette_iou", metrics=dict(iou=iou), valid=False, errors=["Silhouette IoU"])
            self.assertEqual("silhouette_mismatch" in api.extract_grading_defect_flags(report), expected)
