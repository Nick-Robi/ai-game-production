from __future__ import annotations

import json
from pathlib import Path
import re
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.modular_garment_worker import DEFAULT_LOD_CLEARANCE_MM, INTERACTION_ZONE_STATES
from scripts.modular_hair_worker import CUT_VARIANTS, SCALP_ZONES, load_neck_seam_contract
from scripts.skeleton_canonical_56 import CANONICAL_56_BONES, CANONICAL_TO_ENGINE, SIBLING_TWIST_8_BONES

RUNTIME_DIR = REPO_ROOT / ".agents" / "skills" / "character-artist" / "resources" / "runtime"
GODOT_PATH = RUNTIME_DIR / "godot_modular_assembler.gd"
UNITY_PATH = RUNTIME_DIR / "UnityModularCharacterAssembler.cs"
UNREAL_PATH = RUNTIME_DIR / "unreal_mutable_spec.json"
WEB_PATH = RUNTIME_DIR / "web_modular_vrm_assembler.ts"

ALL_TEMPLATES = {
    "godot": GODOT_PATH,
    "unity": UNITY_PATH,
    "unreal": UNREAL_PATH,
    "web": WEB_PATH,
}

MAX_LINES = 400
QUADRANTS = ("Q0_head_face", "Q1_torso_body", "Q2_limbs_hands", "Q3_garment_acc")
STENCIL_PASS_NAMES = ("Face", "BrowsLashesIris", "FrontBangs", "HairVolumeAndOutline")
HAT_UNIFORMS = ("u_hat_cavity_inv", "u_hat_cavity_radii", "u_hat_falloff_mm")
ACTIVE_COLOR0_OUTLINE_RE = re.compile(
    r'(?:\boutline_channel|\bOutlineChannel|"channel")\s*[:=]\s*"COLOR_0"',
    re.IGNORECASE,
)


def _strip_quoted_strings(text: str) -> str:
    text = re.sub(r'"""[\s\S]*?"""', '""', text)
    text = re.sub(r"`[\s\S]*?`", '""', text)
    text = re.sub(r'"(?:\\.|[^"\\])*"', '""', text)
    text = re.sub(r"'(?:\\.|[^'\\])*'", "''", text)
    return text


def _assert_balanced_delimiters(tc: unittest.TestCase, text: str, label: str) -> None:
    stripped = _strip_quoted_strings(text)
    pairs = {"(": ")", "[": "]", "{": "}"}
    closing = {v: k for k, v in pairs.items()}
    stack: list[str] = []
    for ch in stripped:
        if ch in pairs:
            stack.append(ch)
        elif ch in closing:
            tc.assertTrue(stack and stack[-1] == closing[ch], f"{label}: unbalanced delimiter {ch!r}")
            stack.pop()
    tc.assertEqual(stack, [], f"{label}: unclosed delimiters {stack!r}")


class RuntimeTemplatesContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.texts: dict[str, str] = {
            engine: path.read_text(encoding="utf-8") for engine, path in ALL_TEMPLATES.items()
        }
        cls.unreal_spec = json.loads(cls.texts["unreal"])

    def test_all_files_exist_and_respect_400_line_ceiling(self) -> None:
        for engine, path in ALL_TEMPLATES.items():
            self.assertTrue(path.is_file(), f"Missing runtime template for {engine}: {path}")
            line_count = len(self.texts[engine].splitlines())
            self.assertGreater(line_count, 50, f"{path.name} unexpectedly short")
            self.assertLessEqual(line_count, MAX_LINES, f"{path.name} has {line_count} lines > {MAX_LINES}")
        self_lines = len(Path(__file__).read_text(encoding="utf-8").splitlines())
        self.assertLessEqual(self_lines, MAX_LINES, f"{Path(__file__).name} has {self_lines} lines > {MAX_LINES}")

    def test_static_syntax_structure_across_all_four_engines(self) -> None:
        gd = self.texts["godot"]
        self.assertIn("class_name ModularCharacterAssembler", gd)
        self.assertIn("extends Node3D", gd)
        self.assertEqual(gd.count('"""') % 2, 0)
        _assert_balanced_delimiters(self, gd, "godot_modular_assembler.gd")
        for fn in (
            "_ready",
            "verify_canonical_skeleton",
            "attach_modular_part",
            "bind_quadrant_texture",
            "bind_texture_array_slice",
            "apply_interaction_states",
            "apply_hat_suppression",
            "register_spring_chain",
            "set_master_lod",
            "reset_dynamics",
        ):
            self.assertRegex(gd, rf"\bfunc\s+{re.escape(fn)}\s*\(")

        cs = self.texts["unity"]
        self.assertIn("namespace Studio.ModularCharacter.Runtime", cs)
        self.assertIn("public sealed class UnityModularCharacterAssembler : MonoBehaviour", cs)
        _assert_balanced_delimiters(self, cs, "UnityModularCharacterAssembler.cs")
        for method in (
            "RebuildCanonicalBoneMap",
            "StageLoadoutAsync",
            "CommitStagedLoadout",
            "BlitAtlasQuadrant",
            "BindTextureArraySlice",
            "ConfigureArchetypeMaterial",
            "ConfigureBangStencilMaterial",
            "ApplyInteractionStates",
            "ApplyHatSuppression",
            "SetMasterLod",
            "RegisterSpringChain",
            "StepFastSpringBone",
            "ResetDynamics",
        ):
            self.assertIn(method, cs)

        ts = self.texts["web"]
        self.assertIn('import * as THREE from "three";', ts)
        self.assertIn('import { VRM, VRMUtils } from "@pixiv/three-vrm";', ts)
        self.assertIn("export class WebModularVrmAssembler", ts)
        _assert_balanced_delimiters(self, ts, "web_modular_vrm_assembler.ts")
        for method in (
            "bindVrm",
            "registerSlot",
            "verifyBoneBudget",
            "subBlitAtlasQuadrant",
            "bindWebGpuTextureArraySlice",
            "configureArchetypeMaterial",
            "applyInteractionStates",
            "applyHatSuppression",
            "setMasterLod",
            "resetDynamics",
        ):
            self.assertIn(method, ts)

    def test_canonical_56_plus_8_skeleton_parity_across_engines(self) -> None:
        for engine, text in self.texts.items():
            self.assertIn("canonical_56_plus_8", text, f"{engine} missing canonical_56_plus_8 profile")
            self.assertIn("_end", text, f"{engine} missing *_end bone leak guard")

        godot_map = CANONICAL_TO_ENGINE["godot"]
        for bone in CANONICAL_56_BONES + SIBLING_TWIST_8_BONES:
            self.assertIn(f'"{godot_map[bone]}"', self.texts["godot"], f"Godot missing bone {godot_map[bone]}")
        self.assertIn("SkeletonProfileHumanoid", self.texts["godot"])
        self.assertIn("Skeleton3D", self.texts["godot"])

        unity_map = CANONICAL_TO_ENGINE["unity"]
        for bone in CANONICAL_56_BONES + SIBLING_TWIST_8_BONES:
            self.assertIn(f'"{unity_map[bone]}"', self.texts["unity"], f"Unity missing bone {unity_map[bone]}")

        ue_skel = self.unreal_spec["skeleton"]
        self.assertEqual(ue_skel["profile"], "canonical_56_plus_8")
        self.assertEqual(ue_skel["base_skeleton"], "SKEL_Mannequin")
        self.assertEqual(ue_skel["core_bone_count"], 56)
        self.assertEqual(ue_skel["twist_bone_count"], 8)
        self.assertEqual(ue_skel["total_bone_count"], 64)
        self.assertEqual(ue_skel["canonical_to_mannequin_map"], CANONICAL_TO_ENGINE["unreal"])

        for bone in CANONICAL_56_BONES + SIBLING_TWIST_8_BONES:
            self.assertIn(f'"{bone}"', self.texts["web"], f"Three.js missing canonical bone {bone}")
        self.assertIn("VRMUtils.combineSkeletons", self.texts["web"])
        self.assertIn("MAX_WEBGL2_UNIFORM_BONES = 64", self.texts["web"])
        self.assertIn("computeBoneTexture", self.texts["web"])

    def test_master_lod_sync_and_progressive_clearance_parity(self) -> None:
        for engine, text in self.texts.items():
            for clearance in DEFAULT_LOD_CLEARANCE_MM.values():
                self.assertIn(str(clearance), text, f"{engine} missing LOD clearance {clearance}")
        ue_lod = self.unreal_spec["lod_sync"]
        self.assertTrue(ue_lod["master_root_sync"])
        self.assertEqual(ue_lod["levels"], ["LOD0", "LOD1", "LOD2", "LOD3"])
        self.assertEqual(ue_lod["progressive_clearance_mm"], DEFAULT_LOD_CLEARANCE_MM)

    def test_dual_tier_texture_binding_and_sub_blit_budgets(self) -> None:
        for engine, text in self.texts.items():
            self.assertIn("4096", text, f"{engine} missing 4096 atlas resolution")
            for quad in QUADRANTS:
                self.assertIn(quad, text, f"{engine} missing UV quadrant {quad}")
            self.assertIn("u_tex_array_slice", text, f"{engine} missing Texture2DArray slice uniform")
        self.assertIn("blit_rect", self.texts["godot"])
        self.assertIn("Texture2DArray", self.texts["godot"])
        self.assertIn("Graphics.CopyTexture", self.texts["unity"])
        self.assertIn("MaxMainThreadSwapMs = 2.0f", self.texts["unity"])
        self.assertIn("MaxGpuSubBlitMs = 0.3f", self.texts["unity"])
        self.assertIn("texSubImage2D", self.texts["web"])
        self.assertIn("DataArrayTexture", self.texts["web"])
        ue_tex = self.unreal_spec["texture_layout"]
        self.assertEqual(ue_tex["atlas_resolution_px"], 4096)
        self.assertLessEqual(ue_tex["max_gpu_sub_blit_ms"], 0.3)
        self.assertTrue(ue_tex["virtual_texture_enabled"])
        self.assertTrue(ue_tex["texture_2d_array"]["enabled"])

    def test_six_interaction_zones_and_body_cull_mask_parity(self) -> None:
        for engine, text in self.texts.items():
            self.assertIn("u_body_cull_mask", text, f"{engine} missing body cull mask uniform")
            for zone, states in INTERACTION_ZONE_STATES.items():
                self.assertIn(zone, text, f"{engine} missing interaction zone {zone}")
                for state in states:
                    self.assertIn(state, text, f"{engine} missing state {state} for zone {zone}")
        ue_mut = self.unreal_spec["mutable_assembly"]
        self.assertEqual(ue_mut["body_cull_operator"], "Clip with UV Mask")
        self.assertEqual(set(ue_mut["interaction_zones"].keys()), set(INTERACTION_ZONE_STATES.keys()))
        for zone, states in INTERACTION_ZONE_STATES.items():
            self.assertEqual(ue_mut["interaction_zones"][zone]["allowed_states"], list(states))

    def test_hat_cavity_sdf_and_cut_variants_parity(self) -> None:
        for engine, text in self.texts.items():
            for uniform in HAT_UNIFORMS:
                self.assertIn(uniform, text, f"{engine} missing hat cavity SDF uniform {uniform}")
            for variant in CUT_VARIANTS:
                self.assertIn(variant, text, f"{engine} missing hair cut variant {variant}")
            for zone in SCALP_ZONES:
                self.assertIn(zone, text, f"{engine} missing scalp zone {zone}")

    def test_texcoord2_octahedral_outline_and_zero_color0_normals(self) -> None:
        for engine, text in self.texts.items():
            self.assertIn("texcoord2_octahedral", text, f"{engine} missing texcoord2_octahedral channel")
            self.assertIsNone(
                ACTIVE_COLOR0_OUTLINE_RE.search(text),
                f"{engine} must never assign COLOR_0 as an active outline channel",
            )
        self.assertIn("oct_decode_ts", self.texts["godot"])
        self.assertIn("next_pass", self.texts["godot"])
        self.assertIn("_OUTLINE_TEXCOORD2_OCTAHEDRAL", self.texts["unity"])
        self.assertIn("oct_decode_ts", self.texts["web"])
        ue_outline = self.unreal_spec["archetypes"]["stylized_anime_vrm"]["outline"]
        self.assertEqual(ue_outline["channel"], "texcoord2_octahedral")
        self.assertEqual(ue_outline["attribute"], "TEXCOORD_2")
        self.assertIn("COLOR_0", ue_outline["forbidden_channels"])

    def test_dual_archetype_stylized_and_realistic_parity(self) -> None:
        for engine, text in self.texts.items():
            self.assertIn("u_face_sdf_map", text, f"{engine} missing 2D Face SDF uniform")
            for pass_name in STENCIL_PASS_NAMES:
                self.assertIn(pass_name, text, f"{engine} missing 4-pass bang stencil stage {pass_name}")
            self.assertIn("0.35", text, f"{engine} missing eye reveal alpha 0.35")

        self.assertIn("mtoon_stylized", self.texts["godot"])
        self.assertIn("opaque_ribbon_tubes", self.texts["godot"])
        self.assertIn("anyhair_3lod_cards", self.texts["godot"])
        self.assertIn("u_hair_a2c_mode", self.texts["godot"])
        self.assertIn("u_hair_dither_taa", self.texts["godot"])

        self.assertIn("VRM10/MToon10", self.texts["unity"])
        self.assertIn("_AlphaToCoverage", self.texts["unity"])
        self.assertIn("_HAIR_ANYHAIR_3LOD_A2C", self.texts["unity"])
        self.assertIn("_HAIR_BLUE_NOISE_DITHER_TAA", self.texts["unity"])

        self.assertIn("MToonMaterial", self.texts["web"])
        self.assertIn("MToonNodeMaterial", self.texts["web"])
        self.assertIn("opaque_ribbon_tubes", self.texts["web"])
        self.assertIn("MeshStandardMaterial", self.texts["web"])
        self.assertIn("anyhair_3lod_cards", self.texts["web"])
        self.assertIn("alphaToCoverage = true", self.texts["web"])
        self.assertIn("u_hair_dither_taa", self.texts["web"])

        ue_stylized = self.unreal_spec["archetypes"]["stylized_anime_vrm"]
        ue_realistic = self.unreal_spec["archetypes"]["realistic_mhr"]
        self.assertEqual(ue_stylized["geometry_mode"], "opaque_ribbon_tubes")
        self.assertTrue(ue_stylized["face_sdf"]["enabled"])
        self.assertEqual(len(ue_stylized["bang_stencil_4pass"]), 4)
        self.assertEqual(ue_realistic["geometry_mode"], "anyhair_3lod_cards")
        self.assertTrue(ue_realistic["substrate_pbr"])
        self.assertTrue(ue_realistic["gtao_enabled"])
        self.assertTrue(ue_realistic["capsule_contact_shadows"])
        self.assertEqual(ue_realistic["anyhair_hair_pipeline"]["anyhair_lod_cards"], 3)
        self.assertTrue(ue_realistic["anyhair_hair_pipeline"]["msaa_alpha_to_coverage"])
        self.assertTrue(ue_realistic["anyhair_hair_pipeline"]["blue_noise_dither_taa"])

    def test_neck_seam_v1_contract_parity(self) -> None:
        neck_contract = load_neck_seam_contract()
        tol = neck_contract["tolerances"]
        ue_neck = self.unreal_spec["neck_seam_v1"]
        self.assertEqual(ue_neck["contract_id"], "neck_seam_v1")
        self.assertEqual(ue_neck["weld_rules_5pt"]["max_position_delta_m"], tol["max_position_delta_m"])
        self.assertEqual(ue_neck["weld_rules_5pt"]["min_normal_dot"], tol["min_normal_dot"])
        self.assertEqual(ue_neck["weld_rules_5pt"]["max_weight_linf_delta"], tol["max_weight_linf_delta"])
        self.assertEqual(ue_neck["weld_rules_5pt"]["min_uv_dilation_px"], tol["min_uv_dilation_px"])
        self.assertEqual(
            ue_neck["weld_rules_5pt"]["max_grazing_luminance_delta_pct"],
            tol["max_grazing_luminance_delta_pct"],
        )
        self.assertEqual(ue_neck["archetype_ring_vertices"]["stylized_anime_vrm"], 24)
        self.assertEqual(ue_neck["archetype_ring_vertices"]["realistic_mhr"], 32)
        for engine, text in self.texts.items():
            self.assertIn("neck_seam_v1", text, f"{engine} missing neck_seam_v1 contract id")

    def test_spring_bone_pool_caps_and_reset_dynamics(self) -> None:
        self.assertIn("SpringBoneSimulator3D", self.texts["godot"])
        self.assertIn("LOD_SPRING_BUDGET: Array[int] = [16, 6, 0, 0]", self.texts["godot"])
        self.assertIn("func reset_dynamics()", self.texts["godot"])

        self.assertIn("StepFastSpringBone", self.texts["unity"])
        self.assertIn("FixedSpringSubstepSec = 1.0f / 60.0f", self.texts["unity"])
        self.assertIn("LodSpringBudget = { 16, 6, 0, 0 }", self.texts["unity"])
        self.assertIn("public void ResetDynamics()", self.texts["unity"])

        ue_dyn = self.unreal_spec["dynamics"]
        self.assertEqual(ue_dyn["kawaii_physics"]["max_chains_lod0"], 16)
        self.assertEqual(ue_dyn["kawaii_physics"]["max_chains_lod1"], 6)
        self.assertEqual(ue_dyn["kawaii_physics"]["max_chains_lod2"], 0)
        self.assertEqual(ue_dyn["kawaii_physics"]["max_chains_lod3"], 0)
        self.assertEqual(ue_dyn["kawaii_physics"]["reset_method"], "ResetDynamics")
        self.assertTrue(ue_dyn["chaos_ml_cloth"]["enabled"])

        self.assertIn("LOD_SPRING_BUDGET = [16, 6, 0, 0]", self.texts["web"])
        self.assertIn("springBoneManager", self.texts["web"])
        self.assertIn("resetDynamics()", self.texts["web"])

    def test_honest_static_verification_scope_without_fake_runtime_claims(self) -> None:
        self.assertEqual(self.unreal_spec["verification_scope"], "static_contract_only")
        self.assertFalse(self.unreal_spec["runtime_execution_claimed"])
        for engine, text in self.texts.items():
            self.assertNotIn("engine_qa_pipeline", text, f"{engine} must not fabricate engine_qa_pipeline claims")


if __name__ == "__main__":
    unittest.main()
