from __future__ import annotations

import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from scripts.transitive_license_audit import (
    BLOCKED_NC_COMPONENTS,
    MAX_INPUT_BYTES,
    TRANSITIVE_STAGES,
    audit_chain,
    check_dependency,
    main,
)


def _clean_stage_deps() -> dict[str, list[dict[str, str]]]:
    return {
        "preprocessing": [{"name": "birefnet", "license": "MIT", "artifact": "birefnet.safetensors"}],
        "encoder": [{"name": "dinov2", "license": "Apache-2.0", "artifact": "dinov2.safetensors"}],
        "backbone_weights": [{"name": "partcrafter", "license": "MIT", "artifact": "shape.safetensors"}],
        "differentiable_renderer": [{"name": "blender-cycles", "license": "MIT", "artifact": "render.json"}],
        "texturing_bake": [{"name": "material-maker", "license": "MIT", "artifact": "albedo.png"}],
        "retopo": [{"name": "xatlas", "license": "MIT", "artifact": "uv.json"}],
        "rigging": [{"name": "skintokens", "license": "MIT", "artifact": "rig.safetensors"}],
        "export": [{"name": "gltfpack", "license": "MIT", "artifact": "hero.glb"}],
    }


def _run_cli(argv: list[str]) -> tuple[int, str, str]:
    out_buf, err_buf = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
        code = main(argv)
    return code, out_buf.getvalue(), err_buf.getvalue()


class TransitiveLicenseAuditTests(unittest.TestCase):
    def test_nvdiffrec_blocked_mutation_guard(self) -> None:
        self.assertIn("nvdiffrec", BLOCKED_NC_COMPONENTS)
        res = check_dependency("nvdiffrec", license_name="MIT", target_territories="US,EU,UK,KR,JP")
        self.assertEqual(res["status"], "FAIL")
        self.assertTrue(any(r.startswith("blocked_nc_component:nvdiffrec") for r in res["reasons"]))

        chain = _clean_stage_deps()
        chain["differentiable_renderer"] = [{"name": "nvdiffrec", "license": "MIT", "artifact": "bake.json"}]
        audit = audit_chain({"stages": chain}, target_territories="US,EU,UK,KR,JP")
        self.assertEqual(audit["verdict"], "FAIL")
        self.assertEqual(audit["stage_results"]["differentiable_renderer"]["status"], "FAIL")

    def test_separator_case_and_renamed_artifact_bypasses(self) -> None:
        nc_cases = (
            ("NV_Diff_Rec", "MIT", "weights.safetensors", "nvdiffrec"),
            ("nvdiffrast-cu12", "MIT", "raster.wasm", "nvdiffrast"),
            ("briaai/RMBG-2.0", "MIT", "matte.safetensors", "briaai/rmbg-2.0"),
            ("part-field", "MIT", "parts.safetensors", "partfield"),
            ("part_uv", "MIT", "unwrap.safetensors", "partuv"),
            ("safe-wrapper", "MIT", "weights/my_NV_Diff_Rec_bake.safetensors", "nvdiffrec"),
            ("neutral-node", "MIT", "cache/rmbg_2_0_alpha.safetensors", "briaai/rmbg-2.0"),
            ("neutral-uv", "MIT", "tools/part_field_head.safetensors", "partfield"),
            ("neutral-rmbg", "MIT", "weights/bria_rmbg_1_4.safetensors", "briaai/rmbg-1.4"),
            ("NV.Diff.Rec", "MIT", "weights.safetensors", "nvdiffrec"), ("nv.diff.rast", "MIT", "r.wasm", "nvdiffrast"),
            ("part.field", "MIT", "p.safetensors", "partfield"), ("part.uv", "MIT", "u.safetensors", "partuv"),
            ("RMBG/2.0", "MIT", "m.safetensors", "briaai/rmbg-2.0"), ("nv\u200bdiffrec", "MIT", "w.safetensors", "nvdiffrec"),
        )
        for name, lic, artifact, token in nc_cases:
            with self.subTest(name=name, artifact=artifact):
                res = check_dependency(name, license_name=lic, artifact_path=artifact, target_territories="US")
                self.assertEqual(res["status"], "FAIL")
                self.assertTrue(any(f"blocked_nc_component:{token}" in r for r in res["reasons"]), res)

        pt_res = check_dependency("clean-model", license_name="MIT", artifact_path="weights/model.PT")
        self.assertEqual(pt_res["status"], "FAIL")
        self.assertTrue(any("unsafe_weight_format:.pt" in r for r in pt_res["reasons"]))

        for name, artifact, token in (
            ("Hunyuan3D_2_1", "shape.safetensors", "hunyuan3d-2.1"),
            ("hy_motion_1_0", "motion.safetensors", "hy-motion-1.0"),
            ("renamed-shape", "cache/Hunyuan3D_2_1_fp16.safetensors", "hunyuan3d-2.1"), ("HY.Motion.1.0", "m.safetensors", "hy-motion-1.0"),
        ):
            with self.subTest(territory_bypass=name, artifact=artifact):
                res = check_dependency(name, license_name="MIT", artifact_path=artifact, target_territories="EU")
                self.assertEqual(res["status"], "HOLD")
                self.assertTrue(any(f"territory_blocked_commercial:{token}" in r for r in res["reasons"]), res)

    def test_unsafe_weight_extensions_and_bin_policy(self) -> None:
        for ext in (".pkl", ".pickle", ".pt", ".pth", ".ckpt"):
            with self.subTest(ext=ext):
                res = check_dependency("safe-lib", license_name="MIT", artifact_path=f"weights/model{ext}")
                self.assertEqual(res["status"], "FAIL")
                self.assertTrue(any(f"unsafe_weight_format:{ext}" in r for r in res["reasons"]))

        bin_weight = check_dependency(
            "safe-lib", license_name="MIT", artifact_path="weights/model.bin",
            commercial_ship=True, stage="backbone_weights",
        )
        self.assertEqual(bin_weight["status"], "HOLD")
        self.assertTrue(any("ambiguous_binary_weight" in r for r in bin_weight["reasons"]))

        bin_export_weight = check_dependency(
            "safe-lib", license_name="MIT", artifact_path="export/pytorch_model.bin",
            commercial_ship=True, stage="export",
        )
        self.assertEqual(bin_export_weight["status"], "HOLD")

        bin_export_buf = check_dependency(
            "safe-lib", license_name="MIT", artifact_path="export/mesh_buffer.bin",
            commercial_ship=True, stage="export",
        )
        self.assertEqual(bin_export_buf["status"], "FLAG")
        self.assertTrue(any("ambiguous_bin_artifact" in f for f in bin_export_buf["flags"]))

        bin_rd = check_dependency(
            "safe-lib", license_name="MIT", artifact_path="weights/model.bin",
            commercial_ship=False, stage="backbone_weights",
        )
        self.assertEqual(bin_rd["status"], "FLAG")

    def test_territorial_guards_and_dinov3_aup(self) -> None:
        for territories, expected_prefix in (
            ("EU", "territory_blocked_commercial:hunyuan3d-2.1:EU"),
            ("DE", "territory_blocked_commercial:hunyuan3d-2.1:EU"),
            ("UK", "territory_blocked_commercial:hunyuan3d-2.1:UK"),
            ("GB", "territory_blocked_commercial:hunyuan3d-2.1:UK"),
            ("KR", "territory_blocked_commercial:hunyuan3d-2.1:KR"),
            ("US,JP", "territory_guarded_commercial_hold:hunyuan3d-2.1"),
            ("", "territory_unspecified_guarded:hunyuan3d-2.1"),
            ("WORLDWIDE", "territory_blocked_commercial:hunyuan3d-2.1:EU,KR,UK"),
        ):
            with self.subTest(territories=territories):
                comm = check_dependency("hunyuan3d-2.1", license_name="MIT", target_territories=territories, commercial_ship=True)
                self.assertEqual(comm["status"], "HOLD")
                self.assertIn(expected_prefix, comm["reasons"])

                rd = check_dependency("hunyuan3d-2.1", license_name="MIT", target_territories=territories, commercial_ship=False)
                self.assertEqual(rd["status"], "FLAG")
                self.assertTrue(any("rd_only_territory_guarded:hunyuan3d-2.1" in f for f in rd["flags"]))

        for comp, domain in (("dinov3", "firearms"), ("pixal3d.cpp", "military"), ("trellis.2", "weapons")):
            with self.subTest(aup_fail=comp, domain=domain):
                res = check_dependency(comp, license_name="mit-with-meta-dinov3-aup", domain=domain)
                self.assertEqual(res["status"], "FAIL")
                self.assertTrue(any("restricted_aup_domain:" in r for r in res["reasons"]))
                self.assertIn("Meta DINOv3 §1(b)(v)", res["clause"])

        for comp, domain in (("dinov3", "botanical"), ("pixal3d.cpp", "props"), ("trellis.2", "")):
            with self.subTest(aup_flag=comp, domain=domain):
                res = check_dependency(comp, license_name="mit-with-meta-dinov3-aup", domain=domain)
                self.assertEqual(res["status"], "FLAG")
                self.assertTrue(any("restricted_aup_review:" in f for f in res["flags"]))
                self.assertIn("Meta DINOv3 §1(b)(v)", res["clause"])

    def test_allowlist_non_false_positives_and_tool_license_stages(self) -> None:
        clean_cases = (
            ("hunyuan3d-3.6", "commercial-api-tencent-cloud-tokenhub", "mesh.glb"),
            ("hy-3d-3.6", "commercial-api-tencent-cloud-tokenhub", "mesh.glb"),
            ("partcrafter", "MIT", "parts.safetensors"),
            ("bria-commercial", "commercial-api-clean-indemnified", "matte.png"),
            ("dinov2", "Apache-2.0", "encoder.safetensors"),
            ("birefnet", "MIT", "birefnet.safetensors"),
            ("xatlas", "MIT", "atlas.json"),
            ("flux.2-klein-4b", "Apache-2.0", "flux.safetensors"),
            ("skintokens", "MIT", "skin.safetensors"),
        )
        for name, lic, artifact in clean_cases:
            with self.subTest(component=name):
                res = check_dependency(name, license_name=lic, artifact_path=artifact, target_territories="US,EU,UK,KR,JP")
                self.assertEqual(res["status"], "PASS", res)
                self.assertEqual(res["reasons"], [])
                self.assertEqual(res["flags"], [])

        tool_ok = check_dependency("blender", license_name="gpl-tool-unrestricted-output", stage="retopo")
        self.assertEqual(tool_ok["status"], "FLAG")
        tool_bad = check_dependency("blender", license_name="gpl-tool-unrestricted-output", stage="backbone_weights")
        self.assertEqual(tool_bad["status"], "FAIL")

        onhold = check_dependency("option3-vendor", license_name="commercial-api-onhold-m0", commercial_ship=True)
        self.assertEqual(onhold["status"], "HOLD")
        onhold_rd = check_dependency("option3-vendor", license_name="commercial-api-onhold-m0", commercial_ship=False)
        self.assertEqual(onhold_rd["status"], "FLAG")

    def test_audit_chain_shapes_missing_stages_and_fail_closed_licenses(self) -> None:
        self.assertEqual(len(TRANSITIVE_STAGES), 8)
        stages_dict = _clean_stage_deps()
        for doc in (
            {"stages": stages_dict, "target_territories": "US,EU,UK,KR,JP"},
            stages_dict,
            {"stages": [{"stage": s, "dependencies": deps} for s, deps in stages_dict.items()]},
            [{"stage": s, "dependencies": deps} for s, deps in stages_dict.items()],
        ):
            res = audit_chain(doc, target_territories="US,EU,UK,KR,JP")
            self.assertEqual(res["verdict"], "PASS", res)
            self.assertEqual(res["missing_stages"], [])
            self.assertEqual(res["blocked"], [])

        missing = copy.deepcopy(stages_dict)
        del missing["rigging"]
        res_missing = audit_chain({"stages": missing})
        self.assertEqual(res_missing["verdict"], "HOLD")
        self.assertEqual(res_missing["missing_stages"], ["rigging"])

        res_missing_rd = audit_chain({"stages": missing}, commercial_ship=False)
        self.assertEqual(res_missing_rd["verdict"], "FLAG")
        self.assertEqual(res_missing_rd["missing_stages"], ["rigging"])

        with_extra = copy.deepcopy(stages_dict)
        with_extra["postprocess_extra"] = [{"name": "xatlas", "license": "MIT", "artifact": "a.json"}]
        res_extra = audit_chain({"stages": with_extra})
        self.assertEqual(res_extra["verdict"], "FLAG")
        self.assertIn("unknown_stage:postprocess_extra", res_extra["stage_results"]["postprocess_extra"]["notes"])

        for bad_lic, exp in (("", "HOLD"), ("unknown", "HOLD"), ("TBD", "HOLD"), ("custom-eula", "HOLD"), ("CC-BY-NC-4.0", "FAIL"), ("AGPL-3.0", "FAIL")):
            with self.subTest(license=bad_lic):
                res = check_dependency("mystery-lib", license_name=bad_lic, commercial_ship=True)
                self.assertEqual(res["status"], exp, res)

        bad_dep = copy.deepcopy(stages_dict)
        bad_dep["export"] = ["not-a-dict"]
        self.assertEqual(audit_chain({"stages": bad_dep})["verdict"], "FAIL")

        for invalid_doc in ("bad", {"stages": "bad"}, [{"dependencies": []}], {"stages": {"retopo": "bad"}}):
            with self.assertRaises(ValueError):
                audit_chain(invalid_doc)

    def test_path_traversal_null_byte_and_mocked_symlink(self) -> None:
        for bad_path in ("../escape.safetensors", r"dir\..\escape.safetensors", "bad\x00name.safetensors"):
            with self.subTest(path=bad_path):
                res = check_dependency("safe-lib", license_name="MIT", artifact_path=bad_path)
                self.assertEqual(res["status"], "FAIL")

        with mock.patch.object(Path, "is_symlink", autospec=True, side_effect=lambda self: self.name == "link.safetensors"):
            res = check_dependency("safe-lib", license_name="MIT", artifact_path="weights/link.safetensors")
        self.assertEqual(res["status"], "FAIL")
        self.assertTrue(any("symlink_artifact_forbidden" in r for r in res["reasons"]))

        with mock.patch.object(Path, "is_symlink", autospec=True, side_effect=OSError("stat denied")):
            res_err = check_dependency("safe-lib", license_name="MIT", artifact_path="weights/ok.safetensors")
        self.assertEqual(res_err["status"], "HOLD")
        self.assertTrue(any("artifact_stat_error" in r for r in res_err["reasons"]))

    def test_cli_exit_codes_errors_and_markdown(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            pass_file = base / "pass.json"
            pass_file.write_text(json.dumps({"stages": _clean_stage_deps()}), encoding="utf-8")

            missing_file = base / "missing.json"
            missing_data = _clean_stage_deps()
            del missing_data["export"]
            missing_file.write_text(json.dumps({"stages": missing_data}), encoding="utf-8")

            bad_json = base / "bad.json"
            bad_json.write_text("{broken", encoding="utf-8")

            code, out, err = _run_cli(["audit-chain", "--input", str(pass_file)])
            self.assertEqual(code, 0, err)
            self.assertEqual(json.loads(out)["verdict"], "PASS")

            code, out, _ = _run_cli(["audit-chain", "--input", str(pass_file), "--format", "markdown"])
            self.assertEqual(code, 0)
            self.assertIn("# Transitive License Chain Audit: PASS", out)

            code, out, _ = _run_cli(["audit-chain", "--input", str(missing_file), "--non-commercial"])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out)["verdict"], "FLAG")

            code, out, _ = _run_cli(["audit-chain", "--input", str(missing_file)])
            self.assertEqual(code, 1)
            self.assertEqual(json.loads(out)["verdict"], "HOLD")

            code, out, _ = _run_cli(["check-dependency", "--name", "dinov3", "--license", "mit-with-meta-dinov3-aup", "--domain", "props", "--format", "markdown"])
            self.assertEqual(code, 0)
            self.assertIn("# Dependency License Audit: FLAG", out)

            code, out, _ = _run_cli(["check-dependency", "--name", "nvdiffrec", "--license", "MIT"])
            self.assertEqual(code, 1)
            self.assertEqual(json.loads(out)["status"], "FAIL")

            code, _, err = _run_cli(["audit-chain", "--input", str(bad_json)])
            self.assertEqual(code, 2)
            self.assertEqual(json.loads(err)["status"], "ERROR")

            code, _, err = _run_cli(["audit-chain", "--input", str(base / "does_not_exist.json")])
            self.assertEqual(code, 2)
            self.assertEqual(json.loads(err)["status"], "ERROR")

            with mock.patch.object(Path, "is_symlink", autospec=True, side_effect=lambda self: self == pass_file):
                code, _, err = _run_cli(["audit-chain", "--input", str(pass_file)])
            self.assertEqual(code, 2)
            self.assertIn("symlink", json.loads(err)["error"])

            oversized = base / "huge.json"
            oversized.write_text("{}", encoding="utf-8")
            real_stat = Path.stat

            def _fake_stat(self: Path, *args: Any, **kwargs: Any) -> Any:
                res = real_stat(self, *args, **kwargs)
                if self == oversized and kwargs.get("follow_symlinks", True):
                    return mock.Mock(st_mode=res.st_mode, st_size=MAX_INPUT_BYTES + 1)
                return res

            with mock.patch.object(Path, "stat", autospec=True, side_effect=_fake_stat):
                code, _, err = _run_cli(["audit-chain", "--input", str(oversized)])
            self.assertEqual(code, 2)
            self.assertIn("bytes", json.loads(err)["error"])


if __name__ == "__main__":
    unittest.main()
