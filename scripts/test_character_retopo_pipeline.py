from __future__ import annotations

import contextlib
import io
import json
import math
from pathlib import Path
import struct
import tempfile
import unittest

from scripts import blender_character_worker as bcw
from scripts import character_face_wrap as cfw
from scripts import character_mesh_segment as cms
from scripts import character_retopo_guards as crg
from scripts import character_retopo_pipeline as crp
from scripts import visual_pipeline as vp


def _build_box_mesh_parts_glb(path: Path) -> None:
    boxes = [
        ((-0.10, -0.10, 1.48), (0.10, 0.10, 1.74)),
        ((-0.16, -0.10, 0.85), (0.16, 0.12, 1.44)),
        ((-0.14, -0.10, 0.00), (0.14, 0.10, 0.42)),
    ]
    positions: list[tuple[float, float, float]] = []
    uv0: list[tuple[float, float]] = []
    indices: list[int] = []
    quad_faces = [
        (0, 1, 2, 3),
        (4, 7, 6, 5),
        (0, 4, 5, 1),
        (1, 5, 6, 2),
        (2, 6, 7, 3),
        (3, 7, 4, 0),
    ]
    for (x0, y0, z0), (x1, y1, z1) in boxes:
        base = len(positions)
        corners = [
            (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
            (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),
        ]
        positions.extend(corners)
        uv0.extend([(0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8)] * 2)
        for a, b, c, d in quad_faces:
            indices.extend([base + a, base + b, base + c, base + a, base + c, base + d])

    pos_bytes = b"".join(struct.pack("<fff", *p) for p in positions)
    uv0_bytes = b"".join(struct.pack("<ff", *u) for u in uv0)
    idx_bytes = b"".join(struct.pack("<H", i) for i in indices)
    pad = (-len(idx_bytes)) % 4
    bin_bytes = pos_bytes + uv0_bytes + idx_bytes + (b"\x00" * pad)
    xs = [p[0] for p in positions]
    ys = [p[1] for p in positions]
    zs = [p[2] for p in positions]
    doc = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0, "name": "CharacterTest"}],
        "meshes": [{"name": "CharMesh", "primitives": [{"attributes": {"POSITION": 0, "TEXCOORD_0": 1}, "indices": 2}]}],
        "buffers": [{"byteLength": len(bin_bytes)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(pos_bytes), "target": 34962},
            {"buffer": 0, "byteOffset": len(pos_bytes), "byteLength": len(uv0_bytes), "target": 34962},
            {"buffer": 0, "byteOffset": len(pos_bytes) + len(uv0_bytes), "byteLength": len(idx_bytes), "target": 34963},
        ],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": len(positions), "type": "VEC3", "min": [min(xs), min(ys), min(zs)], "max": [max(xs), max(ys), max(zs)]},
            {"bufferView": 1, "componentType": 5126, "count": len(uv0), "type": "VEC2", "min": [0.2, 0.2], "max": [0.8, 0.8]},
            {"bufferView": 2, "componentType": 5123, "count": len(indices), "type": "SCALAR", "min": [0], "max": [len(positions) - 1]},
        ],
    }
    cfw.write_glb(path, doc, bin_bytes)


class CharacterRetopoPipelineTests(unittest.TestCase):
    def test_guards_and_visual_model_registry(self) -> None:
        for allowed in (
            "florence-2-large",
            "grounding-dino-base",
            "sam-2.1",
            "hysts-anime-face-detector",
            "holopart",
            "qremeshify-quadwild-bimdf",
            "instant-meshes",
        ):
            self.assertTrue(vp.check_visual_model(allowed).allowed, allowed)

        for blocked in (
            "p3-sam",
            "hunyuan3d-part",
            "x-part",
            "partpacker",
            "samesh",
            "segformer-b2-clothes",
            "schp",
            "insightface",
            "edgerunner",
            "bpt",
            "exoside-quad-remesher-headless",
        ):
            self.assertFalse(vp.check_visual_model(blocked).allowed, blocked)

        bad_godot = crg.audit_character_retopo_config(
            engine="godot",
            models=["sam-2.1"],
            extensions_used={"EXT_texture_webp"},
        )
        self.assertFalse(bad_godot["valid"])
        bad_ckpt = crg.audit_character_retopo_config(
            engine="unity",
            models=["sam-2.1"],
            weight_paths=["p3sam.pt"],
        )
        self.assertFalse(bad_ckpt["valid"])

    def test_segmentation_routing_and_protected_eyes_invariant(self) -> None:
        positions = [
            (-0.04, -0.10, 1.55), (0.04, -0.10, 1.55), (0.00, -0.10, 1.63),
            (0.00, 0.10, 1.55), (0.06, 0.10, 1.55), (0.03, 0.10, 1.65),
            (-0.10, -0.05, 1.00), (0.10, -0.05, 1.00), (0.00, -0.05, 1.25),
            (-0.08, -0.05, 0.00), (0.08, -0.05, 0.00), (0.00, -0.05, 0.25),
        ]
        faces = [(0, 1, 2), (3, 5, 4), (6, 7, 8), (9, 10, 11)]
        votes = [{}, {"hair": 0.9}, {"torso_outfit": 0.9}, {"boots": 0.9}]
        plan = cms.build_segmentation_plan(
            positions,
            faces,
            multiview_votes=votes,
            profile="stylized_humanoid",
            target_tris=18000,
            protected_eye_faces={0},
        )
        self.assertEqual(plan["face_labels"][0], "face_zone")
        self.assertIn(0, plan["protected_eye_faces"])
        self.assertEqual(plan["parts"]["face_zone"]["strategy"], "preserve_model_first")
        self.assertEqual(bcw.build_quadriflow_kwargs(1000)["use_mesh_symmetry"], False)
        self.assertEqual(bcw.build_export_kwargs(Path("out.glb"), "godot")["export_image_format"], "AUTO")

    def test_cli_plan_and_audit(self) -> None:
        plan = crp.build_pipeline_plan(engine="unreal", profile="stylized_humanoid", target_tris=20000, use_qremeshify=True)
        self.assertEqual(plan["engine"], "unreal")
        self.assertFalse(plan["webp_permitted"])
        self.assertIn("face_zone", plan["parts"])
        f_buf = io.StringIO()
        with contextlib.redirect_stdout(f_buf):
            self.assertEqual(crp.main(["plan", "--engine", "unity", "--target-tris", "15000"]), 0)

        with tempfile.TemporaryDirectory() as tmp:
            glb = Path(tmp) / "char.glb"
            _build_box_mesh_parts_glb(glb)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(crp.main(["audit", str(glb), "--engine", "godot"]), 0)

    @unittest.skipUnless(crp.resolve_blender_binary() is not None, "Blender 5.2+ binary not installed")
    def test_live_headless_blender_run_all_smoke(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            in_glb = root / "raw_char.glb"
            out_glb = root / "clean_char.glb"
            rep_json = root / "report.json"
            lm_json = root / "landmarks.json"
            contract_json = root / "contract.json"
            _build_box_mesh_parts_glb(in_glb)
            contract_json.write_text(
                json.dumps({"landmarks": {k: {"uv": list(v)} for k, v in cfw.DEFAULT_STANDARD_FACE_CONTRACT.items()}}),
                encoding="utf-8",
            )
            report = crp.run_blender_worker_job(
                input_mesh=in_glb,
                output_glb=out_glb,
                engine="godot",
                profile="stylized_humanoid",
                target_tris=1200,
                use_qremeshify=True,
                stage="run-all",
                landmarks_out=lm_json,
                report_out=rep_json,
                contract_path=contract_json,
            )
            self.assertTrue(out_glb.is_file())
            self.assertTrue(rep_json.is_file())
            self.assertTrue(lm_json.is_file())
            self.assertTrue(report["guard_audit"]["valid"])
            self.assertTrue(report["rig_validation"]["valid"])
            self.assertGreater(report["tri_after"], 0)
            self.assertTrue(report["parts"])
            self.assertIn("eye_l", report["socket_anchors"])
            out_doc, _ = cfw.read_glb(out_glb)
            self.assertNotIn("EXT_texture_webp", out_doc.get("extensionsUsed") or [])
            self.assertTrue(any("TEXCOORD_1" in p.get("attributes", {}) for m in out_doc["meshes"] for p in m["primitives"]))


if __name__ == "__main__":
    unittest.main()
