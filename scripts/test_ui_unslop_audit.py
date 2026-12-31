from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zlib

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import ui_unslop_audit as ua


def _write_solid_png(path: Path, rgb: tuple[int, int, int], w: int = 8, h: int = 8) -> None:
    def _chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw)) + _chunk(b"IEND", b""))


class UiUnslopAuditTests(unittest.TestCase):
    def test_clean_unity_cs_uss_and_tokens_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "HudPanel.cs").write_text(
                "\n".join([
                    "using UnityEngine;",
                    "using UnityEngine.UI;",
                    "public class HudPanel : MonoBehaviour {",
                    "    private Image panelBg;",
                    "    private const float ButtonPressScale = 0.96f;",
                    "    void Init(RectTransform rt, string fallbackName) {",
                    "        Color bg = new Color(0.18f, 0.22f, 0.28f, 1.0f);",
                    "        Color32 ink = new Color32(42, 48, 56, 255);",
                    "        rt.sizeDelta = new Vector2(56f, 48f);",
                    "        string label = fallbackName ?? \"Map\";",
                    "        if (panelBg == null) panelBg = GetComponent<Image>();",
                    "    }",
                    "}",
                ]),
                encoding="utf-8",
            )
            (root / "Hud.uss").write_text(
                "\n".join([
                    ".hud-button {",
                    "    background-color: #2E3440;",
                    "    min-width: 48px;",
                    "    min-height: 48px;",
                    "}",
                    ".hud-button:active {",
                    "    transform: scale(0.96);",
                    "}",
                ]),
                encoding="utf-8",
            )
            (root / "ui.tokens.json").write_text(
                json.dumps({"surface": {"$value": "#2A303C"}, "touchTargetMin": 48, "buttonPressScale": 0.96}),
                encoding="utf-8",
            )
            cap = root / "captures"
            cap.mkdir()
            _write_solid_png(cap / "clean.png", (64, 72, 88))
            rep = ua.audit_ui([root], captures_dir=cap)
            self.assertEqual(rep["verdict"], "PASS", rep["findings"])
            self.assertEqual(rep["error_count"], 0)
            self.assertEqual(rep["warn_count"], 0)

    def test_planted_csharp_violations_all_detected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad_cs = root / "SlopHud.cs"
            bad_cs.write_text(
                "\n".join([
                    "using UnityEngine;",
                    "using UnityEngine.UI;",
                    "public class SlopHud : MonoBehaviour {",
                    "    private Image icon;",
                    "    private const float JumpPressScale = 0.91f;",
                    "    void Build(VertexHelper vh, RectTransform btn) {",
                    "        Color glare = new Color(0.99f, 0.99f, 0.99f, 1f);",
                    "        Color black = new Color(0.02f, 0.02f, 0.02f, 1f);",
                    "        vh.AddUIVertexQuad(new UIVertex[4]);",
                    "        var img = icon ?? GetComponent<Image>();",
                    "        btn.sizeDelta = new Vector2(32f, 36f);",
                    "        string hint = \"Open Map (M)\";",
                    "        string interact = \"Talk (E)\";",
                    "        string status = \"[OPEN] CIELAB TODO\";",
                    "    }",
                    "}",
                ]),
                encoding="utf-8",
            )
            rep = ua.audit_ui([bad_cs])
            self.assertEqual(rep["verdict"], "FAIL")
            rules = set(rep["rule_counts"])
            for expected in (
                "srgb_bounds",
                "unity6_add_ui_vertex_quad",
                "unity_object_null_coalesce",
                "touch_target_too_small",
                "press_scale_too_small",
                "hardcoded_shortcut_glyph",
                "leaked_dev_token",
            ):
                self.assertIn(expected, rules, rep["findings"])

    def test_planted_uss_tokens_and_png_capture_violations_detected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad_uss = root / "Bad.uss"
            bad_uss.write_text(
                "\n".join([
                    ".action-button {",
                    "    color: #FFFFFF;",
                    "    background-color: #050505;",
                    "    min-height: 30px;",
                    "}",
                    ".action-button:active {",
                    "    scale: 0.90;",
                    "}",
                ]),
                encoding="utf-8",
            )
            bad_tok = root / "bad.tokens.json"
            bad_tok.write_text(
                json.dumps({"bg": {"$value": "#000000"}, "touchTargetSize": 36, "pressScale": 0.92, "label": "TODO replace"}),
                encoding="utf-8",
            )
            cap = root / "caps"
            cap.mkdir()
            _write_solid_png(cap / "glare.png", (255, 255, 255))
            rep = ua.audit_ui([bad_uss, bad_tok], captures_dir=cap)
            self.assertEqual(rep["verdict"], "FAIL")
            self.assertIn("srgb_bounds", rep["rule_counts"])
            self.assertIn("touch_target_too_small", rep["rule_counts"])
            self.assertIn("press_scale_too_small", rep["rule_counts"])
            self.assertIn("leaked_dev_token", rep["rule_counts"])
            self.assertIn("srgb_clamp_pixel_outlier", rep["rule_counts"])

    def test_cli_exit_codes_and_json_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            clean_css = root / "Clean.uss"
            clean_css.write_text(".btn { background-color: #334455; min-width: 48px; min-height: 48px; }\n", encoding="utf-8")
            bad_css = root / "Bad.uss"
            bad_css.write_text(".btn:active { transform: scale(0.88); }\n", encoding="utf-8")
            out_p = root / "report.json"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(ua.main(["audit", str(clean_css), "--out-json", str(out_p)]), 0)
                self.assertEqual(ua.main(["audit", str(bad_css), "--fail-on", "error"]), 1)
                self.assertEqual(ua.main(["audit", str(bad_css), "--fail-on", "none"]), 0)
            self.assertEqual(json.loads(out_p.read_text(encoding="utf-8"))["verdict"], "PASS")


if __name__ == "__main__":
    unittest.main()
