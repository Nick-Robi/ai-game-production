import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

from scripts import shader_vfx_pipeline as svp


def _write_demo_catalog(base: Path) -> Path:
    (base / "library/demo/lib/01_clean.glsl").write_text("#version 300 es\nprecision highp float;\nout vec4 o;\nvoid main(){o=vec4(0.5);}\n", encoding="utf-8")
    cat = {
        "schema_version": "1.0.0", "collections": {"demo": {"total_files": 1, "studies": 1, "kind": "standalone"}},
        "entries": [{"id": "demo/01_clean", "collection": "demo", "title": "Clean", "kind": "standalone", "path": "demo/lib/01_clean.glsl", "has_main": True, "lines": 4, "uniforms": [], "assembly_prepend": []}],
    }
    (base / "catalog.json").write_text(json.dumps(cat), encoding="utf-8")
    return base


class ShaderVfxPipelineTests(unittest.TestCase):
    def test_shader_linter_catches_tbdr_discard_gpl_and_strobe(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            clean = root / "pbr_master.gdshader"
            clean.write_text("shader_type spatial;\nuniform float u_vfx_flash_scale = 0.5;\nvoid fragment() { ALBEDO = vec3(0.4, 0.5, 0.6); }\n", encoding="utf-8")
            self.assertTrue(svp.audit_shader(clean)["valid"])
            bad = root / "bad_ported.gdshader"
            bad.write_text("// Ported from https://www.shadertoy.com/view/abc\nshader_type spatial;\nvoid fragment() {\n  float s = sin(TIME * 40.0);\n  if (s < 0.0) { discard; }\n  while (s > 10.0) { s -= 1.0; }\n}\n", encoding="utf-8")
            res = svp.audit_shader(bad, mobile_tbdr=True)
            self.assertFalse(res["valid"])
            joined = "\n".join(res["errors"])
            self.assertIn("Shadertoy", joined)
            self.assertIn("Early-Z", joined)
            self.assertIn("while()", joined)
            self.assertIn("PSE ceiling", joined)

    def test_pse_luminance_and_saturated_red_flash_detector(self) -> None:
        smooth = [(0.1 + 0.01 * i, 0.0) for i in range(60)]
        self.assertTrue(svp.audit_pse_sequence(smooth, fps=60.0)["valid"])
        strobe = [(0.95 if (i // 5) % 2 == 0 else 0.05, 0.0) for i in range(60)]
        res = svp.audit_pse_sequence(strobe, fps=60.0)
        self.assertFalse(res["valid"])
        self.assertGreater(res["metrics"]["max_luminance_flashes_1s"], 3)
        with tempfile.TemporaryDirectory() as tmp:
            trace = Path(tmp) / "red_flash.json"
            frames = [{"r": 255, "g": 0, "b": 0} if (i // 6) % 2 == 0 else {"r": 10, "g": 10, "b": 10} for i in range(60)]
            trace.write_text(json.dumps({"fps": 60, "frames": frames}), encoding="utf-8")
            red_res = svp.audit_pse_input(trace)
            self.assertFalse(red_res["valid"])
            self.assertIn("saturated-red flash violation", "\n".join(red_res["errors"]))

    def test_vfx_budget_gate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "vfx.json"
            cfg.write_text(json.dumps({"emitters": [{"name": "slash_arc", "max_particles": 120, "overdraw_avg": 2.1, "near_plane_fade_m": 0.8, "supports_reduced_flash": True, "hitbox_visual_match_ratio": 1.0}]}), encoding="utf-8")
            self.assertTrue(svp.audit_vfx_budget(cfg)["valid"])
            cfg.write_text(json.dumps({"emitters": [{"name": "nuke_spam", "max_particles": 9000, "overdraw_avg": 7.5, "near_plane_fade_m": 0.0, "supports_reduced_flash": False, "hitbox_visual_match_ratio": 1.4}]}), encoding="utf-8")
            bad = svp.audit_vfx_budget(cfg)
            self.assertFalse(bad["valid"])
            self.assertEqual(len(bad["errors"]), 5)

    def test_shader_comments_reversed_strobe_and_quadrant_pse_split_flash(self) -> None:
        from scripts.test_visual_pipeline import _write_png

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            commented = root / "clean_comment.gdshader"
            commented.write_text(
                "// Never use discard; or while(true) on mobile TBDR!\n"
                "/* Also avoid sin(TIME * 50.0) */\n"
                "shader_type spatial;\n"
                "void fragment() { ALBEDO = vec3(0.5); }\n",
                encoding="utf-8",
            )
            self.assertTrue(svp.audit_shader(commented)["valid"])

            hlsl = root / "strobe.hlsl"
            hlsl.write_text("float f = sin(40.0 * _Time.y);\n", encoding="utf-8")
            self.assertFalse(svp.audit_shader(hlsl)["valid"])

            fdir = root / "split_frames"
            fdir.mkdir()
            for i in range(60):
                bright_left = (i // 5) % 2 == 0
                c_l = (240, 240, 240, 255) if bright_left else (10, 10, 10, 255)
                c_r = (10, 10, 10, 255) if bright_left else (240, 240, 240, 255)
                rows = [[c_l, c_l, c_r, c_r] for _ in range(4)]
                _write_png(fdir / f"f_{i:03d}.png", 4, 4, rows)
            pse = svp.audit_pse_input(fdir, fps=60.0)
            self.assertFalse(pse["valid"])
            self.assertIn("[quad_tl]", "\n".join(pse["errors"]))

    def test_fps_coupled_frame_count_strobe_and_bt1702_extended_flashing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for idx, (fname, code) in enumerate([
                ("fc.gdshader", "shader_type spatial;\nvoid fragment() { ALBEDO = vec3(float(FRAME_COUNT % 2)); }\n"),
                ("fi.hlsl", "float4 main() : SV_Target { return (frame_index & 1) ? 1.0 : 0.0; }\n"),
                ("gid.glsl", "void main() { outColor = vec4(sin(float(gl_FrameID))); }\n"),
            ]):
                p = root / fname
                p.write_text(code, encoding="utf-8")
                res = svp.audit_shader(p, mobile_tbdr=True)
                self.assertFalse(res["valid"], f"Expected {fname} to fail")
                self.assertIn("FPS-coupled", "\n".join(res["errors"]))

            ok_sh = root / "ok_comment.gdshader"
            ok_sh.write_text("// Do not use FRAME_COUNT for strobes\nshader_type spatial;\nvoid fragment() { ALBEDO = vec3(0.4); }\n", encoding="utf-8")
            self.assertTrue(svp.audit_shader(ok_sh)["valid"])

        ext_25 = [(0.95 if (i // 12) % 2 == 0 else 0.05, 0.0) for i in range(300)]
        r_ext25 = svp.audit_pse_sequence(ext_25, fps=60.0)
        self.assertFalse(r_ext25["valid"])
        self.assertLessEqual(r_ext25["metrics"]["max_luminance_flashes_1s"], 3)
        self.assertTrue(r_ext25["metrics"]["extended_luminance_violation"])
        self.assertIn("extended flashing", "\n".join(r_ext25["errors"]))

        ext_20 = [(0.95 if (i // 15) % 2 == 0 else 0.05, 0.0) for i in range(300)]
        r_ext20 = svp.audit_pse_sequence(ext_20, fps=60.0)
        self.assertFalse(r_ext20["valid"])
        self.assertTrue(r_ext20["metrics"]["extended_luminance_violation"])

        short_25 = [(0.95 if (i // 12) % 2 == 0 else 0.05, 0.0) for i in range(180)]
        self.assertTrue(svp.audit_pse_sequence(short_25, fps=60.0)["valid"])

        slow_10 = [(0.95 if (i // 30) % 2 == 0 else 0.05, 0.0) for i in range(360)]
        self.assertTrue(svp.audit_pse_sequence(slow_10, fps=60.0)["valid"])

        gapped = (
            [(0.95 if (i // 12) % 2 == 0 else 0.05, 0.0) for i in range(120)]
            + [(0.05, 0.0)] * 120
            + [(0.95 if (i // 12) % 2 == 0 else 0.05, 0.0) for i in range(120)]
        )
        self.assertTrue(svp.audit_pse_sequence(gapped, fps=60.0)["valid"])

        ext_red = [(0.2, 240.0 if (i // 12) % 2 == 0 else 0.0) for i in range(300)]
        r_red = svp.audit_pse_sequence(ext_red, fps=60.0)
        self.assertFalse(r_red["valid"])
        self.assertTrue(r_red["metrics"]["extended_red_violation"])

        interior_45 = [(0.05, 0.0)] * 100 + [(0.95 if (i // 15) % 2 == 0 else 0.05, 0.0) for i in range(270)] + [(0.05, 0.0)] * 230
        r_int45 = svp.audit_pse_sequence(interior_45, fps=60.0)
        self.assertTrue(r_int45["valid"], r_int45)
        self.assertAlmostEqual(r_int45["metrics"]["extended_luminance_duration_s"], 4.5, places=2)

        interior_50 = [(0.05, 0.0)] * 100 + [(0.95 if (i // 15) % 2 == 0 else 0.05, 0.0) for i in range(300)] + [(0.05, 0.0)] * 200
        r_int50 = svp.audit_pse_sequence(interior_50, fps=60.0)
        self.assertFalse(r_int50["valid"])
        self.assertAlmostEqual(r_int50["metrics"]["extended_luminance_duration_s"], 5.0, places=2)

    def test_audit_shader_utime_strobe_glsl_es300_nan_and_register_spill(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            strobe = root / "utime_strobe.glsl"
            strobe.write_text(
                "#version 300 es\nprecision highp float;\nuniform float uTime;\n"
                "out vec4 fragColor;\nvoid main() { fragColor = vec4(sin(uTime * 53.0)); }\n",
                encoding="utf-8",
            )
            res = svp.audit_shader(strobe)
            self.assertFalse(res["valid"])
            self.assertIn("PSE ceiling", "\n".join(res["errors"]))

            guarded = root / "utime_guarded.glsl"
            guarded.write_text(
                "#version 300 es\nprecision highp float;\nuniform float uTime, u_vfx_flash_scale;\n"
                "out vec4 fragColor;\nvoid main() { fragColor = vec4(sin(uTime * 53.0) * u_vfx_flash_scale); }\n",
                encoding="utf-8",
            )
            self.assertTrue(svp.audit_shader(guarded)["valid"])

            non_time = root / "non_time_ident.glsl"
            non_time.write_text(
                "#version 300 es\nprecision highp float;\nuniform float uTimeScale;\n"
                "out vec4 fragColor;\nvoid main() { fragColor = vec4(sin(40.0 * uTimeScale)); }\n",
                encoding="utf-8",
            )
            self.assertTrue(svp.audit_shader(non_time)["valid"])

            for idx, expr in enumerate((
                "sin(40. * uTime)",
                "sin(uTime * 1e2)",
                "sin(p.x * 28.0 - uTime * 20.0)",
                "cos(dx * 28.0 - uTime * 24.0)",
            )):
                ep = root / f"strobe_variant_{idx}.glsl"
                ep.write_text(
                    f"#version 300 es\nprecision highp float;\nuniform float uTime;\n"
                    f"out vec4 o;\nvoid main(){{ float dx=0.1; vec2 p=vec2(0.1); o=vec4({expr}); }}\n",
                    encoding="utf-8",
                )
                eres = svp.audit_shader(ep)
                self.assertFalse(eres["valid"], f"Expected {expr} to fail PSE strobe check")

            warn_sh = root / "hazards.glsl"
            warn_sh.write_text(
                "#version 300 es\nprecision highp float;\n"
                "#define LUT_N 64\n"
                "const float LUT[64] = float[64](0.0);\n"
                "out vec4 fragColor;\n"
                "void main() {\n"
                "  vec3 S[81];\n"
                "  float[48] T;\n"
                "  const float c = 1.0; float U[32];\n"
                "  float bad = pow(-2.0, 2.0);\n"
                "  fragColor = vec4(bad + LUT[0] + S[0].x + T[0] + U[0] + c);\n"
                "}\n",
                encoding="utf-8",
            )
            wres = svp.audit_shader(warn_sh)
            self.assertTrue(wres["valid"])
            joined_w = "\n".join(wres["warnings"])
            self.assertIn("negative literal base", joined_w)
            self.assertIn("3 large non-const array(s) (max len 81)", joined_w)

            for idx, marker in enumerate(("GPL-2.0", "AGPL-3.0", "LGPL-2.1")):
                lp = root / f"copyleft_{idx}.glsl"
                lp.write_text(f"// Licensed under {marker}\nvoid main() {{}}\n", encoding="utf-8")
                self.assertFalse(svp.audit_shader(lp)["valid"])

    def test_toolkit_audit_passes_vendored_library_and_catches_tampering(self) -> None:
        real_audit = svp.toolkit_audit()
        self.assertTrue(real_audit["valid"], real_audit["errors"])
        self.assertEqual(real_audit["summary"]["glsl_files_audited"], 479)
        self.assertEqual(real_audit["summary"]["catalog_entries"], 479)
        self.assertEqual(real_audit["summary"]["markdown_files_audited"], 13)
        self.assertGreaterEqual(real_audit["summary"]["markdown_relative_links_checked"], 1400)
        self.assertEqual(len(real_audit["pse_porting_advisories"]), 10)

        def _make_mini_toolkit(base: Path) -> Path:
            (base / "references").mkdir(parents=True)
            (base / "library/demo/lib").mkdir(parents=True)
            for fname in ("SKILL.md", "LICENSE", "THIRD_PARTY_NOTICES.md", "credit.md", "references/prompt.md"):
                (base / fname).write_text("ok\n", encoding="utf-8")
            return _write_demo_catalog(base)

        with tempfile.TemporaryDirectory() as tmp:
            tk = _make_mini_toolkit(Path(tmp) / "tk")
            self.assertTrue(svp.toolkit_audit(toolkit_root=tk)["valid"])

            evil = tk / "library/demo/dropper.js"
            evil.write_text("console.log('pwn');\n", encoding="utf-8")
            r = svp.toolkit_audit(toolkit_root=tk)
            self.assertFalse(r["valid"])
            self.assertIn("Disallowed file type", "\n".join(r["errors"]))
            evil.unlink()

            rogue = tk / "references/rogue_gpl.glsl"
            rogue.write_text("// GPL-3.0\nvoid main(){ while(true){} discard; }\n", encoding="utf-8")
            r_rogue = svp.toolkit_audit(toolkit_root=tk)
            self.assertFalse(r_rogue["valid"])
            self.assertIn("outside library/", "\n".join(r_rogue["errors"]))
            rogue.unlink()

            sh = tk / "library/demo/lib/01_clean.glsl"
            orig = sh.read_text(encoding="utf-8")
            for ch in ("\u202e", "\u061c"):
                sh.write_text(orig + f"// hidden {ch} override\n", encoding="utf-8")
                r_bidi = svp.toolkit_audit(toolkit_root=tk)
                self.assertFalse(r_bidi["valid"])
                self.assertIn("Trojan Source", "\n".join(r_bidi["errors"]))

            # WHY(spec): a UTF-8 BOM breaks GLSL ES, where #version 300 es must be the first line.
            sh.write_bytes(b"\xef\xbb\xbf" + orig.encode("utf-8"))
            r_bom = svp.toolkit_audit(toolkit_root=tk)
            self.assertFalse(r_bom["valid"])
            self.assertIn("BOM", "\n".join(r_bom["errors"]))

            sh.write_bytes(b"#version 300 es\n\x00void main(){}\n")
            r_null = svp.toolkit_audit(toolkit_root=tk)
            self.assertFalse(r_null["valid"])
            self.assertIn("Binary null byte", "\n".join(r_null["errors"]))

            sh.write_text(
                "#version 300 es\nprecision highp float;\nuniform float uTime;\n"
                "out vec4 o;\nvoid main(){o=vec4(sin(uTime * 40.0));}\n",
                encoding="utf-8",
            )
            r_strobe = svp.toolkit_audit(toolkit_root=tk)
            self.assertFalse(r_strobe["valid"])
            self.assertIn("PSE ceiling", "\n".join(r_strobe["errors"]))

            cat_file = tk / "catalog.json"
            cat_doc = json.loads(cat_file.read_text(encoding="utf-8"))
            cat_doc["entries"][0]["pse_strobe_advisory_hz"] = [3.7]
            cat_file.write_text(json.dumps(cat_doc), encoding="utf-8")
            r_spoof = svp.toolkit_audit(toolkit_root=tk)
            self.assertFalse(r_spoof["valid"])
            self.assertIn("PSE ceiling", "\n".join(r_spoof["errors"]))

            sh.write_text(orig, encoding="utf-8")
            r_stale_pse = svp.toolkit_audit(toolkit_root=tk)
            self.assertFalse(r_stale_pse["valid"])
            self.assertIn("stale pse_strobe_advisory_hz", "\n".join(r_stale_pse["errors"]))
            del cat_doc["entries"][0]["pse_strobe_advisory_hz"]
            cat_file.write_text(json.dumps(cat_doc), encoding="utf-8")

            extra = tk / "library/demo/lib/02_extra.glsl"
            extra.write_text(orig, encoding="utf-8")
            r_unindexed = svp.toolkit_audit(toolkit_root=tk)
            self.assertFalse(r_unindexed["valid"])
            self.assertIn("Unindexed GLSL file", "\n".join(r_unindexed["errors"]))
            extra.unlink()

            orig_is_symlink = Path.is_symlink

            def _fake_symlink(self_p: Path) -> bool:
                if self_p.name == "01_clean.glsl":
                    return True
                return orig_is_symlink(self_p)

            with mock.patch.object(Path, "is_symlink", _fake_symlink):
                r_sym = svp.toolkit_audit(toolkit_root=tk)
                self.assertFalse(r_sym["valid"])
                self.assertIn("Symlink file prohibited", "\n".join(r_sym["errors"]))
                with self.assertRaises(ValueError):
                    svp._safe_toolkit_file(tk / "library", "demo/lib/01_clean.glsl")

            self.assertTrue(svp.toolkit_audit(toolkit_root=tk)["valid"])

    def test_toolkit_search_and_assemble_contracts_and_security(self) -> None:
        s_flame = svp.toolkit_search("flame", collection="volumes")
        self.assertTrue(s_flame["valid"])
        self.assertEqual(s_flame["matches"][0]["id"], "volumes/14_soot_flame")

        s_wind = svp.toolkit_search("wind", kind="common")
        self.assertTrue(s_wind["valid"])
        self.assertEqual(s_wind["matches"][0]["id"], "common/wind")

        self.assertFalse(svp.toolkit_search("x", collection="nonexistent_col")["valid"])
        self.assertFalse(svp.toolkit_search("x", kind="nonexistent_kind")["valid"])

        a13 = svp.toolkit_assemble("sculpt/13")
        self.assertTrue(a13["valid"])
        self.assertEqual(
            a13["sources"],
            ["sculpt/lib/00_common.glsl", "sculpt/lib/12_facetnoise.glsl", "sculpt/lib/13_chiseledge.glsl"],
        )
        self.assertTrue(a13["source"].startswith("#version 300 es\n"))

        self.assertEqual(
            svp.toolkit_assemble("materials/00_fibre")["sources"],
            ["materials/lib/00_common.glsl", "materials/lib/00_fibre.glsl"],
        )
        self.assertEqual(
            svp.toolkit_assemble("sculpt/00_fibre")["sources"],
            ["sculpt/lib/00_common.glsl", "sculpt/lib/00_fibre.glsl"],
        )

        cf = svp.toolkit_assemble("sculpt/examples/curved_finish")
        self.assertTrue(cf["valid"])
        self.assertEqual(
            cf["sources"],
            [
                "sculpt/lib/23_profile_engrave.glsl",
                "sculpt/operators/cylinder_coating.glsl",
                "sculpt/examples/curved_finish.glsl",
            ],
        )
        ts_default = svp.toolkit_assemble("sculpt/examples/tool_studies")
        self.assertTrue(ts_default["valid"])
        self.assertIn("#define TOOL_STUDY 21", ts_default["source"])
        self.assertEqual(ts_default["sources"][0], "sculpt/lib/00_common.glsl")
        self.assertEqual(ts_default["sources"][-1], "sculpt/examples/tool_studies.glsl")
        self.assertFalse(svp.toolkit_assemble("sculpt/examples/tool_studies", defines=["TOOL_STUDY=99"])["valid"])

        a11 = svp.toolkit_assemble("sculpt/11", glslang_compat=True)
        self.assertTrue(a11["valid"])
        self.assertIn("#define CLAY_STRIPS_LENGTH_FIELD stripLength", a11["source"])

        a21 = svp.toolkit_assemble("sculpt/21", with_example=True)
        self.assertTrue(a21["valid"])
        self.assertTrue(a21["has_main"])
        self.assertIn("#define TOOL_STUDY 21", a21["source"])
        self.assertEqual(a21["sources"][0], "sculpt/lib/00_common.glsl")
        self.assertEqual(a21["sources"][1], "sculpt/lib/16_damgroove.glsl")
        self.assertEqual(a21["sources"][-1], "sculpt/examples/tool_studies.glsl")

        m01 = svp.toolkit_assemble("materials/01")
        self.assertTrue(m01["valid"])
        self.assertEqual(
            m01["sources"],
            ["materials/lib/00_common.glsl", "materials/lib/00_fibre.glsl", "materials/lib/01_feather.glsl"],
        )

        v22 = svp.toolkit_assemble("volumes/22", check="experiments")
        self.assertTrue(v22["valid"])
        self.assertIn("#define STUDY 22", v22["source"])
        self.assertEqual(v22["sources"][-1], "volumes/checks/experiments.glsl")
        self.assertFalse(svp.toolkit_assemble("volumes/21", check="experiments")["valid"])
        self.assertFalse(svp.toolkit_assemble("volumes/checks/experiments")["valid"])
        vexp = svp.toolkit_assemble("volumes/checks/experiments", defines=["STUDY=22"])
        self.assertTrue(vexp["valid"])
        self.assertIn("volumes/lib/22_two_deck_lidar.glsl", vexp["sources"])

        i_cam = svp.toolkit_assemble("interfaces/01", with_example=True)
        self.assertTrue(i_cam["valid"])
        self.assertEqual(
            i_cam["sources"],
            [
                "interfaces/lib/00_common.glsl",
                "interfaces/lib/01_half_filled_tumbler.glsl",
                "interfaces/examples/transport.glsl",
                "interfaces/examples/render.glsl",
            ],
        )
        i_cv = svp.toolkit_assemble("interfaces/01", render_pass="caustic-vert")
        self.assertTrue(i_cv["valid"])
        self.assertEqual(i_cv["stage"], "vert")
        self.assertEqual(i_cv["sources"][-1], "interfaces/examples/receiver.vert.glsl")
        self.assertEqual(svp.toolkit_assemble("interfaces/examples/receiver.vert")["stage"], "vert")

        i_cf = svp.toolkit_assemble("interfaces/01", render_pass="caustic-frag")
        self.assertTrue(i_cf["valid"])
        self.assertEqual(i_cf["sources"], ["interfaces/examples/receiver.frag.glsl"])

        i_ref = svp.toolkit_assemble("interfaces/01", check="reflection")
        self.assertTrue(i_ref["valid"])
        self.assertEqual(i_ref["id"], "interfaces/checks/reflection")
        self.assertIn("void cameraMain()", i_ref["source"])
        self.assertEqual(len(svp.re.findall(r"\bvoid\s+main\s*\(\s*\)", i_ref["source"])), 1)

        self.assertFalse(svp.toolkit_assemble("sculpt/13", check="reflection")["valid"])
        self.assertFalse(svp.toolkit_assemble("interfaces/02", check="tumbler")["valid"])
        self.assertFalse(svp.toolkit_assemble("interfaces/01", with_example=True, check="reflection")["valid"])
        self.assertFalse(svp.toolkit_assemble("interfaces/01", with_example=True, render_pass="caustic-vert")["valid"])

        st = svp.toolkit_assemble("vfx_animated/01", defines=["STUDIO_TEST=1"])
        self.assertTrue(st["valid"])
        st_lines = st["source"].splitlines()
        self.assertEqual(st_lines[0], "#version 300 es")
        self.assertEqual(st_lines[1], "#define STUDIO_TEST 1")

        st_stripped = svp.toolkit_assemble("vfx_animated/01", strip_version=True)
        self.assertTrue(st_stripped["valid"])
        self.assertFalse(st_stripped["source"].startswith("#version"))

        self.assertFalse(svp.toolkit_assemble("../../LICENSE")["valid"])
        self.assertFalse(svp.toolkit_assemble(r"C:\Windows\win.ini")["valid"])
        for bad_def in (
            "BAD\n#include <x>",
            "1BAD=2",
            "FOO=1\u2028#error pwn",
            "FOO=1\x0c#error pwn",
            "FOO=1\x00",
            "FOO=1 // \u202e",
            "FOO=1\\",
            "FOO=1 /*",
        ):
            self.assertFalse(svp.toolkit_assemble("sculpt/13", defines=[bad_def])["valid"], bad_def)
        self.assertFalse(
            svp.toolkit_assemble(
                "sculpt/13",
                output=svp.DEFAULT_TOOLKIT_ROOT / "library" / "overwrite_attempt.glsl",
            )["valid"]
        )

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            self.assertFalse(svp.toolkit_assemble("sculpt/13", output=tmp_dir)["valid"])

            out_path = tmp_dir / "assembled_wind.glsl"
            w_res = svp.toolkit_assemble("common/wind", with_example=True, output=out_path)
            self.assertTrue(w_res["valid"])
            self.assertTrue(out_path.is_file())
            self.assertIn("windDeform", out_path.read_text(encoding="utf-8"))

            no_bin_out = tmp_dir / "no_bin.glsl"
            with mock.patch.object(svp.shutil, "which", return_value=None):
                r_nobin = svp.toolkit_assemble("common/wind", with_example=True, output=no_bin_out, compile_check=True)
            self.assertFalse(r_nobin["valid"])
            self.assertFalse(r_nobin["glslang_checked"])
            self.assertFalse(no_bin_out.exists())

            fail_bin_out = tmp_dir / "fail_bin.glsl"
            fake_fail = subprocess.CompletedProcess(args=["glslangValidator"], returncode=1, stdout="ERROR: 0:5: syntax error", stderr="")
            with mock.patch.object(svp.shutil, "which", return_value="/usr/bin/glslangValidator"), \
                 mock.patch.object(svp.subprocess, "run", return_value=fake_fail):
                r_fail = svp.toolkit_assemble("common/wind", with_example=True, output=fail_bin_out, compile_check=True)
            self.assertFalse(r_fail["valid"])
            self.assertTrue(r_fail["glslang_checked"])
            self.assertIn("syntax error", "\n".join(r_fail["errors"]))
            self.assertFalse(fail_bin_out.exists())

            ok_bin_out = tmp_dir / "ok_bin.glsl"
            fake_ok = subprocess.CompletedProcess(args=["glslangValidator"], returncode=0, stdout="", stderr="")
            with mock.patch.object(svp.shutil, "which", return_value="/usr/bin/glslangValidator"), \
                 mock.patch.object(svp.subprocess, "run", return_value=fake_ok) as m_run:
                r_ok = svp.toolkit_assemble("interfaces/01", render_pass="caustic-vert", output=ok_bin_out, compile_check=True)
            self.assertTrue(r_ok["valid"])
            self.assertTrue(r_ok["glslang_checked"])
            self.assertTrue(ok_bin_out.is_file())
            called_cmd = m_run.call_args[0][0]
            self.assertEqual(called_cmd[:3], ["/usr/bin/glslangValidator", "-S", "vert"])

        buf = io.StringIO()
        with mock.patch("sys.stdout", buf):
            rc = svp.main(["toolkit-assemble", "sculpt/13", "--print-source"])
        self.assertEqual(rc, 0)
        self.assertTrue(buf.getvalue().startswith("#version 300 es\n"))
        self.assertIn("sculpt/lib/13_chiseledge.glsl", buf.getvalue())

    def test_toolkit_audit_markdown_link_and_anchor_validation(self) -> None:
        def _make_doc_toolkit(base: Path) -> Path:
            (base / "references").mkdir(parents=True)
            (base / "library/demo/lib").mkdir(parents=True)
            (base / "LICENSE").write_text("MIT\n", encoding="utf-8")
            (base / "references/prompt.md").write_text("# Prompt\n", encoding="utf-8")
            (base / "THIRD_PARTY_NOTICES.md").write_text(
                "# Notices\n\n"
                "## Alpha — Beta_Item\n\n"
                "## Repeat\n\n"
                "## Repeat\n\n"
                "## Entities &amp; Marks\n\n"
                "## _Emph `code` Wrap_\n\n"
                "## [Ref Heading][ref-h]\n\n"
                "## Cafe\u0301\n\n"
                "Setext Section\n"
                "--------------\n\n"
                '<a id="custom-id"></a>\n\n'
                '<a\n  id="multiline-html-id"></a>\n\n'
                'Use `<a id="fake-code-id"></a>` in examples.\n\n'
                'Set valid="true" and filename="secret" in config.\n\n'
                "\t# Tab Indented Fake Heading\n\n"
                "1. Numbered list item\n"
                "---\n\n"
                "A | B\n"
                "- | -\n"
                "foo | bar\n"
                "---\n\n"
                "> ```\n"
                '> <a id="fake-bq-fence"></a>\n'
                "> [ignored_bq_fence](missing_in_bq_fence.md)\n"
                "> ```\n\n"
                "```markdown\n"
                "## Fenced Heading\n"
                "[ignored](missing_in_fence.md)\n"
                "```\n\n"
                "~~~\n"
                "[ignored_tilde](missing_in_tilde.md)\n"
                "~~~\n\n"
                "<!--\n"
                "## Commented Heading\n"
                "[ignored_comment](missing_in_comment.md)\n"
                '<a href="missing_in_comment.md">ignored</a>\n'
                "-->\n\n"
                "[ref-h]: credit.md\n",
                encoding="utf-8",
            )
            (base / "note(1).md").write_text("# Note 1\n", encoding="utf-8")
            (base / "SKILL.md").write_text(
                "---\n"
                "name: mini-toolkit\n"
                "---\n\n"
                "# Mini Toolkit\n\n"
                "## Local Section\n\n"
                "Valid: [shader](library/demo/lib/01_clean.glsl), "
                "[`01_clean.glsl`](library/demo/lib/01_clean.glsl#L1-L4), "
                "[dir](library/demo/lib), [dir2](library/demo/lib/), "
                "[local](#local-section), "
                "[emdash](THIRD_PARTY_NOTICES.md#alpha--beta_item), "
                "[dup](THIRD_PARTY_NOTICES.md#repeat-1), "
                "[entities](THIRD_PARTY_NOTICES.md#entities--marks), "
                "[emph](THIRD_PARTY_NOTICES.md#emph-code-wrap), "
                "[ref-h](THIRD_PARTY_NOTICES.md#ref-heading), "
                "[nfc](THIRD_PARTY_NOTICES.md#caf%C3%A9), "
                "[setext](THIRD_PARTY_NOTICES.md#setext-section), "
                "[html](THIRD_PARTY_NOTICES.md#custom-id), "
                "[html-ml](THIRD_PARTY_NOTICES.md#multiline-html-id), "
                r"[escaped-parens](note\(1\).md), "
                '<a title="a > b" href="THIRD_PARTY_NOTICES.md#notices">html-link</a>, '
                '[titled](THIRD_PARTY_NOTICES.md "Note (v1)"), '
                "[ext](https://example.com/404), <https://example.com/auto>, [mail](mailto:test@example.com).\n\n"
                "Multi-line [wrapped\nlabel](library/demo/lib/01_clean.glsl).\n\n"
                "Ignored: `[code](missing1.md)`, ``[code2](missing2.md)``, "
                '`<a href="missing_html_code.md">code</a>`, \\[escaped](missing3.md).\n\n'
                "Indented code block:\n\n"
                "    [indented_code](missing_in_indented_code.md)\n\n"
                "[ref-shader]: library/demo/lib/01_clean.glsl\n",
                encoding="utf-8",
            )
            (base / "credit.md").write_text(
                "# Credits\n\n"
                "See [01 clean](library/demo/lib/01_clean.glsl) and [notices](THIRD_PARTY_NOTICES.md#notices).\n",
                encoding="utf-8",
            )
            (base / "library/demo/README.md").write_text(
                "# Demo\n\n"
                "Files in [lib](lib) and credits in [credit.md](../../credit.md#credits).\n",
                encoding="utf-8",
            )
            return _write_demo_catalog(base)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "outside.md").write_text("# Outside\n", encoding="utf-8")
            tk = _make_doc_toolkit(tmp_path / "tk")

            ok = svp.toolkit_audit(toolkit_root=tk)
            self.assertTrue(ok["valid"], ok["errors"])
            self.assertEqual(ok["summary"]["markdown_files_audited"], 6)
            self.assertGreaterEqual(ok["summary"]["markdown_relative_links_checked"], 20)

            credit = tk / "credit.md"
            orig_credit = credit.read_text(encoding="utf-8")
            demo_readme = tk / "library/demo/README.md"
            orig_demo = demo_readme.read_text(encoding="utf-8")

            credit_cases = [
                ("missing library/ prefix", "[bad](demo/lib/01_clean.glsl)", "broken relative markdown link"),
                ("missing same-file anchor", "[bad](#does-not-exist)", "broken markdown anchor"),
                ("missing cross-file anchor", "[bad](THIRD_PARTY_NOTICES.md#nope)", "broken markdown anchor"),
                ("fenced heading not valid anchor", "[bad](THIRD_PARTY_NOTICES.md#fenced-heading)", "broken markdown anchor"),
                ("commented heading not valid anchor", "[bad](THIRD_PARTY_NOTICES.md#commented-heading)", "broken markdown anchor"),
                ("inline-code html id not valid anchor", "[bad](THIRD_PARTY_NOTICES.md#fake-code-id)", "broken markdown anchor"),
                ("non-html valid='true' not anchor", "[bad](THIRD_PARTY_NOTICES.md#true)", "broken markdown anchor"),
                ("non-html filename='secret' not anchor", "[bad](THIRD_PARTY_NOTICES.md#secret)", "broken markdown anchor"),
                ("blockquoted-fence html id not anchor", "[bad](THIRD_PARTY_NOTICES.md#fake-bq-fence)", "broken markdown anchor"),
                ("tab-indented fake heading not anchor", "[bad](THIRD_PARTY_NOTICES.md#tab-indented-fake-heading)", "broken markdown anchor"),
                ("ordered list before --- not setext", "[bad](THIRD_PARTY_NOTICES.md#1-numbered-list-item)", "broken markdown anchor"),
                ("pipeless table before --- not setext", "[bad](THIRD_PARTY_NOTICES.md#foo--bar)", "broken markdown anchor"),
                ("root escape traversal", "[escape](../outside.md)", "escapes toolkit root"),
                ("absolute path", "[abs](/etc/passwd)", "absolute or drive-qualified"),
                ("backslash path", r"[win](library\demo\lib\01_clean.glsl)", "non-portable backslash"),
                ("encoded backslash %5C", "[win-enc](library%5Cdemo/lib/01_clean.glsl)", "non-portable backslash"),
                ("double backslash with balanced parens", r"[bs-paren](note\\(1\\).md)", "non-portable backslash"),
                ("percent-encoded slash %2F", "[enc-slash](library/demo%2Flib/01_clean.glsl)", "percent-encoded path separator"),
                ("percent-encoded dotdot %2e%2e", "[enc-dotdot](library/demo/%2e%2e/%2e%2e/credit.md)", "percent-encoded dot traversal"),
                ("traverse file/..", "[file-up](library/demo/lib/01_clean.glsl/..)", "cannot traverse non-directory"),
                ("traverse file/.", "[file-dot](library/demo/lib/01_clean.glsl/.)", "cannot traverse non-directory"),
                ("double slash path", "[dbl](library//demo/lib/01_clean.glsl)", "malformed empty path segment"),
                ("disallowed file URI", "[file](file:///etc/passwd)", "disallowed URI scheme"),
                ("disallowed js URI", "[xss](javascript:alert(1))", "disallowed URI scheme"),
                ("disallowed autolink file URI", "<file:///etc/passwd>", "disallowed URI scheme"),
                ("empty destination", "[empty]()", "empty markdown link target"),
                ("empty fragment", "[empty-frag](THIRD_PARTY_NOTICES.md#)", "empty anchor fragment"),
                ("query-only link", "[q](?raw=1)", "missing file path"),
                ("query with same-file anchor", "[qf](?raw=1#credits)", "missing file path"),
                ("anchor on directory", "[dir-frag](library/demo/lib#sec)", "cannot target directory"),
                ("bad non-md fragment", "[glsl-frag](library/demo/lib/01_clean.glsl#notaline)", "unsupported anchor fragment"),
                ("zero line anchor #L0", "[l0](library/demo/lib/01_clean.glsl#L0)", "out-of-range line anchor"),
                ("out-of-bounds line anchor #L999", "[l999](library/demo/lib/01_clean.glsl#L999)", "out-of-range line anchor"),
                ("reversed line range #L4-L1", "[lrev](library/demo/lib/01_clean.glsl#L4-L1)", "out-of-range line anchor"),
                ("trailing slash on file", "[slash-file](THIRD_PARTY_NOTICES.md/)", "trailing slash on non-directory"),
                ("case mismatch", "[wrong-case](third_party_notices.md)", "broken relative markdown link"),
                ("broken reference link", "[broken-ref]: library/demo/missing.glsl", "broken relative markdown link"),
                ("broken multiline reference link", "[broken-ml-ref]:\n  library/demo/missing.glsl", "broken relative markdown link"),
                ("broken blockquoted reference link", "> [broken-bq-ref]: library/demo/missing.glsl", "broken relative markdown link"),
                ("broken blockquoted multiline ref", "> [broken-bq-ml]:\n>   library/demo/missing.glsl", "broken relative markdown link"),
                ("broken escaped-bracket ref link", r"[ref \[1\]]: library/demo/missing.glsl", "broken relative markdown link"),
                ("broken multiline link", "[broken\nmultiline](library/demo/missing.glsl)", "broken relative markdown link"),
                ("broken HTML anchor href", '<a href="library/demo/missing.glsl">bad</a>', "broken relative markdown link"),
                ("broken HTML multiline href", '<a\n  href="library/demo/missing.glsl">bad</a>', "broken relative markdown link"),
                ("broken HTML img src", '<img src="missing.png" alt="x">', "broken relative markdown link"),
                ("HTML empty href", '<a href="">empty</a>', "empty markdown link target"),
                ("HTML root escape", '<a href="../outside.md">escape</a>', "escapes toolkit root"),
                ("HTML js URI", '<a href="javascript:alert(1)">xss</a>', "disallowed URI scheme"),
                ("tab-indented fence does not hide links", "\t```\n\n[broken](library/demo/missing.glsl)", "broken relative markdown link"),
                ("unclosed blockquoted fence ends at blank line", "> ```\n> inside\n\n[broken](library/demo/missing.glsl)", "broken relative markdown link"),
                ("indented list continuation still audited", "- item\n    [broken](library/demo/missing.glsl)", "broken relative markdown link"),
            ]
            for label, snippet, expected_err in credit_cases:
                credit.write_text(f"{orig_credit}\n{snippet}\n", encoding="utf-8")
                res = svp.toolkit_audit(toolkit_root=tk)
                self.assertFalse(res["valid"], f"Expected failure for case: {label}")
                self.assertIn(expected_err, "\n".join(res["errors"]), f"Case {label}: {res['errors']}")
            credit.write_text(orig_credit, encoding="utf-8")

            for label, snippet, expected_err in (
                ("omitted parent README", "[series](../README.md#series-i)", "broken relative markdown link"),
                ("nested root escape", "[escape](../../../outside.md)", "escapes toolkit root"),
            ):
                demo_readme.write_text(f"{orig_demo}\n{snippet}\n", encoding="utf-8")
                res = svp.toolkit_audit(toolkit_root=tk)
                self.assertFalse(res["valid"], f"Expected failure for case: {label}")
                self.assertIn(expected_err, "\n".join(res["errors"]), f"Case {label}: {res['errors']}")
            demo_readme.write_text(orig_demo, encoding="utf-8")

            unres_errs, _ = svp._audit_toolkit_markdown_links(
                tk / "library" / "..",
                {"credit.md": orig_credit},
            )
            self.assertEqual(unres_errs, [])

            self.assertEqual(svp._extract_markdown_link_targets("](" * 5000), [])
            self.assertEqual(svp._extract_markdown_link_targets("[](" * 5000), [])
            self.assertEqual(svp._slugify_gfm_heading("` " * 5000), "")

            orig_is_symlink = Path.is_symlink

            def _fake_md_symlink(self_p: Path) -> bool:
                if self_p.name == "THIRD_PARTY_NOTICES.md":
                    return True
                return orig_is_symlink(self_p)

            with mock.patch.object(Path, "is_symlink", _fake_md_symlink):
                link_errs, _ = svp._audit_toolkit_markdown_links(
                    tk.resolve(),
                    {"credit.md": orig_credit},
                )
                self.assertTrue(link_errs)
                self.assertIn("targets symlink", "\n".join(link_errs))

            self.assertTrue(svp.toolkit_audit(toolkit_root=tk)["valid"])

    def test_hlsl_dxc_traps_batch_audit_and_streaming_pse(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertFalse(svp.audit_shader_text("float line = 1.0;\n", name="glass.hlsl")["valid"])
            self.assertFalse(svp.audit_shader_text("half line = 0.5;\n", name="glass.shader")["valid"])
            self.assertFalse(svp.audit_shader_text("int line = 0;\n", name="glass.hlsl")["valid"])
            self.assertTrue(svp.audit_shader_text("#version 300 es\nvoid main(){ float line = 1.0; }\n", name="ok.glsl")["valid"])
            self.assertFalse(svp.audit_shader_text("float v = pow(sin(x), 0.72);\n", name="sinpow.hlsl")["valid"])
            self.assertTrue(svp.audit_shader_text("float v = pow(saturate(sin(x)), 0.72);\n", name="ok1.hlsl")["valid"])
            self.assertTrue(svp.audit_shader_text("float v = pow(clamp(sin(x), 0.0, 1.0), 0.72);\n", name="ok2.hlsl")["valid"])
            self.assertTrue(svp.audit_shader_text("float v = pow(max(0.0, sin(x)), 0.72);\n", name="ok3.hlsl")["valid"])
            bad_hull = '[patchconstantfunc("PatchConst")]\nvoid HS(){}\nPF PatchConst(InputPatch<V,3> p){ if (p[0].x < 0) return zeroPF(); return makePF(); }\n'
            ok_hull = '[patchconstantfunc("PatchConst")]\nvoid HS(){}\nPF PatchConst(InputPatch<V,3> p){ PF o = makePF(); return o; }\n'
            self.assertFalse(svp.audit_shader_text(bad_hull, name="face.hlsl")["valid"])
            self.assertTrue(svp.audit_shader_text(ok_hull, name="face_ok.hlsl")["valid"])
            bdir = root / "batch"
            bdir.mkdir()
            (bdir / "a.hlsl").write_text(ok_hull, encoding="utf-8")
            (bdir / "b.hlsl").write_text("float v = pow(saturate(sin(x)), 0.5);\n", encoding="utf-8")
            self.assertTrue(svp.audit_shader(bdir)["valid"])
            with mock.patch("sys.stdout", new_callable=io.StringIO):
                self.assertEqual(svp.main(["audit-shader", str(bdir)]), 0)
                self.assertEqual(svp.main(["audit-shader", str(bdir / "a.hlsl"), str(bdir / "b.hlsl")]), 0)
            (bdir / "c_bad.hlsl").write_text("float line = 2.0;\n", encoding="utf-8")
            self.assertFalse(svp.audit_shader(bdir)["valid"])
            self.assertTrue(svp.audit_pse_sequence(((0.1 + 0.01 * i, 0.0) for i in range(10)), fps=60.0)["valid"])
            pdir = root / "ppm_seq"
            pdir.mkdir()
            for i in range(60):
                val = 240 if (i // 5) % 2 == 0 else 10
                (pdir / f"f_{i:03d}.ppm").write_bytes(b"P6\n2 2\n255\n" + bytes([val, val, val]) * 4)
            pse = svp.audit_pse_input(pdir, fps=60.0)
            self.assertFalse(pse["valid"])
            self.assertEqual(pse["metrics"]["max_live_decoded_frames"], 2)
            self.assertEqual(pse["metrics"]["formats_detected"], ["ppm_p6"])
            bad_dir = root / "bad_hdr"
            bad_dir.mkdir()
            (bad_dir / "f_000.ppm").write_bytes(b"NOT_A_FRAME_HEADER")
            self.assertFalse(svp.audit_pse_input(bad_dir)["valid"])


if __name__ == "__main__":
    unittest.main()
