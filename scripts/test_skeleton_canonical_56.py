from __future__ import annotations

import json
import math
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.character_retopo_pipeline import resolve_blender_binary
from scripts.character_studio.canonical_base_fixture import ARCHETYPES, TWIST_BONE_NAMES, build_bone_specs
from scripts.character_studio.canonical_rig_preset import (
    ARCHETYPE_PROPORTIONS,
    MODULAR_ROM_BLENDSHAPES_12,
    MODULAR_ROM_POSES_12,
    apply_rom_pose,
    build_canonical_bone_layout,
    reset_pose,
)
from scripts.skeleton_canonical_56 import (
    BONE_PARENT_MAP,
    BONE_USE_CONNECT_MAP,
    CANONICAL_56_BONES,
    CANONICAL_64_BONES,
    CANONICAL_64_SET,
    ENGINE_STANDARDS,
    EXTERNAL_ENGINE_STANDARDS,
    HUMANOIT_CAD_28_CANONICAL,
    HUMANOIT_CAD_28_MHR,
    SIBLING_TWIST_8_BONES,
    VRM1_ANIME_54_BONES,
    VRM1_HUMANOID_55_BONES,
    classify_spring_bones,
    get_humanoit_cad_28_mapping,
    get_profile_bones,
    remap_bone_name,
    validate_bijective_mapping,
)

EXPECTED_ROM_POSES_12: tuple[str, ...] = (
    "neutral_a",
    "squat_120",
    "high_kick_110",
    "overhead_reach_150",
    "torso_twist_75",
    "forearm_pronation_90",
    "fist_clench",
    "seated_idle",
    "neck_yaw_45",
    "neck_pitch_35",
    "shoulder_shrug_cross",
    "arkit_extreme_smile_blink_jaw",
)


class SkeletonCanonical56Tests(unittest.TestCase):
    def test_counts_hierarchy_and_wave1c_parity(self) -> None:
        self.assertEqual(len(CANONICAL_56_BONES), 56)
        self.assertEqual(len(SIBLING_TWIST_8_BONES), 8)
        self.assertEqual(len(CANONICAL_64_BONES), 64)
        self.assertEqual(len(CANONICAL_64_SET), 64)
        self.assertTrue(set(CANONICAL_56_BONES).isdisjoint(SIBLING_TWIST_8_BONES))
        self.assertEqual(SIBLING_TWIST_8_BONES, TWIST_BONE_NAMES)

        self.assertEqual(set(BONE_PARENT_MAP.keys()), CANONICAL_64_SET)
        roots = [b for b, p in BONE_PARENT_MAP.items() if p is None]
        self.assertEqual(roots, ["root"])
        for bone in CANONICAL_64_BONES:
            seen: set[str] = set()
            cur: str | None = bone
            while cur is not None:
                self.assertNotIn(cur, seen)
                seen.add(cur)
                cur = BONE_PARENT_MAP[cur]

        fixture_bones = build_bone_specs(ARCHETYPES["stylized_anime_vrm"])
        fixture_map = {b["name"]: b for b in fixture_bones}
        self.assertEqual(set(fixture_map.keys()), CANONICAL_64_SET)
        for bone in CANONICAL_64_BONES:
            self.assertEqual(BONE_PARENT_MAP[bone], fixture_map[bone]["parent"])
            self.assertEqual(BONE_USE_CONNECT_MAP[bone], fixture_map[bone]["use_connect"])

    def test_use_connect_false_on_twists_limbs_face_hips_fingers(self) -> None:
        self.assertEqual(set(BONE_USE_CONNECT_MAP.keys()), CANONICAL_64_SET)
        for bone in SIBLING_TWIST_8_BONES:
            self.assertFalse(BONE_USE_CONNECT_MAP[bone], bone)
        must_disconnect = (
            "root", "hips", "jaw", "leftEye", "rightEye",
            "leftShoulder", "rightShoulder", "leftUpperArm", "rightUpperArm",
            "leftUpperLeg", "rightUpperLeg",
            "leftThumbMetacarpal", "leftIndexProximal", "rightLittleDistal",
        )
        for bone in must_disconnect:
            self.assertFalse(BONE_USE_CONNECT_MAP[bone], bone)
        for bone in ("spine", "chest", "upperChest", "neck", "head"):
            self.assertTrue(BONE_USE_CONNECT_MAP[bone], bone)

    def test_bijective_round_trip_across_all_six_standards(self) -> None:
        report = validate_bijective_mapping()
        self.assertTrue(report["valid"], report)
        self.assertEqual(report["bone_count"], 64)
        self.assertEqual(set(EXTERNAL_ENGINE_STANDARDS), {"vrm1", "godot", "unity", "unreal", "three_vrm", "mhr"})

        for eng in EXTERNAL_ENGINE_STANDARDS:
            seen_targets: set[str] = set()
            for bone in CANONICAL_64_BONES:
                mapped = remap_bone_name(bone, "canonical", eng)
                seen_targets.add(mapped)
                self.assertEqual(remap_bone_name(mapped, eng, "canonical"), bone)
            self.assertEqual(len(seen_targets), 64)

        chain = ("canonical", "vrm1", "godot", "unity", "unreal", "three_vrm", "mhr", "canonical")
        for bone in CANONICAL_64_BONES:
            cur = bone
            for src, dst in zip(chain, chain[1:]):
                cur = remap_bone_name(cur, src, dst)
            self.assertEqual(cur, bone)

        self.assertEqual(remap_bone_name("leftThumbMetacarpal", "canonical", "unity"), "LeftThumbProximal")
        self.assertEqual(remap_bone_name("leftThumbProximal", "canonical", "unity"), "LeftThumbIntermediate")
        self.assertEqual(remap_bone_name("LeftThumbProximal", "unity", "godot"), "LeftThumbMetacarpal")
        self.assertEqual(remap_bone_name("hips", "canonical", "unreal"), "pelvis")
        self.assertEqual(remap_bone_name("leftUpperArmTwist", "canonical", "unreal"), "upperarm_twist_01_l")
        self.assertEqual(remap_bone_name("rightToes", "canonical", "unreal"), "ball_r")
        self.assertEqual(remap_bone_name("leftHand", "canonical", "three_vrm"), "Normalized_leftHand")
        self.assertEqual(remap_bone_name("root", "canonical", "mhr"), "body_world")
        self.assertEqual(remap_bone_name("hips", "canonical", "mhr"), "root")
        self.assertEqual(remap_bone_name("leftLowerLegTwist", "canonical", "mhr"), "l_lowleg_twist")
        self.assertEqual(remap_bone_name("upperArmTwist_L", "canonical", "unreal"), "upperarm_twist_01_l")

        with self.assertRaises(ValueError):
            remap_bone_name("hips", "unknown_engine", "godot")
        with self.assertRaises(KeyError):
            remap_bone_name("nonexistent_bone", "canonical", "unity")

    def test_vrm1_anime_54_and_humanoit_cad_28_profiles(self) -> None:
        self.assertEqual(len(VRM1_HUMANOID_55_BONES), 55)
        self.assertNotIn("root", VRM1_HUMANOID_55_BONES)
        self.assertEqual(len(VRM1_ANIME_54_BONES), 54)
        self.assertNotIn("jaw", VRM1_ANIME_54_BONES)
        self.assertEqual(len(get_profile_bones("vrm1", "vrm1_anime_54")), 54)
        with self.assertRaises(KeyError):
            remap_bone_name("jaw", "canonical", "vrm1", profile="vrm1_anime_54")
        self.assertEqual(remap_bone_name("head", "canonical", "vrm1", profile="vrm1_anime_54"), "head")

        self.assertEqual(len(HUMANOIT_CAD_28_CANONICAL), 28)
        self.assertEqual(len(HUMANOIT_CAD_28_MHR), 28)
        self.assertEqual(len(set(HUMANOIT_CAD_28_MHR)), 28)
        cad_map = get_humanoit_cad_28_mapping()
        self.assertEqual(len(cad_map), 28)
        for can_bone, mhr_bone in cad_map.items():
            self.assertEqual(remap_bone_name(mhr_bone, "mhr", "canonical", profile="humanoit_cad_28"), can_bone)
        with self.assertRaises(KeyError):
            remap_bone_name("leftIndexProximal", "canonical", "mhr", profile="humanoit_cad_28")

    def test_classify_spring_bones_caps_tip_and_end_leaks(self) -> None:
        valid_bones = list(CANONICAL_64_BONES) + [
            "Hair_Back_01", "Hair_Back_02", "Hair_Back_Tip",
            "Skirt_F_01", "Skirt_F_02", "Skirt_F_03", "Skirt_F_Tip",
        ]
        ok = classify_spring_bones(valid_bones)
        self.assertTrue(ok["valid"], ok)
        self.assertEqual(ok["chain_count"], 2)
        self.assertEqual(ok["dynamic_joint_count"], 7)
        self.assertEqual(ok["end_leaks"], [])
        self.assertEqual(ok["missing_tip_chains"], [])

        leaked = classify_spring_bones(valid_bones + ["Hair_Back_end"])
        self.assertFalse(leaked["valid"])
        self.assertEqual(leaked["end_leaks"], ["Hair_Back_end"])

        no_tip = classify_spring_bones(["Hair_Side_01", "Hair_Side_02"])
        self.assertFalse(no_tip["valid"])
        self.assertEqual(no_tip["missing_tip_chains"], ["Hair_Side"])

        too_many_chains: list[str] = []
        for idx in range(17):
            too_many_chains.extend([f"Strand{idx:02d}_01", f"Strand{idx:02d}_Tip"])
        over_chains = classify_spring_bones(too_many_chains)
        self.assertFalse(over_chains["valid"])
        self.assertEqual(over_chains["chain_count"], 17)

        too_many_joints: list[str] = []
        for idx in range(13):
            too_many_joints.extend([f"Ribbon{idx:02d}_01", f"Ribbon{idx:02d}_02", f"Ribbon{idx:02d}_03", f"Ribbon{idx:02d}_04", f"Ribbon{idx:02d}_Tip"])
        over_joints = classify_spring_bones(too_many_joints)
        self.assertFalse(over_joints["valid"])
        self.assertEqual(over_joints["dynamic_joint_count"], 65)

        pmap = {"Cape_01": "upperChest", "Cape_02": "Cape_01", "Cape_Tip": "Cape_02"}
        with_parents = classify_spring_bones(["upperChest", "Cape_01", "Cape_02", "Cape_Tip"], parent_map=pmap)
        self.assertTrue(with_parents["valid"], with_parents)
        self.assertEqual(with_parents["chains"][0]["bones"], ["Cape_01", "Cape_02", "Cape_Tip"])


class CanonicalRigPresetTests(unittest.TestCase):
    def test_bpy_free_import_and_both_archetypes(self) -> None:
        self.assertNotIn("bpy", sys.modules)
        self.assertEqual(set(ARCHETYPE_PROPORTIONS.keys()), {"stylized_anime_vrm", "realistic_mhr"})
        anime = build_canonical_bone_layout("stylized_anime_vrm")
        real = build_canonical_bone_layout("realistic_mhr")
        self.assertEqual(len(anime), 64)
        self.assertEqual(len(real), 64)
        anime_by_name = {b["name"]: b for b in anime}
        real_by_name = {b["name"]: b for b in real}
        self.assertGreater(real_by_name["head"]["tail"][2], anime_by_name["head"]["tail"][2])
        for b in anime:
            self.assertEqual(b["use_connect"], BONE_USE_CONNECT_MAP[b["name"]])
            self.assertTrue(b["use_deform"])

        overridden = build_canonical_bone_layout("stylized_anime_vrm", {"head": (0.0, 0.0, 1.50)})
        over_head = next(b for b in overridden if b["name"] == "head")
        self.assertEqual(over_head["head"], [0.0, 0.0, 1.5])
        with self.assertRaises(ValueError):
            build_canonical_bone_layout("unknown_archetype")
        with self.assertRaises(KeyError):
            build_canonical_bone_layout("stylized_anime_vrm", {"not_a_bone": (0.0, 0.0, 1.0)})

    def test_twelve_rom_poses_and_apply_reset_helpers(self) -> None:
        self.assertEqual(tuple(MODULAR_ROM_POSES_12.keys()), EXPECTED_ROM_POSES_12)
        self.assertEqual(len(MODULAR_ROM_POSES_12), 12)
        for pose_name, pose_bones in MODULAR_ROM_POSES_12.items():
            for bname, euler in pose_bones.items():
                self.assertIn(bname, CANONICAL_64_SET, f"{pose_name}: invalid bone {bname}")
                self.assertEqual(len(euler), 3, f"{pose_name}.{bname}")
                self.assertTrue(all(math.isfinite(v) for v in euler), f"{pose_name}.{bname}")

        self.assertEqual(MODULAR_ROM_POSES_12["neutral_a"], {})
        self.assertGreaterEqual(len(MODULAR_ROM_POSES_12["fist_clench"]), 30)
        self.assertIn("leftLowerArmTwist", MODULAR_ROM_POSES_12["forearm_pronation_90"])
        self.assertIn("jaw", MODULAR_ROM_POSES_12["arkit_extreme_smile_blink_jaw"])
        self.assertIn("jawOpen", MODULAR_ROM_BLENDSHAPES_12["arkit_extreme_smile_blink_jaw"])

        fake_arm = SimpleNamespace(
            pose=SimpleNamespace(
                bones=[SimpleNamespace(name=b, rotation_mode="QUATERNION", rotation_euler=(0.0, 0.0, 0.0)) for b in CANONICAL_64_BONES]
            )
        )
        key_blocks = {
            k: SimpleNamespace(value=0.0)
            for k in ("Basis", "eyeBlinkLeft", "eyeBlinkRight", "jawOpen", "mouthSmileLeft", "mouthSmileRight")
        }
        fake_mesh = SimpleNamespace(data=SimpleNamespace(shape_keys=SimpleNamespace(key_blocks=key_blocks)))

        res = apply_rom_pose(fake_arm, "arkit_extreme_smile_blink_jaw", mesh_obj=fake_mesh)
        self.assertEqual(res["missing_bones"], [])
        self.assertEqual(key_blocks["jawOpen"].value, 1.0)
        jaw_bone = next(b for b in fake_arm.pose.bones if b.name == "jaw")
        self.assertGreater(jaw_bone.rotation_euler[0], 0.4)

        reset_pose(fake_arm, mesh_obj=fake_mesh)
        self.assertEqual(jaw_bone.rotation_euler, (0.0, 0.0, 0.0))
        self.assertEqual(key_blocks["jawOpen"].value, 0.0)

        with self.assertRaises(KeyError):
            apply_rom_pose(fake_arm, "nonexistent_pose")

    @unittest.skipUnless(resolve_blender_binary(), "Blender not found")
    def test_blender_armature_preserves_shape_keys_and_vertex_groups(self) -> None:
        blender_bin = resolve_blender_binary()
        assert blender_bin is not None
        repo_root = str(Path(__file__).resolve().parents[1])
        code = "\n".join([
            "import bpy, json, sys",
            f"sys.path.insert(0, {repo_root!r})",
            "from scripts.character_studio.canonical_rig_preset import build_canonical_armature_in_blender, apply_rom_pose, reset_pose",
            "from scripts.skeleton_canonical_56 import SIBLING_TWIST_8_BONES",
            "bpy.ops.wm.read_factory_settings(use_empty=True)",
            "bpy.ops.mesh.primitive_cube_add()",
            "mesh_obj = bpy.context.active_object",
            "mesh_obj.shape_key_add(name='Basis', from_mix=False)",
            "mesh_obj.shape_key_add(name='jawOpen', from_mix=False)",
            "vg = mesh_obj.vertex_groups.new(name='hips')",
            "vg.add([0, 1], 0.75, 'REPLACE')",
            "arm = build_canonical_armature_in_blender('TestCanon56', 'realistic_mhr', target_mesh=mesh_obj)",
            "deform = [b for b in arm.data.bones if b.use_deform]",
            "twist_conn = {b: arm.data.bones[b].use_connect for b in SIBLING_TWIST_8_BONES}",
            "applied = apply_rom_pose(arm, 'arkit_extreme_smile_blink_jaw', mesh_obj=mesh_obj)",
            "jaw_val = mesh_obj.data.shape_keys.key_blocks['jawOpen'].value",
            "reset_pose(arm, mesh_obj=mesh_obj)",
            "jaw_after = mesh_obj.data.shape_keys.key_blocks['jawOpen'].value",
            "out = {'deform': len(deform), 'twist_conn': twist_conn, 'shape_keys': list(mesh_obj.data.shape_keys.key_blocks.keys()), 'hips_w0': mesh_obj.vertex_groups['hips'].weight(0), 'missing': applied['missing_bones'], 'jaw_val': jaw_val, 'jaw_after': jaw_after}",
            "print('PRESET_PROBE:' + json.dumps(out))",
        ])
        proc = subprocess.run(
            [str(blender_bin), "--background", "--factory-startup", "--python-exit-code", "1", "--python-expr", code],
            capture_output=True, text=True, check=False, timeout=120,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        line = next(ln for ln in proc.stdout.splitlines() if ln.startswith("PRESET_PROBE:"))
        data = json.loads(line.split("PRESET_PROBE:", 1)[1])
        self.assertEqual(data["deform"], 64)
        self.assertTrue(all(v is False for v in data["twist_conn"].values()))
        self.assertEqual(data["shape_keys"], ["Basis", "jawOpen"])
        self.assertAlmostEqual(data["hips_w0"], 0.75, places=5)
        self.assertEqual(data["missing"], [])
        self.assertAlmostEqual(data["jaw_val"], 1.0, places=5)
        self.assertAlmostEqual(data["jaw_after"], 0.0, places=5)


if __name__ == "__main__":
    unittest.main()
