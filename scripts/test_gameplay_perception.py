from __future__ import annotations
import hashlib, io, json, struct, subprocess, sys, unittest, zlib
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))
from scripts import gameplay_perception as gp, perception_io as pio, skill_routing as sr, studio_orchestrator as so
HUD_ROI, DIGIT_ROI = (8, 6, 50, 10), (62, 6, 10, 10)
FILL_RGB, BG_RGB, INK_RGB = (220, 40, 40), (20, 24, 32), (255, 255, 255)
def _png_chunk(kind: bytes, payload: bytes) -> bytes:
    crc = zlib.crc32(kind + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", crc)
def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c; pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
def _write_png(
    path: Path, width: int, height: int, pixels: list[tuple[int, int, int, int]],
    *, color_type: int = 6, filt: int = 0, pre_idat: bytes = b"", post_idat: bytes = b"",
) -> Path:
    bpp = {0: 1, 2: 3, 4: 2, 6: 4}[color_type]
    stride, prev, rows = width * bpp, bytearray(width * bpp), bytearray()
    for y in range(height):
        row = bytearray()
        for r, g, b, a in pixels[y * width : (y + 1) * width]:
            row.extend((r, g, b, a) if bpp == 4 else ((r, g, b) if bpp == 3 else ((r, a) if bpp == 2 else (r,))))
        rows.append(filt)
        if filt == 0: rows.extend(row)
        elif filt == 1: rows.extend((row[i] - (row[i - bpp] if i >= bpp else 0)) & 0xFF for i in range(stride))
        elif filt == 2: rows.extend((row[i] - prev[i]) & 0xFF for i in range(stride))
        elif filt == 3:
            rows.extend((row[i] - (((row[i - bpp] if i >= bpp else 0) + prev[i]) >> 1)) & 0xFF for i in range(stride))
        elif filt == 4:
            rows.extend((row[i] - _paeth(row[i - bpp] if i >= bpp else 0, prev[i],
                                         prev[i - bpp] if i >= bpp else 0)) & 0xFF for i in range(stride))
        prev = row
    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    idat = _png_chunk(b"IDAT", zlib.compress(bytes(rows)))
    path.write_bytes(gp.PNG_SIG + _png_chunk(b"IHDR", ihdr) + pre_idat + idat + post_idat + _png_chunk(b"IEND", b""))
    return path
def _write_ppm_p3(path: Path, width: int, height: int, pixels: list[tuple[int, int, int, int]]) -> Path:
    body = " ".join(f"{r} {g} {b}" for r, g, b, _ in pixels)
    path.write_text(f"P3\n{width} {height}\n255\n{body}\n", encoding="ascii")
    return path
def _make_hud_pixels(
    hp_ratio: float, *, width: int = 80, height: int = 24,
    bg: tuple[int, int, int] = BG_RGB, digit_active_px: int = 0,
) -> list[tuple[int, int, int, int]]:
    pixels = [(*bg, 255)] * (width * height)
    rx, ry, rw, rh = HUD_ROI
    for y in range(ry, ry + rh):
        for x in range(rx, rx + round(rw * hp_ratio)): pixels[y * width + x] = (*FILL_RGB, 255)
    dx, dy, dw, dh = DIGIT_ROI; drawn = 0
    for y in range(dy, dy + dh):
        for x in range(dx, dx + dw):
            if drawn < digit_active_px: pixels[y * width + x] = (*INK_RGB, 255); drawn += 1
    return pixels
def _run_cli(argv: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    with redirect_stdout(buf): code = gp.main(argv)
    return code, buf.getvalue()
def _cli_json(argv: list[str]) -> tuple[int, dict]:
    code, out = _run_cli(argv)
    return code, json.loads(out)
def _mk_steps(rows: list[tuple]) -> dict:
    return {"steps": [{"step": i, "action": a, "progress_made": p, **kw} for i, (a, p, kw) in enumerate(rows)]}

class GameplayPerceptionTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = TemporaryDirectory(prefix="astra-gp-test-")
        self.addCleanup(tmp.cleanup); self.tmp = Path(tmp.name)
    def _write_json(self, name: str, payload: dict) -> Path:
        path = self.tmp / name; path.write_text(json.dumps(payload, indent=2), encoding="utf-8"); return path
    def test_potion_stale_hud_detected_despite_valid_hp_math(self) -> None:
        frame_ppm, frame_png = self.tmp / "stale_potion.ppm", self.tmp / "stale_potion.png"
        pixels = _make_hud_pixels(0.40)
        gp.write_ppm_p6(frame_ppm, 80, 24, pixels); _write_png(frame_png, 80, 24, pixels)
        state = {"hp": 85, "max_hp": 100, "hp_ratio": 0.85, "hud_roi": list(HUD_ROI), "fill_rgb": list(FILL_RGB)}
        state_path = self._write_json("potion_state.json", state)
        for frame_path in (frame_ppm, frame_png):
            res = gp.audit_hud_parity(frame_path, state_path)
            self.assertEqual((res["valid"], res["verdict"], res["tolerance"]),
                             (False, "FAIL", gp.DEFAULT_HUD_PARITY_TOLERANCE))
            self.assertIn("stale_hud_visual_mismatch", res["defect_flags"])
            self.assertAlmostEqual(res["observed_fill"], 0.40, places=2)
            self.assertAlmostEqual(res["expected_ratio"], 0.85, places=2)
            self.assertGreater(res["delta"], gp.DEFAULT_HUD_PARITY_TOLERANCE)
            code, payload = _cli_json(["audit-hud-parity", "--frame", str(frame_path), "--state", str(state_path)])
            self.assertEqual((code, payload["valid"]), (1, False))
            self.assertIn("stale_hud_visual_mismatch", payload["defect_flags"])
    def test_matching_hud_parity_png_ppm_p6_and_p3_pass(self) -> None:
        pixels = _make_hud_pixels(0.76)
        p_png = _write_png(self.tmp / "ok.png", 80, 24, pixels)
        p_p6 = self.tmp / "ok_p6.ppm"; gp.write_ppm_p6(p_p6, 80, 24, pixels)
        p_p3 = _write_ppm_p3(self.tmp / "ok_p3.ppm", 80, 24, pixels)
        state_path = self._write_json("ok_state.json", {"hp_ratio": 0.76})
        roi_csv, rgb_csv = ",".join(map(str, HUD_ROI)), ",".join(map(str, FILL_RGB))
        for frame_path in (p_png, p_p6, p_p3):
            exp_sha = hashlib.sha256(frame_path.read_bytes()).hexdigest()
            loaded = gp.load_frame(frame_path)
            self.assertEqual((loaded["frame_sha256"], gp.validate_img_dict(loaded)["frame_sha256"]), (exp_sha, exp_sha))
            code, p = _cli_json(["audit-hud-parity", "--frame", str(frame_path), "--state", str(state_path),
                                 "--roi", roi_csv, "--fill-rgb", rgb_csv])
            self.assertEqual((code, p["valid"], p["verdict"], p["defect_flags"], p["frame_sha256"]),
                             (0, True, "PASS", [], exp_sha))
            self.assertAlmostEqual(p["observed_fill"], 0.76, places=2)
        proc = subprocess.run(
            [sys.executable, "-B", str(ROOT / "scripts" / "gameplay_perception.py"), "audit-hud-parity",
             "--frame", str(p_png), "--state", str(state_path), "--roi", roi_csv, "--fill-rgb", rgb_csv],
            cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr); self.assertTrue(json.loads(proc.stdout)["valid"])
    def test_png_filters_0_to_4_rgb_rgba_and_ppm_integrity(self) -> None:
        w, h = 7, 5
        rgba_px = [((x * 37 + y * 53) % 256, (x * 19 + y * 71) % 256, (x * 83 + y * 29) % 256, (200 + x * 7) % 256)
                   for y in range(h) for x in range(w)]
        rgb_exp = [(r, g, b, 255) for r, g, b, _ in rgba_px]
        for ct, exp in ((2, rgb_exp), (6, rgba_px)):
            for flt in range(5):
                p = _write_png(self.tmp / f"f_ct{ct}_fl{flt}.png", w, h, rgba_px, color_type=ct, filt=flt)
                dec = gp.load_frame(p)
                self.assertEqual((dec["width"], dec["height"], dec["pixels"]), (w, h, exp), f"ct={ct} flt={flt}")
        p6 = self.tmp / "grad_p6.ppm"; gp.write_ppm_p6(p6, w, h, rgb_exp)
        self.assertEqual(gp.load_frame(p6)["pixels"], rgb_exp)
        self.assertEqual(gp.load_frame(_write_ppm_p3(self.tmp / "grad_p3.ppm", w, h, rgb_exp))["pixels"], rgb_exp)
        st = self._write_json("tiny_st.json", {"hp_ratio": 0.5, "hud_roi": [0, 0, 1, 1]})
        for name, raw in (("ppm_maxval.ppm", b"P6\n1 1\n65535\n\x00\x01\x00\x02\x00\x03"),
                          ("ppm_p6_extra.ppm", b"P6\n1 1\n255\n\x01\x02\x03\x04"),
                          ("ppm_p3_neg.ppm", b"P3\n1 1\n255\n-1 2 3\n")):
            bp = self.tmp / name; bp.write_bytes(raw)
            code, p = _cli_json(["audit-hud-parity", "--frame", str(bp), "--state", str(st)])
            self.assertEqual((code, p["verdict"]), (1, "FAIL"), name)
    def test_png_trns_transparency_and_unknown_critical_chunks(self) -> None:
        red, bg = (*FILL_RGB, 255), (*BG_RGB, 255)
        bar_px = [red, red, bg, bg, red, red, bg, bg]
        trns_rgb = _png_chunk(b"tRNS", struct.pack(">HHH", *FILL_RGB))
        p_trns = _write_png(self.tmp / "trns_rgb.png", 4, 2, bar_px, color_type=2, pre_idat=trns_rgb)
        dec = gp.load_frame(p_trns)
        self.assertEqual((dec["pixels"][0], dec["pixels"][2]), ((*FILL_RGB, 0), (*BG_RGB, 255)))
        st = self._write_json("trns_st.json", {"hp_ratio": 0.5, "hud_roi": [0, 0, 4, 2], "fill_rgb": list(FILL_RGB)})
        res = gp.audit_hud_parity(p_trns, st)
        c_tr, p_tr = _cli_json(["audit-hud-parity", "--frame", str(p_trns), "--state", str(st)])
        self.assertEqual((res["valid"], res["verdict"], res["observed_fill"], c_tr, p_tr["observed_fill"]),
                         (False, "FAIL", 0.0, 1, 0.0))
        self.assertIn("stale_hud_visual_mismatch", res["defect_flags"])
        self.assertIn("stale_hud_visual_mismatch", p_tr["defect_flags"])
        p_gray = _write_png(self.tmp / "trns_g.png", 2, 1, [(220, 220, 220, 255), (20, 20, 20, 255)],
                            color_type=0, pre_idat=_png_chunk(b"tRNS", struct.pack(">H", 220)))
        self.assertEqual(gp.load_frame(p_gray)["pixels"], [(220, 220, 220, 0), (20, 20, 20, 255)])
        p_anc = _write_png(self.tmp / "anc_ok.png", 4, 2, bar_px, color_type=2, pre_idat=_png_chunk(b"tEXt", b"k\x00v"))
        self.assertTrue(gp.audit_hud_parity(p_anc, st)["valid"])
        bad_cases = (
            ("crit_abcd.png", 2, _png_chunk(b"ABCD", b"\x01\x02"), b"", "unknown_critical_png_chunk:ABCD"),
            ("crit_plte.png", 2, _png_chunk(b"PLTE", b"\x00\x00\x00"), b"", "unknown_critical_png_chunk:PLTE"),
            ("trns_rgba.png", 6, trns_rgb, b"", "invalid_trns_chunk_for_alpha_png"),
            ("trns_ga.png", 4, _png_chunk(b"tRNS", b"\x00\x01"), b"", "invalid_trns_chunk_for_alpha_png"),
            ("trns_dup.png", 2, trns_rgb + trns_rgb, b"", "png_duplicate_trns"),
            ("trns_post.png", 2, b"", trns_rgb, "png_trns_after_idat"),
            ("trns_len.png", 2, _png_chunk(b"tRNS", b"\x00\x01"), b"", "invalid_png_trns_length"),
            ("trns_val.png", 2, _png_chunk(b"tRNS", struct.pack(">HHH", 256, 0, 0)), b"", "invalid_png_trns_value"),
        )
        for name, ct, pre, post, err_sub in bad_cases:
            fp = _write_png(self.tmp / name, 4, 2, bar_px, color_type=ct, pre_idat=pre, post_idat=post)
            code, p = _cli_json(["audit-hud-parity", "--frame", str(fp), "--state", str(st)])
            self.assertEqual((code, p["valid"], p["verdict"]), (1, False, "FAIL"), name)
            self.assertTrue(any(err_sub in e for e in p["errors"]), f"{name}: {p['errors']}")
    def test_corrupt_png_structures_return_structured_fail_json(self) -> None:
        w, h = 4, 4
        raw_rows = bytes([0] + [10, 20, 30, 255] * w) * h
        ihdr = _png_chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
        idat, iend = _png_chunk(b"IDAT", zlib.compress(raw_rows)), _png_chunk(b"IEND", b"")
        bad_crc = bytearray(idat); bad_crc[-1] ^= 0xFF
        bad_flt = _png_chunk(b"IDAT", zlib.compress(b"\x09" + raw_rows[1:]))
        cases = {
            "missing_iend.png": gp.PNG_SIG + ihdr + idat,
            "flipped_idat_crc.png": gp.PNG_SIG + ihdr + bytes(bad_crc) + iend,
            "broken_zlib.png": gp.PNG_SIG + ihdr + _png_chunk(b"IDAT", b"not-valid-zlib") + iend,
            "short_ihdr.png": gp.PNG_SIG + _png_chunk(b"IHDR", b"\x00\x00\x00\x04\x00") + idat + iend,
            "trailing_after_iend.png": gp.PNG_SIG + ihdr + idat + iend + b"junk",
            "bad_filter.png": gp.PNG_SIG + ihdr + bad_flt + iend,
        }
        st = self._write_json("png_st.json", {"hp_ratio": 0.5, "hud_roi": [0, 0, 2, 2]})
        for name, blob in cases.items():
            fp = self.tmp / name; fp.write_bytes(blob)
            res = gp.audit_hud_parity(fp, st)
            code, p = _cli_json(["audit-hud-parity", "--frame", str(fp), "--state", str(st)])
            self.assertEqual((res["valid"], res["verdict"], code, p["verdict"]), (False, "FAIL", 1, "FAIL"), name)
            self.assertTrue(res["errors"] and res["defect_flags"] and p["errors"] and p["defect_flags"], name)
    def test_digit_expectation_matching_passes_and_frozen_fails(self) -> None:
        frame = _write_png(self.tmp / "digit.png", 80, 24, _make_hud_pixels(0.84, digit_active_px=20))
        base = {"hp_ratio": 0.84, "hud_roi": list(HUD_ROI), "fill_rgb": list(FILL_RGB)}
        def _dig(exp: float) -> dict:
            return {"roi": list(DIGIT_ROI), "ink_rgb": list(INK_RGB), "expected_active_ratio": exp, "tolerance": 0.08}
        ok_res = gp.audit_hud_parity(frame, {**base, "digit_expectation": _dig(0.20)})
        self.assertTrue(ok_res["valid"] and ok_res["digit_check"]["valid"])
        fr_res = gp.audit_hud_parity(frame, {**base, "digit_expectation": _dig(0.75)})
        self.assertFalse(fr_res["valid"] or fr_res["digit_check"]["valid"])
        self.assertIn("stale_hud_visual_mismatch", fr_res["defect_flags"])
        self.assertTrue(any("digit_readout_mismatch" in e for e in fr_res["errors"]))

    def test_hud_parity_invalid_inputs_and_malformed_json_fail_closed(self) -> None:
        frame = self.tmp / "valid.ppm"; gp.write_ppm_p6(frame, 80, 24, _make_hud_pixels(0.50))
        good_state = self._write_json("good.json", {"hp_ratio": 0.50, "hud_roi": list(HUD_ROI)})
        for fr, st, kw in (
            (frame, {"hp_ratio": 0.50, "hud_roi": [70, 6, 20, 10]}, {}),
            (frame, {"hp_ratio": float("nan"), "hud_roi": list(HUD_ROI)}, {}),
            (frame, {"hp_ratio": 0.50, "hud_roi": list(HUD_ROI)}, {"tolerance": 0.0}),
            (frame, {"hp_ratio": 0.50}, {"roi": None}), (frame, {"hp_ratio": 0.50, "hud_roi": None}, {}),
            (frame, {"hp_ratio": 0.50, "hud_roi": [True, 6, 50, 10]}, {}),
            (frame, {"hp_ratio": 0.50, "hud_roi": list(HUD_ROI), "fill_rgb": [220, False, 40]}, {}),
            (frame, None, {"roi": list(HUD_ROI)}), ("bad\x00frame.ppm", good_state, {}), (self.tmp, good_state, {}),
        ):
            res = gp.audit_hud_parity(fr, st, **kw)
            self.assertEqual((res["valid"], res["verdict"]), (False, "FAIL"))
            self.assertIn("invalid_hud_audit_input", res["defect_flags"])
        code, p = _cli_json(["audit-hud-parity", "--frame", "bad\x00frame.ppm", "--state", str(good_state)])
        nan_st = self.tmp / "nan_state.json"
        nan_st.write_text('{"hp_ratio": NaN, "hud_roi": [8, 6, 50, 10]}', encoding="utf-8")
        c_nan, p_nan = _cli_json(["audit-hud-parity", "--frame", str(frame), "--state", str(nan_st)])
        self.assertEqual((code, p["valid"], c_nan, p_nan["valid"]), (1, False, 1, False))

    def test_detect_stale_vision_frames_deltas_hashes_and_adversarial(self) -> None:
        f_a, f_b = self.tmp / "room_a.ppm", self.tmp / "room_b.ppm"
        gp.write_ppm_p6(f_a, 80, 24, _make_hud_pixels(0.80, bg=(20, 30, 40)))
        gp.write_ppm_p6(f_b, 80, 24, _make_hud_pixels(0.80, bg=(210, 180, 40)))
        stale_doc = _mk_steps([("move_right", i == 0, {"frame_path": f_a.name if i == 0 else f_b.name})
                               for i in range(4)])
        stale_tr = self._write_json("stale_frames.json", stale_doc)
        code, p = _cli_json(["detect-stale-vision", "--trace", str(stale_tr)])
        sha_a, sha_b = hashlib.sha256(f_a.read_bytes()).hexdigest(), hashlib.sha256(f_b.read_bytes()).hexdigest()
        self.assertEqual((code, p["stale_vision_detected"], p["repeated_action"], p["streak_length"],
                          p["step_frame_sha256s"]), (1, True, "move_right", 3, [sha_a, sha_b, sha_b, sha_b]))
        self.assertIn("action_history_overrides_vision", p["defect_flags"])
        bad_f = self.tmp / "corrupt.ppm"; bad_f.write_bytes(b"NOT_A_PPM")
        sc_all = {"steps": stale_doc["steps"], "health_potion_cycle": {"before_frame_path": f_a.name,
            "frame_path": f_b.name, "reloaded": {"frame_path": f_b.name}}, "revisit_trace": {"visits": [
            {"region_id": "r", "visit_index": 1, "frame_path": f_a.name},
            {"region_id": "r", "visit_index": 2, "frame_path": f_a.name}]},
            "trajectory_events": [{"checkpoint": "c", "step": 0, "frame_path": bad_f.name}]}
        with mock.patch.object(pio, "load_frame", wraps=pio.load_frame) as m_lf:
            fc, fe = pio.preload_scenario_frames(sc_all, self.tmp)
            pre_ok, err_ok = pio.preload_step_frames(stale_doc["steps"], self.tmp, frame_cache=fc, frame_errors=fe)
            self.assertEqual((m_lf.call_count, len(fc), len(fe), err_ok), (3, 2, 1, {}))
        pre_err, errs = pio.preload_step_frames([{"action": "a"}, {"frame_path": ""}, {"frame_path": "nope.ppm"},
                                                 {"frame_path": bad_f.name}], self.tmp)
        self.assertEqual((pre_err, set(errs)), ([None, None, None, None], {1, 2, 3}))
        f_b.write_bytes(f_a.read_bytes()); f_a.unlink()
        with mock.patch.object(pio, "load_frame", side_effect=AssertionError("reread")):
            pr = gp.detect_stale_vision(stale_doc, base_dir=self.tmp, preloaded_frames=pre_ok)
            rv_ok = gp.audit_revisit(sc_all["revisit_trace"], base_dir=self.tmp, frame_cache=fc, frame_errors=fe)
            rv_err = gp.audit_revisit({"visits": [{"region_id": "r", "visit_index": i, "frame_path": bad_f.name}
                for i in (1, 2)]}, base_dir=self.tmp, frame_cache=fc, frame_errors=fe)
        self.assertEqual((pr["stale_vision_detected"], pr["streak_length"], pr["step_frame_sha256s"], rv_ok["valid"],
            rv_ok["visit_frame_sha256s"], rv_err["valid"]),
            (True, 3, [sha_a, sha_b, sha_b, sha_b], True, [sha_a, sha_a], False))
        gp.write_ppm_p6(f_a, 80, 24, _make_hud_pixels(0.80, bg=(20, 30, 40)))
        gp.write_ppm_p6(f_b, 80, 24, _make_hud_pixels(0.80, bg=(210, 180, 40)))
        d_rows = [("dash", i == 0, {"visual_delta": v}) for i, v in enumerate((0.0, 0.25, 0.0, 0.0))]
        self.assertIn("action_history_overrides_vision", gp.detect_stale_vision(_mk_steps(d_rows))["defect_flags"])
        h_rows = [("attack", i == 0, {"frame_hash": h}) for i, h in enumerate(("h1", "h2", "h2", "h2"))]
        self.assertIn("action_history_overrides_vision", gp.detect_stale_vision(_mk_steps(h_rows))["defect_flags"])
        miss = gp.detect_stale_vision(_mk_steps([("move_right", True, {"frame_path": "miss.ppm"})]), base_dir=self.tmp)
        str_p = gp.detect_stale_vision(_mk_steps([("move_right", "false", {"visual_delta": 0.0})]))
        self.assertEqual((miss["valid"], miss["verdict"], str_p["valid"], str_p["verdict"]),
                         (False, "FAIL", False, "FAIL"))
        self.assertTrue(any("invalid_progress_made_type" in e for e in str_p["errors"]))
        fa, fb = {"frame_path": str(f_a)}, {"frame_path": str(f_b)}
        for p1 in (True, False):
            sw = gp.detect_stale_vision(_mk_steps([("A", True, fa), ("B", p1, fb)] + [("B", False, fb)] * 3))
            self.assertEqual((sw["valid"], sw["stale_vision_detected"]), (True, False))
        same_post = gp.detect_stale_vision(_mk_steps([("A", True, fa), ("A", True, fb)] + [("A", False, fb)] * 3))
        self.assertIn("action_history_overrides_vision", same_post["defect_flags"])
        self.assertTrue(gp.detect_stale_vision(_mk_steps([("move_right", True, f) for f in (fa, fb, fb)]))["valid"])

    def test_audit_revisit_pass_mutations_disjoint_and_blank_frame(self) -> None:
        f_v1, f_v2, f_bad = self.tmp / "hub_v1.ppm", self.tmp / "hub_v2.ppm", self.tmp / "hub_bad.ppm"
        for fp, bg in ((f_v1, (40, 70, 120)), (f_v2, (42, 72, 122)), (f_bad, (240, 220, 40))):
            gp.write_ppm_p6(fp, 80, 24, _make_hud_pixels(0.90, bg=bg))
        base_v1 = {"region_id": "sanctum", "visit_index": 1, "frame_path": f_v1.name,
                   "landmarks": {"obelisk": [10.0, 20.0]}, "persistent_objects": {"chest_01": "opened"}}
        good_v2 = {"region_id": "sanctum", "visit_index": 2, "frame_path": f_v2.name,
                   "landmarks": {"obelisk": [10.03, 20.02]}, "persistent_objects": {"chest_01": "opened"}}
        code, res_ok = _cli_json(["audit-revisit", "--trace",
                                  str(self._write_json("revisit_ok.json", {"visits": [base_v1, good_v2]}))])
        s1, s2 = hashlib.sha256(f_v1.read_bytes()).hexdigest(), hashlib.sha256(f_v2.read_bytes()).hexdigest()
        self.assertEqual((code, res_ok["valid"], res_ok["revisited_regions"], res_ok["visit_frame_sha256s"]),
                         (0, True, 1, [s1, s2]))
        rev_ord = gp.audit_revisit({"visits": [good_v2, base_v1]}, base_dir=self.tmp)
        self.assertEqual((rev_ord["valid"], rev_ord["visit_frame_sha256s"]), (True, [s2, s1]))
        for expected_err, patch in (
            ("landmark_missing", {"landmarks": {}}),
            ("landmark_drift", {"landmarks": {"obelisk": [12.0, 20.0]}}),
            ("persistent_object_reset", {"persistent_objects": {"chest_01": "closed"}}),
            ("frame_similarity_low", {"frame_path": f_bad.name}),
        ):
            tr = self._write_json(f"revisit_{expected_err}.json", {"visits": [base_v1, {**good_v2, **patch}]})
            c_fail, p = _cli_json(["audit-revisit", "--trace", str(tr)])
            self.assertEqual(c_fail, 1, expected_err)
            self.assertIn("revisit_inconsistency", p["defect_flags"])
            self.assertTrue(any(expected_err in err for err in p["errors"]), p["errors"])
        disjoint = gp.audit_revisit({"visits": [
            {"region_id": "zone_a", "visit_index": 1, "landmarks": {"gate": [0.0, 0.0]}},
            {"region_id": "zone_b", "visit_index": 1, "landmarks": {"tower": [5.0, 5.0]}},
        ]})
        self.assertEqual((disjoint["valid"], disjoint["verdict"], disjoint["revisited_regions"]), (False, "FAIL", 0))
        self.assertIn("no_revisited_regions", disjoint["defect_flags"])
        blank_fp = gp.audit_revisit({"visits": [base_v1, {**good_v2, "frame_path": ""}]}, base_dir=self.tmp)
        bad_v = gp.audit_revisit({"visits": [{"region_id": "sanctum", "visit_index": True, "landmarks": {"a": [1.0]}}]})
        self.assertEqual((blank_fp["valid"], blank_fp["verdict"], bad_v["valid"], bad_v["verdict"]),
                         (False, "FAIL", False, "FAIL"))
        for nm, visits, err_sub in (
            ("revisit_empty.json", [{"region_id": "a"}, {"region_id": "a"}], "empty_revisit_observation"),
            ("revisit_disj_mod.json", [{"region_id": "a", "visit_index": 1, "frame_path": f_v1.name},
                {"region_id": "a", "visit_index": 2, "landmarks": {"g": [0.0, 0.0]}}], "empty_revisit_observation"),
            ("revisit_dup.json", [{"region_id": "a", "visit_index": 1, "landmarks": {"g": [0.0, 0.0]}},
                {"region_id": "a", "visit_index": 1, "landmarks": {"g": [0.0, 0.0]}}], "duplicate_visit_index:a:1"),
        ):
            c_f, p_f = _cli_json(["audit-revisit", "--trace", str(self._write_json(nm, {"visits": visits}))])
            self.assertEqual((c_f, p_f["valid"], p_f["verdict"]), (1, False, "FAIL"), nm)
            self.assertFalse(p_f["region_reports"]["a"]["valid"], nm)
            self.assertTrue(any(err_sub in e for e in p_f["errors"]), f"{nm}: {p_f['errors']}")

    def test_markdown_format_on_all_three_subcommands(self) -> None:
        frame = self.tmp / "md.ppm"; gp.write_ppm_p6(frame, 80, 24, _make_hud_pixels(0.80))
        st = self._write_json("md_st.json", {"hp_ratio": 0.80, "hud_roi": list(HUD_ROI), "fill_rgb": list(FILL_RGB)})
        tr_v = self._write_json("md_vis.json", _mk_steps([("walk", True, {"visual_delta": 0.0}),
                                                          ("jump", True, {"visual_delta": 0.2})]))
        tr_r = self._write_json("md_rev.json", {"visits": [
            {"region_id": "hub", "visit_index": i + 1, "landmarks": {"gate": [i * 0.01, 0.0]}} for i in range(2)]})
        for cmd, extra in (("audit-hud-parity", ["--frame", str(frame), "--state", str(st)]),
                           ("detect-stale-vision", ["--trace", str(tr_v)]), ("audit-revisit", ["--trace", str(tr_r)])):
            code, md = _run_cli([cmd, *extra, "--format", "markdown"])
            self.assertEqual(code, 0); self.assertIn(f"# Gameplay Perception `{cmd}`: PASS", md)
    def test_hud_bar_visual_mismatch_and_13l_routing(self) -> None:
        agents, cat = so.load_studio_agents(ROOT), so.load_toolkit_catalog(ROOT)
        def _skills(res: dict) -> set[str]: return {m["skill"] for m in res["matched_skills"]}
        def _resolve(q: str) -> dict:
            return sr.resolve_skill_owners(ROOT, agents, so.schedule_wave, query=q, toolkit_catalog=cat)
        hud_prompt = "HUD bar visual mismatch"
        hud_rso, hud_route = _resolve(hud_prompt), so.route_prompt(ROOT, hud_prompt)
        for bag in (sr.match_skills_for_prompt(ROOT, hud_prompt, agents), hud_rso, hud_route,
                    _resolve("stale health bar"), so.route_prompt(ROOT, "stale health bar")):
            self.assertIn("gameplay-perception", _skills(bag))
        self.assertIn("autonomous_qa_engineer", hud_rso["owning_roles"])
        self.assertTrue({"autonomous_qa_engineer", "engine_harness_engineer", "qa_lead"}
                        <= {a["role_id"] for a in hud_route["assignments"]})
        vocab_skills = {s for c in hud_route["vocabulary_translation"]["detected_concepts"] for s in c["skills"]}
        self.assertIn("gameplay-perception", vocab_skills)
        menu = "Design an accessible HUD menu"
        self.assertNotIn("gameplay-perception", _skills(_resolve(menu)) | _skills(so.route_prompt(ROOT, menu)))
        f13l = ("Implement durable persistent world snapshots with write-ahead logs, monotonic fencing tokens, "
                "regional failover, and post-outage double-entry economic reconciliation")
        f13l_route = so.route_prompt(ROOT, f13l)
        f13l_all = (_skills(sr.match_skills_for_prompt(ROOT, f13l, agents))
                    | _skills(_resolve(f13l)) | _skills(f13l_route))
        self.assertNotIn("gameplay-perception", f13l_all)
        self.assertIn("security_engineer", {a["role_id"] for a in f13l_route["assignments"]})
if __name__ == "__main__": unittest.main()
