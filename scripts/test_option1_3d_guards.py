import json
import tempfile
import unittest
from pathlib import Path

from scripts import asset_pipeline as ap
from scripts import grading_rubric as gr
from scripts import option1_3d_guards as o1
from scripts import rig_pipeline as rp
from scripts import visual_pipeline as vp
from scripts.test_grading_rubric import GOLDEN_QA_SCENARIOS
from scripts.test_rig_pipeline import _build_rigged_glb, _pack_glb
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
        kimodo_ok = vp.check_visual_model("kimodo-soma", local_vram_gb=16)
        self.assertTrue(kimodo_ok.allowed)
        self.assertEqual(kimodo_ok.min_vram_gb, 3)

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
        ):
            res = vp.check_visual_model(blocked_id)
            self.assertFalse(res.allowed, blocked_id)

        hy_blocked = vp.check_visual_model("hy-motion-1.0")
        self.assertIn("EU", hy_blocked.reason)
        self.assertIn("24 GB VRAM", hy_blocked.reason)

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

    def test_gltf_webp_and_meshopt_engine_guards(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            glb_path = Path(tmp) / "hero.glb"
            glb_path.write_bytes(_build_rigged_glb())
            doc, bufs = rp.load_gltf_container(glb_path)
            doc["extensionsUsed"] = ["EXT_texture_webp"]
            webp_glb = Path(tmp) / "hero_webp.glb"
            webp_glb.write_bytes(_pack_glb(doc, bufs[0]))
            for eng in ("godot", "unity", "unreal"):
                rep = rp.inspect_rig(webp_glb, engine=eng)
                self.assertFalse(rep["valid"], eng)
                self.assertIn("EXT_texture_webp", "\n".join(rep["errors"]))
            rep_web = rp.inspect_rig(webp_glb, engine="web")
            self.assertTrue(rep_web["valid"], rep_web["errors"])
            self.assertTrue(any("EXT_texture_webp" in w for w in rep_web["warnings"]))


if __name__ == "__main__":
    unittest.main()
