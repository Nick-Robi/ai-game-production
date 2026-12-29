import io
import json
import os
import struct
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts import asset_pipeline as ap
from scripts import hunyuan3d_pipeline as hy
from scripts import visual_pipeline as vp


def _build_minimal_glb() -> bytes:
    verts = struct.pack("<9f", 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0, 0.0)
    doc = {
        "asset": {"version": "2.0"},
        "scenes": [{"nodes": [0]}],
        "nodes": [{"name": "AnimeProp", "mesh": 0}],
        "meshes": [{"name": "AnimePropMesh", "primitives": [{"attributes": {"POSITION": 0}}]}],
        "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(verts)}],
        "accessors": [
            {
                "bufferView": 0,
                "componentType": 5126,
                "count": 3,
                "type": "VEC3",
                "min": [0.0, 0.0, 0.0],
                "max": [1.0, 1.0, 0.0],
            }
        ],
        "buffers": [{"byteLength": len(verts)}],
    }
    json_bytes = json.dumps(doc, separators=(",", ":")).encode("utf-8")
    while len(json_bytes) % 4 != 0:
        json_bytes += b" "
    bin_bytes = verts
    total_len = 12 + 8 + len(json_bytes) + 8 + len(bin_bytes)
    header = struct.pack("<III", 0x46546C67, 2, total_len)
    chunk0 = struct.pack("<II", len(json_bytes), 0x4E4F534A) + json_bytes
    chunk1 = struct.pack("<II", len(bin_bytes), 0x004E4942) + bin_bytes
    return header + chunk0 + chunk1


class Hunyuan3DPipelineTests(unittest.TestCase):
    def test_preflight_cloud_3_6_vs_legacy_2_x_territories_and_modes(self) -> None:
        old_key = os.environ.pop("TENCENT_TOKENHUB_API_KEY", None)
        old_sid = os.environ.pop("TENCENTCLOUD_SECRET_ID", None)
        old_skey = os.environ.pop("TENCENTCLOUD_SECRET_KEY", None)
        try:
            pf36 = hy.run_preflight("hy-3d-3.6", regions="US,EU,UK,JP,KR", studio_mode="ai_first_autonomous")
            self.assertTrue(pf36["valid"], pf36["errors"])
            self.assertEqual(pf36["track"], "cloud_commercial_api")
            self.assertTrue(pf36["visual_pipeline_allowed_by_default"])
            self.assertFalse(pf36["credentials_detected"]["ready_for_live_api"])
            self.assertTrue(any("cannot legally accept" in s or "Tencent Cloud International" in s for s in pf36["license_acquisition_steps"]))

            pf36_human = hy.run_preflight("hy-3d-3.6", studio_mode="human_only")
            self.assertFalse(pf36_human["valid"])
            self.assertTrue(any("human_only" in e for e in pf36_human["errors"]))

            pf20_eu = hy.run_preflight("hunyuan3d-2.0", regions="US,EU,UK,KR")
            self.assertFalse(pf20_eu["valid"])
            self.assertTrue(any("EXCLUDES EU, UK, KR" in e for e in pf20_eu["errors"]))

            pf21_mau = hy.run_preflight("hunyuan3d-2.1", regions="US,JP", expected_mau=2_000_000)
            self.assertFalse(pf21_mau["valid"])
            self.assertTrue(any("1,000,000 MAU" in e for e in pf21_mau["errors"]))

            pf20_us_ok = hy.run_preflight("hunyuan3d-2.0", regions="US,JP", expected_mau=50_000)
            self.assertTrue(pf20_us_ok["valid"], pf20_us_ok["errors"])
            self.assertFalse(pf20_us_ok["visual_pipeline_allowed_by_default"])

            pf20_ent = hy.run_preflight(
                "hunyuan3d-2.0",
                regions="US,EU,UK,KR",
                expected_mau=2_000_000,
                enterprise_license_id="TENCENT-ENT-2026-001",
            )
            self.assertTrue(pf20_ent["valid"], pf20_ent["errors"])
        finally:
            if old_key is not None:
                os.environ["TENCENT_TOKENHUB_API_KEY"] = old_key
            if old_sid is not None:
                os.environ["TENCENTCLOUD_SECRET_ID"] = old_sid
            if old_skey is not None:
                os.environ["TENCENTCLOUD_SECRET_KEY"] = old_skey

    def test_cost_estimator_and_request_builder_with_anime_ip_redlist(self) -> None:
        cost = hy.estimate_cost("multi-image", addons=["component", "rigging", "uv"], count=2)
        self.assertEqual(cost["credits_per_asset"], 125)
        self.assertEqual(cost["total_credits"], 250)
        self.assertEqual(cost["new_user_trial_credits_applied"], 100)
        self.assertEqual(cost["billable_credits"], 150)
        self.assertEqual(cost["estimated_billable_usd"], 3.0)
        self.assertEqual(cost["failed_job_credit_cost"], 0)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            front = root / "hero_front.png"
            side = root / "hero_side.png"
            front.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)
            side.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)

            req = hy.build_generation_request(
                model="hy-3d-3.6",
                preset="anime-hero",
                image_paths=[front, side],
                export_format="glb",
            )
            self.assertEqual(req["model"], "hy-3d-3.6")
            self.assertEqual(req["payload"]["task_mode"], "multi-image")
            self.assertIn("tokenhub-intl.tencentcloudmaas.com", req["endpoint"])
            self.assertEqual(len(req["reference_images"]), 2)

            classic = hy.build_generation_request(
                model="3.0",
                api_style="classic-ai3d",
                prompt="Original cel-shaded fantasy lantern prop, neutral lighting",
                export_format="fbx",
            )
            self.assertEqual(classic["payload"]["Action"], "SubmitHunyuanTo3DProJob")
            self.assertEqual(classic["payload"]["Model"], "3.0")

            with self.assertRaises(ValueError):
                hy.build_generation_request(
                    model="hy-3d-3.6",
                    prompt="Genshin Impact Raiden Shogun anime hero mesh",
                )

            ready = hy.build_generation_request(image_urls=["https://example.invalid/front.png"])
            with patch.object(hy.os, "environ", {}), patch.object(hy, "urlopen") as transport:
                with self.assertRaisesRegex(ValueError, "unresolved local image"):
                    hy.execute_tokenhub_request(req)
                with self.assertRaisesRegex(PermissionError, "TENCENT_TOKENHUB_API_KEY"):
                    hy.execute_tokenhub_request(ready)
                transport.assert_not_called()

    def test_blender_cleanup_script_engine_guides_and_register_asset_e2e(self) -> None:
        script_godot = hy.emit_blender_cleanup_script(engine="godot", preset="anime-hero", add_collision_hull=True)
        self.assertIn("TARGET_TRIS = 30000", script_godot)
        self.assertIn("-convcolonly", script_godot)
        self.assertIn("export_scene.gltf", script_godot)

        script_ue = hy.emit_blender_cleanup_script(engine="unreal", preset="anime-prop", add_collision_hull=True)
        self.assertIn("FBX_SCALE = 100.0", script_ue)
        self.assertIn("UCX_", script_ue)

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = hy.main(["engine-guide", "--engine", "all"])
        self.assertEqual(rc, 0)
        guides = json.loads(buf.getvalue())
        for eng in ("godot", "unity", "unreal", "web", "custom"):
            self.assertIn(eng, guides["engines"])

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw_glb = root / "anime_lantern.glb"
            raw_glb.write_bytes(_build_minimal_glb())

            reg = hy.register_hunyuan_asset(
                raw_glb,
                project_root=root,
                asset_id="studio:anime_lantern_01",
                model="hy-3d-3.6",
                engine="godot",
                category="prop",
                prompt="Original cel-shaded paper lantern",
                seed=77,
                c2pa_signed=True,
                human_actions=["blender_quad_retopo", "anime_cel_delight"],
            )
            self.assertEqual(reg["model"], "hy-3d-3.6")
            self.assertEqual(reg["director_legal_flag"]["legal_status"], "AI_GENERATED_DISCLOSURE_AND_VENDOR_TOS_REQUIRED")
            self.assertTrue(reg["director_legal_flag"]["requires_policy_analyst_review"])
            self.assertEqual(vp.verify_visual_provenance(root, require_c2pa=True), [])
            self.assertEqual(ap.verify_manifest(root, studio_mode="ai_first_autonomous"), [])

            brief = ap.generate_director_legal_brief(root)
            self.assertEqual(brief["total_assets"], 1)
            self.assertEqual(brief["review_required_count"], 1)
            self.assertIn("hy-3d-3.6", brief["markdown"])
            self.assertIn("Project Director Asset & Legal Disclosure", brief["markdown"])

            with self.assertRaises(ValueError):
                hy.register_hunyuan_asset(
                    raw_glb,
                    project_root=root,
                    asset_id="studio:blocked_2_0",
                    model="hunyuan3d-2.0",
                )

    def test_free_local_guide_and_2mv_2mini_variants(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = hy.main(["local-guide", "--variant", "all"])
        self.assertEqual(rc, 0)
        guide = json.loads(buf.getvalue())
        self.assertEqual(guide["cost_usd"], 0.0)
        self.assertIsNone(guide["pinned_submodule_path"])
        for key in ("2mv", "2.0", "2mini", "2.1"):
            self.assertIn(key, guide["variants"])
        self.assertIn("--enable_flashvdm", guide["variants"]["2mv"]["gradio_command"])
        self.assertIn("blender_addon.py", guide["local_api_and_blender_addon"]["blender_addon_file"])
        self.assertIn("pixal3d-cpp", guide["legal_boundaries"]["worldwide_free_alternative"])

        pf_2mv_us = hy.run_preflight("2mv", regions="US,JP", expected_mau=10_000)
        self.assertTrue(pf_2mv_us["valid"], pf_2mv_us["errors"])
        self.assertEqual(pf_2mv_us["model"], "hunyuan3d-2mv")

        pf_2mini_eu = hy.run_preflight("2mini", regions="US,EU")
        self.assertFalse(pf_2mini_eu["valid"])
        self.assertTrue(any("EXCLUDES EU" in e for e in pf_2mini_eu["errors"]))


if __name__ == "__main__":
    unittest.main()
