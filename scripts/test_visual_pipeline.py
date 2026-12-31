import json
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from scripts import visual_pipeline as vp


def chunk(ctype: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)


def _write_png(path: Path, width: int, height: int, rows_rgba: list[list[tuple[int, int, int, int]]], *, rgb_only: bool = False) -> None:
    color_type = 2 if rgb_only else 6
    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    raw = bytearray()
    for row in rows_rgba:
        raw.append(0)
        for r, g, b, a in row:
            if rgb_only:
                raw.extend((r, g, b))
            else:
                raw.extend((r, g, b, a))
    idat = zlib.compress(bytes(raw))
    path.write_bytes(vp.PNG_SIG + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b""))


class VisualPipelineTests(unittest.TestCase):
    def test_commercial_model_gate_and_pickle_block(self) -> None:
        self.assertTrue(vp.check_visual_model("TRELLIS.2").allowed)
        self.assertTrue(vp.check_visual_model("BiRefNet").allowed)
        self.assertTrue(vp.check_visual_model("Recraft-V3").allowed)
        self.assertTrue(vp.check_visual_model("PixelLab").allowed)
        self.assertTrue(vp.check_visual_model("Rodin-Gen2").allowed)
        self.assertTrue(vp.check_visual_model("hy-3d-3.6").allowed)
        self.assertTrue(vp.check_visual_model("Hunyuan3D 3.6").allowed)
        self.assertTrue(vp.check_visual_model("hy-3d-3.0").allowed)

        self.assertFalse(vp.check_visual_model("FLUX.1 Kontext [dev]").allowed)
        self.assertFalse(vp.check_visual_model("BRIA RMBG 2.0").allowed)
        self.assertFalse(vp.check_visual_model("Hunyuan3D 2.0").allowed)
        self.assertFalse(vp.check_visual_model("Hunyuan3D 2.1").allowed)
        self.assertIn("EU", vp.check_visual_model("Hunyuan3D 2.0").reason)
        self.assertFalse(vp.check_visual_model("UnknownModel-X").allowed)

        self.assertFalse(vp.check_visual_model("CHORD").allowed)
        self.assertFalse(vp.check_visual_model("ubisoft/ubisoft-laforge-chord").allowed)
        self.assertIn("Material Maker CLI", vp.check_visual_model("CHORD").reason)
        self.assertTrue(vp.check_visual_model("material-maker-cli").allowed)
        self.assertTrue(vp.check_visual_model("forma").allowed)
        self.assertTrue(vp.check_visual_model("manifold3d").allowed)
        self.assertEqual(vp.check_visual_model("material-maker-cli").license, "MIT")
        self.assertEqual(vp.check_visual_model("forma").license, "GPL-tool-unrestricted-output")
        self.assertEqual(vp.check_visual_model("manifold3d").license, "Apache-2.0")

        pkl_res = vp.check_visual_model("TRELLIS.2", weight_file="weights.pkl")
        self.assertFalse(pkl_res.allowed)
        self.assertIn("safetensors", pkl_res.reason)

    def test_png_pbr_albedo_pot_contrast_alpha_and_capsule_audits(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rows = [[(42, 46, 52, 255) if y < 8 else (210, 205, 198, 255) for _ in range(16)] for y in range(16)]
            clean_png = root / "albedo.png"
            _write_png(clean_png, 16, 16, rows)
            res = vp.audit_image(clean_png, check_pbr_albedo=True, check_pot=True, check_contrast=True, check_alpha_coverage=True)
            self.assertTrue(res["valid"], res["errors"])
            self.assertGreater(res["metrics"]["p90_p10_luminance_contrast"], 3.0)
            bad_rows = [[(5, 5, 5, 255 if (x == 0 and y == 0) else 0) for x in range(10)] for y in range(10)]
            bad_png = root / "bad_foliage.png"
            _write_png(bad_png, 10, 10, bad_rows)
            bad_res = vp.audit_image(bad_png, check_pbr_albedo=True, check_pot=True, check_alpha_coverage=True)
            self.assertFalse(bad_res["valid"])
            joined = "\n".join(bad_res["errors"])
            self.assertIn("Non-power-of-two", joined)
            self.assertIn("black-crush", joined)
            self.assertIn("overdraw", joined)
            cap_res = vp.audit_image(clean_png, capsule_slot="logo")
            self.assertFalse(cap_res["valid"])
            self.assertIn("1280x720", "\n".join(cap_res["errors"]))

    def test_svg_audit_and_palette_contrast(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            good_svg = root / "icon.svg"
            good_svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="M2 2h20v20H2z"/></svg>', encoding="utf-8")
            self.assertTrue(vp.audit_image(good_svg)["valid"])
            bad_svg = root / "raster_sneak.svg"
            bad_svg.write_text('<svg xmlns="http://www.w3.org/2000/svg"><image href="data:image/png;base64,AAAA"/><script>alert(1)</script></svg>', encoding="utf-8")
            bad_res = vp.audit_image(bad_svg)
            self.assertFalse(bad_res["valid"])
            self.assertEqual(len(bad_res["errors"]), 3)
            pal = vp.audit_palette({
                "contrast_pairs": [{"name": "hud_primary", "fg": "#F0EFEA", "bg": "#1F242C", "kind": "text"}, {"name": "bad_low_contrast", "fg": "#777777", "bg": "#666666", "kind": "text"}],
                "pbr_dielectric_swatches": {"stone": "#807A72", "illegal_black": "#0A0A0A"},
            })
            self.assertFalse(pal["valid"])
            self.assertTrue(pal["pairs"][0]["pass"])
            self.assertFalse(pal["pairs"][1]["pass"])
            self.assertTrue(any("illegal_black" in e for e in pal["errors"]))

    def test_comfy_workflow_provenance_and_verify(self) -> None:
        wf = vp.emit_comfy_workflow("pbr_tile", prompt="mossy granite bricks", seed=7)
        self.assertEqual(wf["nodes"]["7"]["class_type"], "SeamlessTile")
        self.assertEqual(wf["nodes"]["8"]["inputs"]["model"], ["7", 0])
        self.assertEqual(wf["nodes"]["9"]["class_type"], "VAEDecode")
        self.assertEqual(wf["nodes"]["11"]["inputs"]["images"], ["9", 0])
        self.assertTrue(wf["nodes"]["1"]["inputs"]["unet_name"].endswith(".safetensors"))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tex = root / "game/assets/original/textures/stone.png"
            tex.parent.mkdir(parents=True)
            _write_png(tex, 4, 4, [[(120, 120, 120, 255)] * 4 for _ in range(4)])
            with self.assertRaises(ValueError):
                vp.record_visual_provenance(root, asset_id="env:stone_01", asset_path=tex, generator_model="FLUX.1-schnell", studio_mode="human_only")
            rec = vp.record_visual_provenance(root, asset_id="env:stone_01", asset_path=tex, generator_model="FLUX.1-schnell", prompt_text="granite stone PBR", seed=7, c2pa_signed=True, human_authorship_actions=["palette_recolor", "normal_seam_edit"])
            self.assertEqual(rec["model_license"], "Apache-2.0")
            self.assertEqual(vp.verify_visual_provenance(root, require_c2pa=True), [])
            self.assertTrue(any("human_only" in e for e in vp.verify_visual_provenance(root, studio_mode="human_only")))
            ledger = json.loads((root / "game/compliance/human_authorship_ledger.json").read_text(encoding="utf-8"))
            self.assertTrue(ledger["entries"][0]["copyrightable_human_selection_or_edit"])
            tex.write_bytes(b"corrupted")
            self.assertTrue(any("SHA-256 drift" in e for e in vp.verify_visual_provenance(root)))
            sroot = root / "sharded_proj"
            htex = sroot / "game/assets/original/char/hero.png"
            htex.parent.mkdir(parents=True)
            _write_png(htex, 4, 4, [[(120, 120, 120, 255)] * 4 for _ in range(4)])
            srec = vp.record_visual_provenance(sroot, asset_id="char:hero_01", asset_path=htex, generator_model="material-maker-cli", prompt_text="hero armor trim", seed=9, c2pa_signed=True, human_authorship_actions=["uv_unwrap"], shard_role="character_artist")
            self.assertTrue((sroot / "game/assets/provenance/character_artist/char_hero_01.provenance.json").is_file())
            self.assertFalse((sroot / "game/assets/visual_provenance.json").exists())
            self.assertFalse((sroot / "game/compliance/human_authorship_ledger.json").exists())
            self.assertEqual(srec["model_license"], "MIT")
            self.assertEqual(vp.main(["record-provenance", "--project-root", str(sroot), "--asset-id", "env:csg_03", "--asset-path", str(htex), "--generator-model", "manifold3d", "--c2pa-signed", "--shard-role", "environment_artist"]), 0)
            self.assertTrue((sroot / "game/assets/provenance/environment_artist/env_csg_03.provenance.json").is_file())
            self.assertEqual(vp.verify_visual_provenance(sroot, require_c2pa=True), [])
            self.assertTrue(any("human_only" in e for e in vp.verify_visual_provenance(sroot, studio_mode="human_only")))
            (sroot / "game/assets/provenance/environment_artist/single_prop.provenance.json").write_text(json.dumps({**srec, "asset_id": "env:prop_02", "generator_model": "forma"}), encoding="utf-8")
            self.assertEqual(vp.verify_visual_provenance(sroot, require_c2pa=True), [])
            htex.write_bytes(b"drift")
            self.assertTrue(any("SHA-256 drift" in e for e in vp.verify_visual_provenance(sroot)))

    def test_png_palette_trns_16bit_svg_onload_and_separator_normalization(self) -> None:
        self.assertFalse(vp.check_visual_model("FLUX.1_dev").allowed)
        self.assertFalse(vp.check_visual_model("BRIA_RMBG_2.0").allowed)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ihdr = struct.pack(">IIBBBBB", 4, 4, 8, 3, 0, 0, 0)
            plte = bytes([0, 0, 0, 120, 130, 140])
            trns = bytes([0, 255])
            raw_idx = bytearray()
            for y in range(4):
                raw_idx.append(0)
                raw_idx.extend([1, 1, 0, 0])
            pal_png = root / "indexed_alpha.png"
            pal_png.write_bytes(vp.PNG_SIG + chunk(b"IHDR", ihdr) + chunk(b"PLTE", plte) + chunk(b"tRNS", trns) + chunk(b"IDAT", zlib.compress(bytes(raw_idx))) + chunk(b"IEND", b""))
            dec = vp.decode_png(pal_png)
            self.assertTrue(dec["has_alpha"])
            rep = vp.audit_image(pal_png, check_alpha_coverage=True, min_alpha_coverage=0.4)
            self.assertTrue(rep["valid"], rep["errors"])
            self.assertAlmostEqual(rep["metrics"]["opaque_coverage"], 0.5, places=3)

            ihdr16 = struct.pack(">IIBBBBB", 2, 2, 16, 2, 0, 0, 0)
            raw16 = bytearray()
            for _ in range(2):
                raw16.append(0)
                for _ in range(2):
                    raw16.extend(struct.pack(">HHH", 128 << 8, 128 << 8, 128 << 8))
            png16 = root / "rgb16.png"
            png16.write_bytes(vp.PNG_SIG + chunk(b"IHDR", ihdr16) + chunk(b"IDAT", zlib.compress(bytes(raw16))) + chunk(b"IEND", b""))
            dec16 = vp.decode_png(png16)
            self.assertEqual(dec16["bit_depth"], 16)
            self.assertEqual(dec16["pixels"][0], (128, 128, 128, 255))

            xss_svg = root / "xss.svg"
            xss_svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10" onload="evil()"><rect width="10" height="10"/></svg>', encoding="utf-8")
            self.assertFalse(vp.audit_image(xss_svg)["valid"])

    def test_vram_preflight_and_indemnified_commercial_apis(self) -> None:
        for ok_api in ("adobe-firefly", "Adobe Firefly", "nvidia-edify", "NVIDIA Edify", "bria-commercial"):
            res = vp.check_visual_model(ok_api)
            self.assertTrue(res.allowed, f"Expected {ok_api} allowed")
            self.assertIn("Indemnified", res.license)
        self.assertFalse(vp.check_visual_model("bria-rmbg-2.0").allowed)
        self.assertFalse(vp.check_visual_model("BRIA RMBG 2.0").allowed)

        hy_blocked = vp.check_visual_model("hy-motion-1.0")
        self.assertFalse(hy_blocked.allowed)
        self.assertIn("EU", hy_blocked.reason)
        self.assertIn("24 GB VRAM", hy_blocked.reason)

        kimodo_ok = vp.check_visual_model("kimodo-soma", local_vram_gb=16)
        self.assertTrue(kimodo_ok.allowed)
        self.assertEqual(kimodo_ok.min_vram_gb, 3)

        uni16 = vp.check_visual_model("unirig", local_vram_gb=16)
        self.assertTrue(uni16.allowed)
        self.assertEqual(uni16.min_vram_gb, 8)
        self.assertTrue(uni16.fits_local_vram)
        self.assertFalse(uni16.cloud_offload_required)

        uni4 = vp.check_visual_model("unirig", local_vram_gb=4)
        self.assertFalse(uni4.allowed)
        self.assertFalse(uni4.fits_local_vram)

    def test_audit_cube_lut_valid_and_failure_modes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            valid_lines = [
                'TITLE "Studio Neutral 2"',
                "LUT_3D_SIZE 2",
                "DOMAIN_MIN 0.0 0.0 0.0",
                "DOMAIN_MAX 1.0 1.0 1.0",
                "0.0 0.0 0.0",
                "1.0 0.0 0.0",
                "0.0 1.0 0.0",
                "1.0 1.0 0.0",
                "0.0 0.0 1.0",
                "1.0 0.0 1.0",
                "0.0 1.0 1.0",
                "1.0 1.0 1.0",
            ]
            good_lut = root / "good.cube"
            good_lut.write_text("\n".join(valid_lines) + "\n", encoding="utf-8")
            rep = vp.audit_cube_lut(good_lut)
            self.assertTrue(rep["valid"], rep["errors"])
            self.assertEqual(rep["metrics"]["lut_3d_size"], 2)
            self.assertEqual(rep["metrics"]["actual_entries"], 8)

            trunc_lut = root / "trunc.cube"
            trunc_lut.write_text("\n".join(valid_lines[:-1]) + "\n", encoding="utf-8")
            t_rep = vp.audit_cube_lut(trunc_lut)
            self.assertFalse(t_rep["valid"])
            self.assertIn("expected 8", "\n".join(t_rep["errors"]))

            bad_lut = root / "nan_ood.cube"
            bad_lines = list(valid_lines)
            bad_lines[5] = "NaN 0.0 0.0"
            bad_lines[6] = "0.0 1.5 0.0"
            bad_lut.write_text("\n".join(bad_lines) + "\n", encoding="utf-8")
            b_rep = vp.audit_cube_lut(bad_lut)
            self.assertFalse(b_rep["valid"])
            joined = "\n".join(b_rep["errors"])
            self.assertIn("NaN/Inf", joined)
            self.assertIn("outside DOMAIN_MIN", joined)

            huge_lut = root / "bad_size.cube"
            huge_lut.write_text("LUT_3D_SIZE 66\n0.0 0.0 0.0\n", encoding="utf-8")
            h_rep = vp.audit_cube_lut(huge_lut)
            self.assertFalse(h_rep["valid"])
            self.assertIn("outside valid range", "\n".join(h_rep["errors"]))

    def test_audit_sprite_alpha_palette_mixels_and_wang_edges(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            c1 = (40, 80, 120, 255)
            c2 = (200, 160, 60, 255)
            tr = (0, 0, 0, 0)
            clean_rows = [
                [c1, c1, c2, c2],
                [c1, c1, c2, c2],
                [tr, tr, c2, c2],
                [tr, tr, c2, c2],
            ]
            clean_png = root / "clean_sprite.png"
            _write_png(clean_png, 4, 4, clean_rows)
            rep = vp.audit_sprite(clean_png, max_colors=2, pixel_scale=2)
            self.assertTrue(rep["valid"], rep["errors"])
            self.assertEqual(rep["metrics"]["unique_visible_colors"], 2)
            self.assertEqual(rep["metrics"]["mixel_blocks"], 0)

            bad_rows = [list(r) for r in clean_rows]
            bad_rows[0][1] = (90, 90, 90, 128)
            bad_png = root / "bad_sprite.png"
            _write_png(bad_png, 4, 4, bad_rows)
            b_rep = vp.audit_sprite(bad_png, max_colors=2, pixel_scale=2)
            self.assertFalse(b_rep["valid"])
            joined = "\n".join(b_rep["errors"])
            self.assertIn("fringe", joined)
            self.assertIn("Palette cap", joined)
            self.assertIn("Mixel", joined)

            soft_rep = vp.audit_sprite(bad_png, allow_soft_alpha=True, max_colors=4)
            self.assertTrue(soft_rep["valid"], soft_rep["errors"])

            grass = (60, 160, 60, 255)
            dirt = (140, 100, 60, 255)
            t_rows = [
                [dirt, dirt, dirt, grass, grass, dirt, dirt, dirt]
                for _ in range(4)
            ]
            wang_png = root / "wang_ok.png"
            _write_png(wang_png, 8, 4, t_rows)
            wang_spec = {"tile_size": 4, "tiles": [{"index": 0, "N": 10, "E": 2, "S": 10, "W": 0}, {"index": 1, "N": 20, "E": 0, "S": 20, "W": 2}]}
            wang_json = root / "wang.json"
            wang_json.write_text(json.dumps(wang_spec), encoding="utf-8")
            w_ok = vp.audit_sprite(wang_png, tile_size=4, wang_edges=wang_json)
            self.assertTrue(w_ok["valid"], w_ok["errors"])
            self.assertGreaterEqual(w_ok["metrics"]["wang_seams_checked"], 4)

            t_rows_bad = [list(r) for r in t_rows]
            t_rows_bad[2][4] = (255, 0, 255, 255)
            wang_bad_png = root / "wang_bad.png"
            _write_png(wang_bad_png, 8, 4, t_rows_bad)
            w_bad = vp.audit_sprite(wang_bad_png, tile_size=4, wang_edges=wang_json)
            self.assertFalse(w_bad["valid"])
            self.assertIn("Wang border-parity mismatch", "\n".join(w_bad["errors"]))

            empty_wang = root / "wang_empty.json"
            empty_wang.write_text("{}", encoding="utf-8")
            w_empty = vp.audit_sprite(wang_png, tile_size=4, wang_edges=empty_wang)
            self.assertFalse(w_empty["valid"])
            self.assertIn("zero checkable tile seams", "\n".join(w_empty["errors"]))

            self.assertFalse(vp.check_visual_model("unirig", local_vram_gb=0).allowed)
            self.assertFalse(vp.check_visual_model("unirig", local_vram_gb=float("nan")).allowed)
            self.assertFalse(vp.check_visual_model("TRELLIS.2", weight_file="weights.pkl ").allowed)

    def test_audit_silhouette_iou_align_bbox_and_edge_cases(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def rect_rows(w: int, h: int, x0: int, y0: int, x1: int, y1: int, fg, bg):
                return [[fg if (x0 <= x <= x1 and y0 <= y <= y1) else bg for x in range(w)] for y in range(h)]

            render_rgba = root / "render_front.png"
            concept_rgb = root / "concept_front.png"
            _write_png(render_rgba, 32, 32, rect_rows(32, 32, 10, 4, 21, 27, (40, 40, 40, 255), (0, 0, 0, 0)))
            _write_png(concept_rgb, 32, 32, rect_rows(32, 32, 10, 4, 21, 27, (30, 35, 40, 255), (250, 250, 250, 255)), rgb_only=True)
            exact = vp.audit_silhouette(render_rgba, concept_rgb, min_iou=0.90)
            self.assertTrue(exact["valid"], exact["errors"])
            self.assertEqual(exact["metrics"]["iou"], 1.0)
            self.assertEqual(exact["metrics"]["dice"], 1.0)
            self.assertEqual(exact["metrics"]["candidate_mask_mode"], "alpha")
            self.assertEqual(exact["metrics"]["reference_mask_mode"], "bg")
            blockin = root / "blockin.png"
            _write_png(blockin, 32, 32, rect_rows(32, 32, 13, 8, 18, 22, (40, 40, 40, 255), (0, 0, 0, 0)))
            low = vp.audit_silhouette(blockin, concept_rgb, min_iou=0.85)
            self.assertFalse(low["valid"])
            self.assertLess(low["metrics"]["iou"], 0.5)
            self.assertIn("below minimum threshold", "\n".join(low["errors"]))

            shifted_scaled = root / "shifted_scaled.png"
            _write_png(shifted_scaled, 64, 64, rect_rows(64, 64, 2, 2, 7, 13, (255, 255, 255, 255), (0, 0, 0, 255)), rgb_only=True)
            raw_shift = vp.audit_silhouette(shifted_scaled, concept_rgb, min_iou=0.85, align_bbox=False, grid_size=64)
            self.assertFalse(raw_shift["valid"])
            self.assertTrue(any("dimensions differ" in w for w in raw_shift["warnings"]))
            aligned = vp.audit_silhouette(shifted_scaled, concept_rgb, min_iou=0.95, align_bbox=True, grid_size=64)
            self.assertTrue(aligned["valid"], aligned["errors"])
            self.assertGreaterEqual(aligned["metrics"]["iou"], 0.99)

            wide_box = root / "wide_box.png"
            _write_png(wide_box, 32, 32, rect_rows(32, 32, 4, 13, 27, 18, (40, 40, 40, 255), (0, 0, 0, 0)))
            distorted = vp.audit_silhouette(wide_box, concept_rgb, min_iou=0.85, align_bbox=True, grid_size=64)
            self.assertFalse(distorted["valid"])
            self.assertLess(distorted["metrics"]["iou"], 0.35)
            self.assertGreater(distorted["metrics"]["aspect_ratio_delta"], 0.8)

            luma_res = vp.audit_silhouette(shifted_scaled, concept_rgb, min_iou=0.95, mask_mode="luma", align_bbox=True, grid_size=64)
            self.assertTrue(luma_res["valid"], luma_res["errors"])
            self.assertEqual(luma_res["metrics"]["candidate_mask_mode"], "luma")

            empty_png = root / "empty.png"
            _write_png(empty_png, 16, 16, [[(x * 16 % 256, y * 16 % 256, 128, 0) for x in range(16)] for y in range(16)])
            empty_res = vp.audit_silhouette(empty_png, concept_rgb)
            self.assertFalse(empty_res["valid"])
            self.assertEqual(empty_res["metrics"]["candidate_mask_mode"], "alpha")
            self.assertIn("empty foreground silhouette (mode=alpha)", "\n".join(empty_res["errors"]))

            valid_ihdr = chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 2, 8, 6, 0, 0, 0))
            valid_iend = chunk(b"IEND", b"")
            for bad_name, bad_bytes in (
                ("corrupt.png", b"not a png"),
                ("trunc_ihdr.png", vp.PNG_SIG + chunk(b"IHDR", b"\x00\x01\x02")),
                ("bad_zlib.png", vp.PNG_SIG + valid_ihdr + chunk(b"IDAT", b"not-zlib") + valid_iend),
                ("short_idat.png", vp.PNG_SIG + valid_ihdr + chunk(b"IDAT", zlib.compress(b"\x00\x00")) + valid_iend),
                ("bad_filter.png", vp.PNG_SIG + valid_ihdr + chunk(b"IDAT", zlib.compress(b"\x09" + b"\x00" * 17)) + valid_iend),
            ):
                bad_p = root / bad_name
                bad_p.write_bytes(bad_bytes)
                bad_res = vp.audit_silhouette(bad_p, concept_rgb)
                self.assertFalse(bad_res["valid"], bad_name)
                self.assertTrue(any("Failed to decode candidate PNG" in e for e in bad_res["errors"]), bad_res)

            self.assertFalse(vp.audit_silhouette(root / "missing.png", concept_rgb)["valid"])
            self.assertFalse(vp.audit_silhouette(render_rgba, concept_rgb, min_iou=1.5)["valid"])
            self.assertFalse(vp.audit_silhouette(render_rgba, concept_rgb, min_iou=float("nan"))["valid"])
            self.assertFalse(vp.audit_silhouette(render_rgba, concept_rgb, grid_size=2)["valid"])

            thin_spear = root / "thin_spear.png"
            _write_png(thin_spear, 32, 220, rect_rows(32, 220, 15, 10, 15, 209, (255, 255, 255, 255), (0, 0, 0, 0)))
            thin_self = vp.audit_silhouette(thin_spear, thin_spear, min_iou=0.99, align_bbox=True, grid_size=128)
            self.assertTrue(thin_self["valid"], thin_self["errors"])
            self.assertEqual(thin_self["metrics"]["iou"], 1.0)
            thick_pillar = root / "thick_pillar.png"
            _write_png(thick_pillar, 32, 220, rect_rows(32, 220, 6, 10, 25, 209, (255, 255, 255, 255), (0, 0, 0, 0)))
            thin_vs_thick = vp.audit_silhouette(thin_spear, thick_pillar, min_iou=0.50, align_bbox=True, grid_size=128)
            self.assertFalse(thin_vs_thick["valid"])
            self.assertLess(thin_vs_thick["metrics"]["iou"], 0.25)

            narrow_canvas = root / "narrow_canvas.png"
            square_canvas = root / "square_canvas.png"
            _write_png(narrow_canvas, 16, 32, rect_rows(16, 32, 4, 0, 11, 31, (50, 50, 50, 255), (0, 0, 0, 0)))
            _write_png(square_canvas, 32, 32, rect_rows(32, 32, 8, 0, 23, 31, (50, 50, 50, 255), (0, 0, 0, 0)))
            cross_ar = vp.audit_silhouette(narrow_canvas, square_canvas, min_iou=0.85, align_bbox=False, grid_size=64)
            self.assertFalse(cross_ar["valid"])
            self.assertAlmostEqual(cross_ar["metrics"]["iou"], 0.5, places=2)

            c32 = root / "c32.png"
            c64 = root / "c64.png"
            _write_png(c32, 32, 32, rect_rows(32, 32, 8, 8, 23, 23, (50, 50, 50, 255), (0, 0, 0, 0)))
            _write_png(c64, 64, 64, rect_rows(64, 64, 16, 16, 47, 47, (50, 50, 50, 255), (0, 0, 0, 0)))
            centered_res = vp.audit_silhouette(c32, c64, min_iou=0.99, grid_size=64)
            self.assertTrue(centered_res["valid"], centered_res["errors"])
            self.assertEqual(centered_res["metrics"]["centroid_offset_norm"], 0.0)

            lineart_rows = [
                [(20, 20, 20, 255) if ((x in (10, 21) and 4 <= y <= 27) or (y in (4, 27) and 10 <= x <= 21)) else (255, 255, 255, 255) for x in range(32)]
                for y in range(32)
            ]
            lineart_png = root / "concept_lineart.png"
            _write_png(lineart_png, 32, 32, lineart_rows, rgb_only=True)
            unfilled = vp.audit_silhouette(render_rgba, lineart_png, min_iou=0.85, fill_holes=False)
            self.assertFalse(unfilled["valid"])
            filled = vp.audit_silhouette(render_rgba, lineart_png, min_iou=0.95, fill_holes=True)
            self.assertTrue(filled["valid"], filled["errors"])
            self.assertEqual(filled["metrics"]["iou"], 1.0)
            self.assertTrue(filled["metrics"]["fill_holes"])

            self.assertEqual(vp.main(["audit-silhouette", str(render_rgba), str(concept_rgb), "--min-iou", "0.90"]), 0)
            self.assertEqual(vp.main(["audit-silhouette", str(render_rgba), str(lineart_png), "--min-iou", "0.95", "--fill-holes"]), 0)
            self.assertEqual(vp.main(["audit-silhouette", str(blockin), str(concept_rgb), "--min-iou", "0.85"]), 1)

    def test_extract_grading_defect_flags_and_emit_flag(self) -> None:
        self.assertEqual(
            vp.extract_grading_defect_flags({"format": "png", "valid": False, "errors": ["PBR albedo black-crush violation"], "metrics": {"pbr_crushed_pct": 12.0}}),
            ["baked_lighting_in_albedo"],
        )
        self.assertEqual(
            vp.extract_grading_defect_flags({"format": "silhouette_iou", "valid": False, "errors": ["Silhouette IoU below"], "metrics": {"iou": 0.42}}),
            ["silhouette_mismatch"],
        )
        self.assertEqual(vp.extract_grading_defect_flags({"format": "silhouette_iou", "valid": True, "errors": [], "metrics": {"iou": 0.92}}), [])

    def test_ciede2000_integral_ssim_and_complexion_parity(self) -> None:
        self.assertAlmostEqual(vp.ciede2000_lab((50.0, 2.6772, -79.7751), (50.0, 0.0, -82.7485)), 2.0425, places=3)
        self.assertEqual(vp.ciede2000_rgb((120, 90, 75), (120, 90, 75)), 0.0)
        self.assertGreater(vp.ciede2000_rgb((232, 200, 182), (185, 72, 92)), 6.0)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sharp = [[(40, 40, 40, 255) if ((x + y) % 2 == 0) else (220, 220, 220, 255) for x in range(28)] for y in range(28)]
            blurred = [[(130, 130, 130, 255) if (10 <= x < 18 and 10 <= y < 18) else sharp[y][x] for x in range(28)] for y in range(28)]
            ref_p, cand_p = root / "sharp.png", root / "local_blur.png"
            _write_png(ref_p, 28, 28, sharp)
            _write_png(cand_p, 28, 28, blurred)
            self.assertTrue(vp.audit_image(ref_p, ssim_reference=ref_p, min_window_ssim=0.99)["valid"])
            local_rep = vp.audit_image(cand_p, ssim_reference=ref_p, min_integral_ssim=0.50, min_window_ssim=0.80)
            self.assertFalse(local_rep["valid"])
            self.assertLess(local_rep["metrics"]["integral_ssim"]["min_ssim"], 0.5)
            self.assertIn("Localized blur", "\n".join(local_rep["errors"]))
            self.assertEqual(vp.main(["audit-integral-ssim", str(ref_p), str(ref_p), "--min-window-ssim", "0.99"]), 0)
            self.assertEqual(vp.main(["audit-integral-ssim", str(cand_p), str(ref_p), "--min-ssim", "0.50", "--min-window-ssim", "0.80"]), 1)
            ok_pairs = [
                {"name": "pale_sub", "complexion": "pale", "bare": "#EBD0BE", "applied": "#B4485E"},
                {"name": "deep_sub", "complexion": "deep", "bare": "#4C3226", "applied": "#C85A6B"},
            ]
            self.assertTrue(vp.audit_complexion_contrast_parity(ok_pairs, mode="closeup")["valid"])
            self.assertTrue(vp.audit_palette({"complexion_parity_pairs": ok_pairs, "complexion_parity_mode": "world"})["valid"])
            weak_deep = [ok_pairs[0], {"name": "deep_low", "complexion": "deep", "bare": "#4C3226", "applied": "#523629"}]
            self.assertFalse(vp.audit_complexion_contrast_parity(weak_deep, mode="closeup")["valid"])
            self.assertFalse(vp.audit_complexion_contrast_parity([ok_pairs[0]], mode="world")["valid"])
            spec_p = root / "parity.json"
            spec_p.write_text(json.dumps({"mode": "closeup", "complexion_parity_pairs": ok_pairs}), encoding="utf-8")
            self.assertEqual(vp.main(["audit-color-parity", str(spec_p)]), 0)
            spec_p.write_text(json.dumps({"mode": "closeup", "complexion_parity_pairs": weak_deep}), encoding="utf-8")
            self.assertEqual(vp.main(["audit-color-parity", str(spec_p)]), 1)


if __name__ == "__main__":
    unittest.main()
