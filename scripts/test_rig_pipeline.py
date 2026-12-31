import json
from pathlib import Path
import struct
import tempfile
import unittest

from scripts import rig_pipeline as rp


_ARKIT_SHAPES = (
    "browInnerUp", "cheekPuff", "jawForward", "jawLeft", "jawOpen", "jawRight",
    "mouthClose", "mouthFunnel", "mouthLeft", "mouthPucker", "mouthRight",
    "mouthRollLower", "mouthRollUpper", "mouthShrugLower", "mouthShrugUpper", "tongueOut",
) + tuple(
    stem + side
    for stem in (
        "browDown", "browOuterUp", "cheekSquint", "eyeBlink", "eyeLookDown", "eyeLookIn",
        "eyeLookOut", "eyeLookUp", "eyeSquint", "eyeWide", "mouthDimple", "mouthFrown",
        "mouthLowerDown", "mouthPress", "mouthSmile", "mouthStretch", "mouthUpperUp", "noseSneer",
    )
    for side in ("Left", "Right")
)


def _pack_glb(doc: dict, bin_payload: bytes) -> bytes:
    json_raw = json.dumps(doc, separators=(",", ":")).encode("utf-8")
    while len(json_raw) % 4 != 0:
        json_raw += b" "
    while len(bin_payload) % 4 != 0:
        bin_payload += b"\x00"
    total_len = 12 + 8 + len(json_raw) + 8 + len(bin_payload)
    header = struct.pack("<III", rp.GLB_MAGIC, 2, total_len)
    json_chunk = struct.pack("<II", len(json_raw), rp.CHUNK_JSON) + json_raw
    bin_chunk = struct.pack("<II", len(bin_payload), rp.CHUNK_BIN) + bin_payload
    return header + json_chunk + bin_chunk


def _build_rigged_glb(
    *,
    skinned_node_translation: list[float] | None = None,
    bone_names: tuple[str, str] = ("root", "DEF-spine_01"),
    parent_bone_scale: list[float] | None = None,
    weights: tuple[float, float, float, float] = (0.75, 0.25, 0.0, 0.0),
    joints_tuple: tuple[int, int, int, int] = (0, 1, 0, 0),
    add_joints1: bool = False,
    quat_key: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 1.0),
    anim_times: tuple[float, float] = (0.0, 0.5),
    root_scale_anim: tuple[float, float, float] | None = None,
    include_arkit52: bool = False,
    arkit_shapes: tuple[str, ...] = _ARKIT_SHAPES,
    tangent: tuple[float, float, float, float] | None = None,
) -> bytes:
    bin_parts: list[bytes] = []
    buffer_views: list[dict] = []
    accessors: list[dict] = []

    def add_accessor(raw_bytes: bytes, comp_type: int, count: int, acc_type: str, normalized: bool = False) -> int:
        while len(raw_bytes) % 4 != 0:
            raw_bytes += b"\x00"
        offset = sum(len(p) for p in bin_parts)
        bin_parts.append(raw_bytes)
        bv_idx = len(buffer_views)
        buffer_views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(raw_bytes)})
        acc_idx = len(accessors)
        acc: dict = {
            "bufferView": bv_idx,
            "componentType": comp_type,
            "count": count,
            "type": acc_type,
        }
        if normalized:
            acc["normalized"] = True
        accessors.append(acc)
        return acc_idx

    pos_acc = add_accessor(struct.pack("<3f", 0.0, 1.0, 0.0), 5126, 1, "VEC3")
    j0_acc = add_accessor(struct.pack("<4B", *joints_tuple), 5121, 1, "VEC4")
    w0_acc = add_accessor(struct.pack("<4f", *weights), 5126, 1, "VEC4")

    attrs: dict[str, int] = {"POSITION": pos_acc, "JOINTS_0": j0_acc, "WEIGHTS_0": w0_acc}
    if tangent is not None:
        attrs["TANGENT"] = add_accessor(struct.pack("<4f", *tangent), 5126, 1, "VEC4")
    if add_joints1:
        attrs["JOINTS_1"] = add_accessor(struct.pack("<4B", 0, 0, 0, 0), 5121, 1, "VEC4")
        attrs["WEIGHTS_1"] = add_accessor(struct.pack("<4f", 0.0, 0.0, 0.0, 0.0), 5126, 1, "VEC4")

    ident_ibm = struct.pack("<16f", *rp.IDENTITY_MATRIX)
    ibm_acc = add_accessor(ident_ibm * 2, 5126, 2, "MAT4")

    t_acc = add_accessor(struct.pack("<2f", *anim_times), 5126, 2, "SCALAR")
    r_acc = add_accessor(struct.pack("<8f", 0.0, 0.0, 0.0, 1.0, *quat_key), 5126, 2, "VEC4")

    samplers = [{"input": t_acc, "output": r_acc, "interpolation": "LINEAR"}]
    channels = [{"sampler": 0, "target": {"node": 1, "path": "rotation"}}]

    if root_scale_anim is not None:
        s_acc = add_accessor(struct.pack("<6f", 1.0, 1.0, 1.0, *root_scale_anim), 5126, 2, "VEC3")
        samplers.append({"input": t_acc, "output": s_acc, "interpolation": "LINEAR"})
        channels.append({"sampler": 1, "target": {"node": 0, "path": "scale"}})

    root_node: dict = {"name": bone_names[0], "children": [1]}
    if parent_bone_scale is not None:
        root_node["scale"] = parent_bone_scale
    child_node: dict = {"name": bone_names[1]}
    mesh_node: dict = {"name": "HeroMesh", "mesh": 0, "skin": 0}
    if skinned_node_translation is not None:
        mesh_node["translation"] = skinned_node_translation

    mesh_def: dict = {"name": "HeroBody", "primitives": [{"attributes": attrs}]}
    if include_arkit52:
        mesh_def["extras"] = {"targetNames": list(arkit_shapes)}

    bin_blob = b"".join(bin_parts)
    doc = {
        "asset": {"version": "2.0"},
        "buffers": [{"byteLength": len(bin_blob)}],
        "bufferViews": buffer_views,
        "accessors": accessors,
        "nodes": [root_node, child_node, mesh_node],
        "meshes": [mesh_def],
        "skins": [{"name": "HeroRig", "joints": [0, 1], "skeleton": 0, "inverseBindMatrices": ibm_acc}],
        "animations": [{"name": "Run-loop", "samplers": samplers, "channels": channels}],
    }
    return _pack_glb(doc, bin_blob)


class RigPipelineTests(unittest.TestCase):
    def test_valid_deform_glb_and_cli_flags(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            glb_path = Path(tmp) / "hero_clean.glb"
            glb_path.write_bytes(_build_rigged_glb(include_arkit52=True))

            report = rp.inspect_rig(glb_path, max_influences=4, max_bones=64, check_arkit52=True)
            self.assertTrue(report["valid"], report["errors"])
            self.assertEqual(report["summary"]["morph_targets_named"], 52)
            self.assertEqual(report["summary"]["arkit52_missing"], 0)
            self.assertEqual(report["summary"]["skins"][0]["bones"], 2)
            anim = report["summary"]["animations"][0]
            self.assertEqual(anim["duration_ms"], 500.0)
            self.assertEqual(anim["ticks_60hz"], 30.0)
            self.assertTrue(anim["loop_convention"])

            exit_code = rp.main(["validate", str(glb_path), "--max-influences", "4", "--max-bones", "64", "--deform-only", "--require-skin", "--check-arkit52"])
            self.assertEqual(exit_code, 0)

    def test_arkit_requires_each_of_the_52_named_shapes(self) -> None:
        self.assertEqual(len(set(_ARKIT_SHAPES)), 52)
        self.assertCountEqual(rp.ARKIT_52_BLENDSHAPES, _ARKIT_SHAPES)
        with tempfile.TemporaryDirectory() as tmp:
            glb_path = Path(tmp) / "one_missing.glb"
            shapes = tuple(name for name in _ARKIT_SHAPES if name != "tongueOut")
            glb_path.write_bytes(_build_rigged_glb(include_arkit52=True, arkit_shapes=shapes))
            self.assertTrue(rp.inspect_rig(glb_path)["valid"])
            report = rp.inspect_rig(glb_path, check_arkit52=True)
            self.assertFalse(report["valid"])
            self.assertEqual(report["summary"]["arkit52_missing"], 1)
            self.assertEqual(len(report["errors"]), 1)
            self.assertRegex(report["errors"][0], r"ARKit 52 audit failed: missing 1/52 .*tongueOut")

    def test_catches_skinned_node_transform_and_helper_bone_leaks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            glb_path = Path(tmp) / "bad_rig.glb"
            glb_path.write_bytes(_build_rigged_glb(skinned_node_translation=[0.0, 1.2, 0.0], bone_names=("CTRL-root", "hand_l_end"), parent_bone_scale=[1.0, 2.0, 1.0]))
            report = rp.inspect_rig(glb_path)
            self.assertFalse(report["valid"])
            joined = "\n".join(report["errors"])
            self.assertIn("non-identity local TRS", joined)
            self.assertIn("non-deform helper/leaf bones leaked", joined)
            self.assertIn("non-uniform scale on parent deform bones", joined)

    def test_catches_weight_normalization_influence_cap_and_bad_quaternions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            glb_path = Path(tmp) / "bad_weights_anim.glb"
            glb_path.write_bytes(_build_rigged_glb(weights=(0.4, 0.2, 0.0, 0.0), add_joints1=True, quat_key=(0.0, 0.0, 0.0, 2.5), anim_times=(0.5, 0.1), root_scale_anim=(1.0, 1.5, 1.0)))
            report = rp.inspect_rig(glb_path, max_influences=4, check_arkit52=True)
            self.assertFalse(report["valid"])
            joined = "\n".join(report["errors"])
            self.assertIn("JOINTS_1/WEIGHTS_1", joined)
            self.assertIn("weights not normalized to 1.0", joined)
            self.assertIn("non-unit quaternion", joined)
            self.assertIn("non-monotonic timestamps", joined)
            self.assertIn("animated scale on root bone", joined)
            self.assertIn("ARKit 52 audit failed", joined)

    def test_sparse_morph_accessor_godot_meshopt_gate_and_slotted_split_warning(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bin_parts = [
                struct.pack("<3f", 0.0, 1.0, 0.0),
                struct.pack("<4B", 0, 1, 0, 0),
                struct.pack("<4f", 1.0, 0.0, 0.0, 0.0),
                struct.pack("<16f", *rp.IDENTITY_MATRIX) * 2,
                struct.pack("<Hxx", 0),
                struct.pack("<3f", 0.0, -0.04, 0.0),
                struct.pack("<2f", 0.0, 0.5),
                struct.pack("<8f", 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0),
            ]
            blob = b"".join(bin_parts)
            doc = {
                "asset": {"version": "2.0"},
                "buffers": [{"byteLength": len(blob)}],
                "bufferViews": [
                    {"buffer": 0, "byteOffset": 0, "byteLength": 12},
                    {"buffer": 0, "byteOffset": 12, "byteLength": 4},
                    {"buffer": 0, "byteOffset": 16, "byteLength": 16},
                    {"buffer": 0, "byteOffset": 32, "byteLength": 128},
                    {"buffer": 0, "byteOffset": 160, "byteLength": 2},
                    {"buffer": 0, "byteOffset": 164, "byteLength": 12},
                    {"buffer": 0, "byteOffset": 176, "byteLength": 8},
                    {"buffer": 0, "byteOffset": 184, "byteLength": 32},
                ],
                "accessors": [
                    {"bufferView": 0, "componentType": 5126, "count": 1, "type": "VEC3"},
                    {"bufferView": 1, "componentType": 5121, "count": 1, "type": "VEC4"},
                    {"bufferView": 2, "componentType": 5126, "count": 1, "type": "VEC4"},
                    {"bufferView": 3, "componentType": 5126, "count": 2, "type": "MAT4"},
                    {
                        "componentType": 5126,
                        "count": 1,
                        "type": "VEC3",
                        "sparse": {
                            "count": 1,
                            "indices": {"bufferView": 4, "componentType": 5123},
                            "values": {"bufferView": 5},
                        },
                    },
                    {"bufferView": 6, "componentType": 5126, "count": 2, "type": "SCALAR"},
                    {"bufferView": 7, "componentType": 5126, "count": 2, "type": "VEC4"},
                ],
                "nodes": [
                    {"name": "root", "children": [1]},
                    {"name": "DEF-hips"},
                    {"name": "HeroMesh", "mesh": 0, "skin": 0},
                ],
                "meshes": [
                    {
                        "name": "HeroBody",
                        "primitives": [
                            {
                                "attributes": {"POSITION": 0, "JOINTS_0": 1, "WEIGHTS_0": 2},
                                "targets": [{"POSITION": 4}],
                            }
                        ],
                        "extras": {"targetNames": ["jawOpen"]},
                    }
                ],
                "skins": [{"name": "HeroRig", "joints": [0, 1], "inverseBindMatrices": 3}],
                "animations": [
                    {"name": "Idle-loop", "samplers": [{"input": 5, "output": 6}], "channels": [{"sampler": 0, "target": {"node": 1, "path": "rotation"}}]},
                    {"name": "Idle-loop.001", "samplers": [{"input": 5, "output": 6}], "channels": [{"sampler": 0, "target": {"node": 1, "path": "rotation"}}]},
                ],
            }
            sparse_glb = Path(tmp) / "sparse_hero.glb"
            sparse_glb.write_bytes(_pack_glb(doc, blob))
            rep = rp.inspect_rig(sparse_glb, engine="godot")
            self.assertFalse(rep["valid"])
            self.assertIn("Split animation clip 'Idle-loop.001'", "\n".join(rep["errors"]))

            rep_warn = rp.inspect_rig(sparse_glb, engine="godot", allow_split_actions=True)
            self.assertTrue(rep_warn["valid"], rep_warn["errors"])
            self.assertEqual(
                rep_warn["warnings"],
                ["Split animation clip 'Idle-loop.001' alongside 'Idle-loop' (in Blender 4.4+/5.x Slotted Actions, push Armature + ShapeKey slots onto matching NLA_TRACKS)"],
            )

            doc["animations"] = [doc["animations"][0]]
            doc["extensionsUsed"] = ["EXT_meshopt_compression"]
            doc["extensionsRequired"] = ["EXT_meshopt_compression"]
            doc["buffers"].append({"byteLength": 64})
            meshopt_glb = Path(tmp) / "meshopt_hero.glb"
            meshopt_glb.write_bytes(_pack_glb(doc, blob))
            rep_godot = rp.inspect_rig(meshopt_glb, engine="godot")
            self.assertFalse(rep_godot["valid"])
            self.assertIn("EXT_meshopt_compression", "\n".join(rep_godot["errors"]))
            rep_any = rp.inspect_rig(meshopt_glb, engine="any")
            self.assertTrue(rep_any["valid"], rep_any["errors"])

            doc["bufferViews"][2]["extensions"] = {"EXT_meshopt_compression": {"buffer": 1, "byteLength": 16, "count": 1, "byteStride": 16, "mode": "ATTRIBUTES"}}
            packed_meshopt_glb = Path(tmp) / "packed_meshopt_hero.glb"
            packed_meshopt_glb.write_bytes(_pack_glb(doc, blob))
            rep_packed = rp.inspect_rig(packed_meshopt_glb, engine="any")
            self.assertFalse(rep_packed["valid"])
            self.assertTrue(rep_packed["summary"]["unverified_checks"])
            self.assertIn("prevented raw verification", "\n".join(rep_packed["errors"]))
            rep_packed_allow = rp.inspect_rig(packed_meshopt_glb, engine="any", allow_unverified_meshopt=True)
            self.assertTrue(rep_packed_allow["valid"], rep_packed_allow["errors"])
            self.assertTrue(rep_packed_allow["warnings"])

    def test_bug05_pole_bone_regex_catches_pole_targets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            glb_path = Path(tmp) / "pole_leak.glb"
            glb_path.write_bytes(_build_rigged_glb(bone_names=("root", "Pole_elbow_L")))
            report = rp.inspect_rig(glb_path)
            self.assertFalse(report["valid"])
            self.assertIn("Pole_elbow_L", "\n".join(report["errors"]))

            infix_glb = Path(tmp) / "infix_pole.glb"
            infix_glb.write_bytes(_build_rigged_glb(bone_names=("root", "Knee_Pole_L")))
            rep_infix = rp.inspect_rig(infix_glb)
            self.assertFalse(rep_infix["valid"])
            self.assertIn("Knee_Pole_L", "\n".join(rep_infix["errors"]))

    def test_nonzero_anim_start_duration_split_001_002_and_malformed_bounds(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            glb_bytes = _build_rigged_glb(anim_times=(1.0, 1.5))
            base_path = Path(tmp) / "base.glb"
            base_path.write_bytes(glb_bytes)
            doc, bufs = rp.load_gltf_container(base_path)
            blob = bufs[0]
            doc["animations"][0]["name"] = "Walk.001"
            doc["animations"].append({"name": "Walk.002", "samplers": doc["animations"][0]["samplers"], "channels": doc["animations"][0]["channels"]})
            shifted = Path(tmp) / "shifted_split.glb"
            shifted.write_bytes(_pack_glb(doc, blob))
            rep = rp.inspect_rig(shifted)
            self.assertFalse(rep["valid"])
            self.assertAlmostEqual(rep["summary"]["animations"][0]["duration_ms"], 500.0, places=1)
            self.assertIn("Split animation clip", "\n".join(rep["errors"]))

            doc["animations"] = [doc["animations"][0]]
            doc["accessors"][2]["bufferView"] = 999
            bad_bv = Path(tmp) / "bad_bv.glb"
            bad_bv.write_bytes(_pack_glb(doc, blob))
            rep_bad = rp.inspect_rig(bad_bv)
            self.assertFalse(rep_bad["valid"])
            self.assertIn("out of range", "\n".join(rep_bad["errors"]))

    def test_web_and_custom_engine_rig_profiles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            glb_path = Path(tmp) / "hero_web.glb"
            glb_path.write_bytes(_build_rigged_glb())
            doc, bufs = rp.load_gltf_container(glb_path)
            doc["extensionsUsed"] = ["KHR_draco_mesh_compression"]
            draco_glb = Path(tmp) / "hero_draco.glb"
            draco_glb.write_bytes(_pack_glb(doc, bufs[0]))

            rep_web = rp.inspect_rig(draco_glb, engine="web")
            self.assertTrue(rep_web["valid"], rep_web["errors"])
            self.assertTrue(any("DRACOLoader" in w for w in rep_web["warnings"]), rep_web["warnings"])

            rep_custom = rp.inspect_rig(glb_path, engine="custom")
            self.assertTrue(rep_custom["valid"], rep_custom["errors"])

            doc["extensionsUsed"] = ["EXT_texture_webp"]
            webp_glb = Path(tmp) / "hero_webp.glb"
            webp_glb.write_bytes(_pack_glb(doc, bufs[0]))
            for eng in ("godot", "unity", "unreal"):
                rep_webp = rp.inspect_rig(webp_glb, engine=eng)
                self.assertFalse(rep_webp["valid"], f"Expected EXT_texture_webp rejected on {eng}")
                self.assertIn("EXT_texture_webp", "\n".join(rep_webp["errors"]))
            rep_webp_web = rp.inspect_rig(webp_glb, engine="web")
            self.assertTrue(rep_webp_web["valid"], rep_webp_web["errors"])
            self.assertTrue(any("EXT_texture_webp" in w for w in rep_webp_web["warnings"]))

    def test_check_tangents_and_spring_scale_gates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            no_tan = root / "no_tan.glb"
            no_tan.write_bytes(_build_rigged_glb())
            self.assertFalse(rp.inspect_rig(no_tan, check_tangents=True)["valid"])
            self.assertIn("missing TANGENT", "\n".join(rp.inspect_rig(no_tan, check_tangents=True)["errors"]))

            ok_tan = root / "ok_tan.glb"
            ok_tan.write_bytes(_build_rigged_glb(tangent=(1.0, 0.0, 0.0, -1.0)))
            self.assertTrue(rp.inspect_rig(ok_tan, check_tangents=True)["valid"])
            self.assertEqual(rp.main(["validate", str(ok_tan), "--check-tangents", "--check-spring-scale"]), 0)

            for name, bad_t in (("zero", (0.0, 0.0, 0.0, 1.0)), ("nonunit", (1.2, 0.0, 0.0, 1.0)), ("badw", (1.0, 0.0, 0.0, 0.0)), ("nan", (float("nan"), 0.0, 0.0, 1.0))):
                p = root / f"bad_{name}.glb"
                p.write_bytes(_build_rigged_glb(tangent=bad_t))
                rep = rp.inspect_rig(p, check_tangents=True)
                self.assertFalse(rep["valid"], name)
                self.assertIn("TANGENT", "\n".join(rep["errors"]))

            doc, bufs = rp.load_gltf_container(ok_tan)
            doc["nodes"][0]["scale"] = [100.0, 100.0, 100.0]
            doc["extensions"] = {"VRMC_springBone": {"specVersion": "1.0", "colliders": [], "colliderGroups": [], "springs": [{"center": 0, "joints": [{"node": 1}]}]}}
            bad_spring = root / "bad_spring.glb"
            bad_spring.write_bytes(_pack_glb(doc, bufs[0]))
            rep_sp = rp.inspect_rig(bad_spring, check_spring_scale=True)
            self.assertFalse(rep_sp["valid"])
            joined = "\n".join(rep_sp["errors"])
            self.assertIn("cancels head/chest/hip motion", joined)
            self.assertIn("uncompensated bone scale", joined)
            self.assertEqual(rp.main(["validate", str(bad_spring), "--check-spring-scale"]), 1)

            doc["nodes"][0]["scale"] = [1.0, 1.0, 1.0]
            doc["extensions"]["VRMC_springBone"]["springs"][0].pop("center")
            doc["nodes"][1]["name"] = "Hair_Tip"
            good_spring = root / "good_spring.glb"
            good_spring.write_bytes(_pack_glb(doc, bufs[0]))
            self.assertTrue(rp.inspect_rig(good_spring, check_spring_scale=True)["valid"])


if __name__ == "__main__":
    unittest.main()
