from __future__ import annotations

import json
import math
from pathlib import Path
import struct
import tempfile
import unittest

from scripts import character_face_wrap as cfw


def _build_synthetic_head_glb(path: Path) -> tuple[dict, bytes, bytes]:
    positions = [
        (-0.20, -0.10, 1.50),
        (0.20, -0.10, 1.50),
        (0.20, -0.10, 1.80),
        (-0.20, -0.10, 1.80),
        (-0.10, -0.15, 1.68),
        (0.10, -0.15, 1.68),
        (0.00, -0.18, 1.60),
        (0.00, -0.12, 1.54),
    ]
    uv0 = [
        (0.10, 0.90),
        (0.90, 0.90),
        (0.90, 0.10),
        (0.10, 0.10),
        (0.32, 0.38),
        (0.68, 0.38),
        (0.50, 0.55),
        (0.50, 0.72),
    ]
    indices = [0, 1, 2, 0, 2, 3, 4, 6, 5, 4, 7, 6]

    pos_bytes = b"".join(struct.pack("<fff", *p) for p in positions)
    uv0_bytes = b"".join(struct.pack("<ff", *u) for u in uv0)
    idx_bytes = b"".join(struct.pack("<H", i) for i in indices)
    idx_pad = (-len(idx_bytes)) % 4
    bin_bytes = pos_bytes + uv0_bytes + idx_bytes + (b"\x00" * idx_pad)

    gltf_doc = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0, "name": "Head"}],
        "meshes": [
            {
                "name": "HeadMesh",
                "primitives": [
                    {
                        "attributes": {"POSITION": 0, "TEXCOORD_0": 1},
                        "indices": 2,
                    }
                ],
            }
        ],
        "buffers": [{"byteLength": len(bin_bytes)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(pos_bytes), "target": 34962},
            {"buffer": 0, "byteOffset": len(pos_bytes), "byteLength": len(uv0_bytes), "target": 34962},
            {"buffer": 0, "byteOffset": len(pos_bytes) + len(uv0_bytes), "byteLength": len(idx_bytes), "target": 34963},
        ],
        "accessors": [
            {
                "bufferView": 0,
                "componentType": 5126,
                "count": len(positions),
                "type": "VEC3",
                "min": [-0.20, -0.18, 1.50],
                "max": [0.20, -0.10, 1.80],
            },
            {
                "bufferView": 1,
                "componentType": 5126,
                "count": len(uv0),
                "type": "VEC2",
                "min": [0.10, 0.10],
                "max": [0.90, 0.90],
            },
            {
                "bufferView": 2,
                "componentType": 5123,
                "count": len(indices),
                "type": "SCALAR",
                "min": [0],
                "max": [7],
            },
        ],
    }
    cfw.write_glb(path, gltf_doc, bin_bytes)
    return gltf_doc, pos_bytes, uv0_bytes


class CharacterFaceWrapTests(unittest.TestCase):
    def test_ellipsoid_normals_and_socket_anchors(self) -> None:
        positions = [
            (-0.12, -0.14, 1.55),
            (0.12, -0.14, 1.55),
            (-0.10, -0.15, 1.72),
            (0.10, -0.15, 1.72),
            (0.00, -0.18, 1.62),
            (0.00, 0.10, 1.64),
        ]
        raw = [(0.0, -1.0, 0.0)] * len(positions)
        normals = cfw.compute_ellipsoid_face_normals(positions, raw_normals=raw, tilt_deg=10.0, strength=0.75)
        self.assertEqual(len(normals), len(positions))
        for nx, ny, nz in normals:
            norm_len = math.sqrt(nx * nx + ny * ny + nz * nz)
            self.assertAlmostEqual(norm_len, 1.0, places=5)

        lm3d = cfw.estimate_geometric_face_landmarks(positions)
        anchors = cfw.build_facial_socket_anchors(lm3d)
        self.assertEqual(anchors["mode"], "model_first_layered_sockets")
        self.assertIsNotNone(anchors["eye_l"])
        self.assertIsNotNone(anchors["eye_r"])
        self.assertIsNotNone(anchors["mouth_center"])

        mapped = cfw.map_2d_keypoints_to_3d({"eye_left_outer": (100.0, 120.0)}, {"eye_left_outer": (-0.08, -0.15, 1.68)})
        self.assertEqual(mapped["eye_left_outer"], (-0.08, -0.15, 1.68))

    def test_tps_uv1_glb_remap_preserves_pos_and_uv0_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            in_glb = root / "head_in.glb"
            out_glb = root / "head_out.glb"
            _, orig_pos, orig_uv0 = _build_synthetic_head_glb(in_glb)

            contract_path = root / "face_contract.json"
            contract_path.write_text(
                json.dumps({"landmarks": {k: {"uv": list(v)} for k, v in cfw.DEFAULT_STANDARD_FACE_CONTRACT.items()}}),
                encoding="utf-8",
            )

            res = cfw.remap_glb_uv1(in_glb, out_glb, contract_path=contract_path, landmark_space="position")
            self.assertEqual(res["updated_primitives"], 1)

            out_doc, out_bin = cfw.read_glb(out_glb)
            prim = out_doc["meshes"][0]["primitives"][0]
            attrs = prim["attributes"]
            self.assertIn("TEXCOORD_1", attrs)

            pos_bv = out_doc["bufferViews"][out_doc["accessors"][attrs["POSITION"]]["bufferView"]]
            uv0_bv = out_doc["bufferViews"][out_doc["accessors"][attrs["TEXCOORD_0"]]["bufferView"]]
            out_pos_bytes = out_bin[pos_bv["byteOffset"] : pos_bv["byteOffset"] + pos_bv["byteLength"]]
            out_uv0_bytes = out_bin[uv0_bv["byteOffset"] : uv0_bv["byteOffset"] + uv0_bv["byteLength"]]
            self.assertEqual(out_pos_bytes, orig_pos)
            self.assertEqual(out_uv0_bytes, orig_uv0)

            uv1_acc = out_doc["accessors"][attrs["TEXCOORD_1"]]
            self.assertEqual(uv1_acc["type"], "VEC2")
            self.assertEqual(uv1_acc["componentType"], 5126)
            self.assertEqual(uv1_acc["count"], 8)
            self.assertGreaterEqual(uv1_acc["min"][0], 0.002)
            self.assertLessEqual(uv1_acc["max"][0], 0.998)


if __name__ == "__main__":
    unittest.main()
