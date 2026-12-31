import json
import tempfile
import unittest
from pathlib import Path

from scripts import asset_pipeline as ap
from scripts import grading_rubric as gr
from scripts import option1_3d_guards as o1
from scripts import visual_pipeline as vp
from scripts.test_grading_rubric import GOLDEN_QA_SCENARIOS
from scripts.test_visual_pipeline import _write_png

REPO_ROOT = Path(__file__).resolve().parents[1]


class Option1GuardsAndStage0Tests(unittest.TestCase):
    def test_option1_and_option3_model_gates(self) -> None:
        for allowed_id in (
            "pixal3d-cpp",
            "pixal3d",
            "trellis.2",
            "sam-2",
            "flux.2-klein-4b",
            "qwen-image-edit-2511",
            "ic-light-v1",
            "mv-adapter",
            "kimodo-soma",
            "audio2face-3d",
            "gemini-nano-banana-2.1",
            "nano-banana-pro",
            "hi3d-v3.0",
            "meshy-7.5",
            "meshy-7.1",
            "hy-3d-3.6",
        ):
            self.assertTrue(vp.check_visual_model(allowed_id).allowed, allowed_id)

        self.assertTrue(vp.check_visual_model("skintokens", local_vram_gb=16).allowed)
        self.assertFalse(vp.check_visual_model("skintokens", local_vram_gb=12).allowed)
        for blocked_id in (
            "FLUX.2 [klein] 9B",
            "FLUX.2 [dev]",
            "Qwen-Image-2.1",
            "IC-Light-v2",
            "nvdiffrast",
            "PartField",
            "PartUV",
            "kimodo-smplx",
            "ultrashape-1.0",
            "zero123++",
            "meshy-6",
            "HY-Motion 1.0",
            "Kiln",
            "LATO.2",
            "LATO-2",
            "SQuadGen",
            "MeshFlow",
        ):
            res = vp.check_visual_model(blocked_id)
            self.assertFalse(res.allowed, blocked_id)

        self.assertIn("2611.37349", vp.check_visual_model("Kiln").reason)
        self.assertIn(".pt", vp.check_visual_model("LATO.2").reason)
        self.assertIn(".pth", vp.check_visual_model("SQuadGen").reason)
        self.assertIn(".pth", vp.check_visual_model("MeshFlow").reason)

    def test_extended_3d_tooling_allow_and_block_gates(self) -> None:
        manifest = json.loads((REPO_ROOT / "tools/3d-pipeline/manifest.json").read_text(encoding="utf-8"))
        external_ids = [r["id"] for r in manifest["repositories"] if r.get("clone_mode") != "git_submodule"]
        for allowed_id in (
            *external_ids,
            "brush-3dgs",
            "armortools",
            "armory",
        ):
            res = vp.check_visual_model(allowed_id)
            self.assertTrue(res.allowed, f"{allowed_id}: {res.reason}")
            self.assertFalse(ap.is_blocked_ai_generator(allowed_id), f"Did not expect asset_pipeline to block {allowed_id}")

        self.assertFalse(vp.check_visual_model("partcrafter", weight_file="model.ckpt").allowed)

        blocked_probes = (
            "ml-sharp",
            "ml_sharp",
            "apple-sharp",
            "sharp-3d",
            "sam-3d-body",
            "sam_3d_body",
            "sam3d-body",
            "partcrafter-bria-rmbg",
            "partcrafter --rmbg",
            "partcrafter --num_parts 4 --rmbg",
            "--rmbg",
            "rmbg1.4",
            "rmbg_v1.4",
            "rmbg-2.0",
            "briaai/RMBG-2.0",
            "partcrafter --part_suggest",
            "partcrafter --style_transfer",
            "inference_partcrafter.py",
            "scripts/inference_partcrafter.py",
            "briarmbg.py",
            "rmbg-1.4",
            "bria-rmbg-1.4",
            "briaai/RMBG-1.4",
            "partcrafter-scene",
        )
        for blocked_id in blocked_probes:
            res = vp.check_visual_model(blocked_id)
            self.assertFalse(res.allowed, blocked_id)
            self.assertEqual(res.runtime, "blocked", f"Expected {blocked_id} runtime=blocked, got {res.runtime}")
            self.assertEqual(res.license, "NON_COMMERCIAL_BLOCKED", f"Expected {blocked_id} blocked, got {res.license}")
            self.assertTrue(ap.is_blocked_ai_generator(blocked_id), f"Expected asset_pipeline to block {blocked_id}")

    def test_occt_freecad_and_colmap_wildcard_guards_enforce_in_game(self) -> None:
        from scripts import release_compliance_pipeline as rcp

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tools/3d-pipeline").mkdir(parents=True)
            (root / "tools/3d-pipeline/manifest.json").write_text(
                (REPO_ROOT / "tools/3d-pipeline/manifest.json").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            (root / "game/bin").mkdir(parents=True)
            samples = ("OCP.cp312-win_amd64.pyd", "OCP.cpython-312-x86_64-linux-gnu.so", "TKernel.dll", "libTKernel.so.7.8", "FreeCADCmd.exe", "colmap.exe", "libcolmap_scene.so")
            for name in samples:
                (root / "game/bin" / name).write_bytes(b"bin")
            res = rcp.audit_third_party_compliance(root, target="pc", public_share=True)
            self.assertFalse(res["valid"])
            joined = "\n".join(res["errors"])
            for name in samples:
                self.assertIn(name, joined)

        self.assertIn("Research Purposes", vp.check_visual_model("ml-sharp").reason)
        self.assertIn("model.ckpt", vp.check_visual_model("sam-3d-body").reason)
        self.assertIn("BiRefNet", vp.check_visual_model("partcrafter-bria-rmbg").reason)
        self.assertIn("3D-FRONT", vp.check_visual_model("partcrafter-scene").reason)

    def test_expanded_3d_redlist_pickle_patent_and_license_traps(self) -> None:
        traps = (
            ("hunyuan3d-2.1-paint", ".bin"),
            ("paintpbr-v2-1", ".ckpt"),
            ("hunyuan3d-2-paint", ".bin"),
            ("econ", "SMPL"),
            ("gaussian-haircut", "GaussianHaircut"),
            ("deca", "FLAME"),
            ("hamer", "MANO"),
            ("wham", "SMPL"),
            ("unirig-ckpt", ".safetensors"),
            ("skintokens-ckpt", ".safetensors"),
            ("keemap", "GPL"),
            ("human-in-motion", "All Rights Reserved"),
            ("z-anatomy", "CC-BY-SA"),
            ("ecorche", "CC-BY-SA"),
            ("mobl-arms", "non-commercial"),
            ("symplect3d-cloth", "US11270041B2"),
            ("any-hair-webgpu-xpbd", "US11270041B2"),
            ("effekseer-unity", "TBDR"),
            ("garmentcode-cairo", "LGPL-3.0"),
            ("garmentcode-smpl", "SMPL"),
        )
        for model_id, expected_hint in traps:
            res = vp.check_visual_model(model_id)
            self.assertFalse(res.allowed, model_id)
            self.assertIn(expected_hint, res.reason, f"{model_id}: {res.reason}")
            self.assertTrue(ap.is_blocked_ai_generator(model_id), model_id)
        self.assertTrue(vp.check_visual_model("skintokens", local_vram_gb=16).allowed)

    def test_audit_reference_and_stage0_comfy_preset(self) -> None:
        wf_s0 = vp.emit_comfy_workflow("stage0_canonical", prompt="A-pose knight", seed=11)
        self.assertEqual(wf_s0["generator_model"], "FLUX.2-klein-4B")
        self.assertEqual(wf_s0["model_license"], "Apache-2.0")
        self.assertEqual(wf_s0["nodes"]["2"]["class_type"], "CLIPLoader")
        self.assertEqual(wf_s0["nodes"]["10"]["class_type"], "BiRefNetMatting")

        self.assertEqual(
            vp.extract_grading_defect_flags(
                {
                    "format": "reference_image",
                    "valid": False,
                    "errors": ["Foreground harsh shadow/black-crush violation"],
                    "metrics": {"fg_crushed_pct": 9.5},
                }
            ),
            ["baked_lighting_in_albedo"],
        )

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            clean_rgba = [
                [(100 + (x % 40), 120 + (y % 40), 140, 255) if (12 <= x <= 51 and 12 <= y <= 51) else (0, 0, 0, 0) for x in range(64)]
                for y in range(64)
            ]
            ref_ok = root / "ref_ok.png"
            _write_png(ref_ok, 64, 64, clean_rgba)
            rep_ok = vp.audit_reference(ref_ok, generator="pixal3d-sv", min_res=64)
            self.assertTrue(rep_ok["valid"], rep_ok["errors"])
            self.assertEqual(rep_ok["metrics"]["edge_touch_pixels"], 0)
            self.assertEqual(rep_ok["metrics"]["fg_clipped_pct"], 0.0)

            white_bg_ok = [
                [(110 + (x % 40), 120 + (y % 40), 130, 255) if (12 <= x <= 51 and 12 <= y <= 51) else (255, 255, 255, 255) for x in range(64)]
                for y in range(64)
            ]
            ref_white = root / "ref_white.png"
            _write_png(ref_white, 64, 64, white_bg_ok, rgb_only=True)
            rep_white = vp.audit_reference(ref_white, generator="trellis2", min_res=64)
            self.assertTrue(rep_white["valid"], rep_white["errors"])
            self.assertEqual(rep_white["metrics"]["fg_clipped_pct"], 0.0)

            rep_needs_alpha = vp.audit_reference(ref_white, generator="pixal3d-mv", min_res=64)
            self.assertFalse(rep_needs_alpha["valid"])
            self.assertIn("pre-matted RGBA", "\n".join(rep_needs_alpha["errors"]))

            cropped = [
                [(10, 10, 10, 255) if (0 <= x <= 55 and 0 <= y <= 55) else (255, 255, 255, 255) for x in range(64)]
                for y in range(64)
            ]
            ref_bad = root / "ref_bad.png"
            _write_png(ref_bad, 64, 64, cropped, rgb_only=True)
            rep_bad = vp.audit_reference(ref_bad, generator="hi3d", min_res=64)
            self.assertFalse(rep_bad["valid"])
            joined = "\n".join(rep_bad["errors"])
            self.assertIn("edge pixels", joined)
            self.assertIn("black-crush", joined)
            self.assertEqual(vp.main(["audit-reference", str(ref_ok), "--generator", "pixal3d-sv", "--min-res", "64"]), 0)
            self.assertEqual(vp.main(["audit-reference", str(ref_bad), "--generator", "hi3d", "--min-res", "64", "--emit-grading-flags"]), 1)

    def test_load_all_mcp_servers_live_and_fault_handling(self) -> None:
        servers, errs = o1.load_all_mcp_servers(REPO_ROOT)
        self.assertEqual(errs, [])
        self.assertIn("rust_blender", servers)
        self.assertFalse(servers["rust_blender"]["opt_in_disabled"])
        self.assertIn("meshy", servers)
        self.assertTrue(servers["meshy"]["opt_in_disabled"])
        self.assertIn("hi3d", servers)
        self.assertTrue(servers["hi3d"]["opt_in_disabled"])

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".gemini").mkdir()
            (root / ".gemini/settings.json").write_text("{bad json", encoding="utf-8")
            _, bad_errs = o1.load_all_mcp_servers(root)
            self.assertEqual(len(bad_errs), 1)
            self.assertEqual(bad_errs[0][0], ".gemini/settings.json")

    def test_prop_environment_grading_and_dinov3_and_shards(self) -> None:
        self.assertIn("3d_prop_environment", gr.VALID_DOMAINS)
        self.assertIn("3d_prop_environment", gr.BLENDER_QA_DOMAINS)
        prop_qa = gr.audit_blender_qa_json(GOLDEN_QA_SCENARIOS["S1_clean"], domain="3d_prop_environment")
        self.assertEqual(prop_qa["action"], "ACCEPT")

        adv, reason = o1.check_dinov3_weapon_advisory("pixal3d-cpp", vp.canonical_model_id)
        self.assertIsNotNone(adv)
        self.assertIn("DINOv3 §1(b)(v)", adv or "")
        self.assertIn("pixal3d-cpp", reason or "")

        flag = ap.build_director_legal_flag(
            {
                "asset_id": "hero_prop",
                "title": "Hero Prop",
                "spdx_license": "LicenseRef-Studio-AI-Generated",
                "ai_generated": True,
                "generator_model": "pixal3d-cpp",
            }
        )
        self.assertTrue(any("DINOv3 §1(b)(v)" in item for item in flag["must_agree_or_abide_by"]))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shard = root / "game/assets/provenance/ai_pipeline_artist/crate.provenance.json"
            shard.parent.mkdir(parents=True)
            shard.write_text(
                json.dumps(
                    {
                        "records": [
                            {
                                "asset_id": "crate_01",
                                "path": "game/assets/models/crate.glb",
                                "generator_model": "pixal3d-cpp",
                                "c2pa_signed": False,
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            brief = ap.generate_director_legal_brief(root)
            self.assertEqual(brief["total_assets"], 1)


if __name__ == "__main__":
    unittest.main()
