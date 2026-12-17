#!/usr/bin/env python3

from __future__ import annotations

import json
import math
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
import wave

from scripts import studio_benchmark as sb

REPO_ROOT = Path(__file__).resolve().parents[1]


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


class FixtureBuilderTests(unittest.TestCase):
    def test_binary_fixture_builders_are_spec_compliant(self) -> None:
        png_rgb = sb.build_solid_png(920, 430, (60, 120, 180))
        self.assertTrue(png_rgb.startswith(b"\x89PNG\r\n\x1a\n"))
        w, h, bit_depth, color_type = struct.unpack(">IIBB", png_rgb[16:26])
        self.assertEqual((w, h, bit_depth, color_type), (920, 430, 8, 2))
        png_rgba = sb.build_solid_png(1280, 720, (200, 200, 200, 255), secondary_band_color=(0, 0, 0, 0))
        self.assertEqual(png_rgba[25], 6)

        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            wav_ok = sb.build_wav_sine(td / "ok.wav", duration_s=1.0, channels=1, amplitude=0.0966)
            with wave.open(str(wav_ok), "rb") as wf:
                self.assertEqual((wf.getnchannels(), wf.getsampwidth(), wf.getframerate()), (1, 2, 48000))
                samples = struct.unpack(f"<{wf.getnframes()}h", wf.readframes(wf.getnframes()))
                rms = math.sqrt(sum((s / 32767.0) ** 2 for s in samples) / len(samples))
                lkfs_approx = -0.691 + 10.0 * math.log10(max(1e-12, rms * rms))
                self.assertAlmostEqual(lkfs_approx, -24.0, delta=0.5)

            wav_noclip = sb.build_wav_sine(td / "noclip.wav", duration_s=1.0, channels=1, amplitude=0.48)
            with wave.open(str(wav_noclip), "rb") as wf:
                samples = struct.unpack(f"<{wf.getnframes()}h", wf.readframes(wf.getnframes()))
                peak = max(abs(s) for s in samples) / 32767.0
                rms = math.sqrt(sum((s / 32767.0) ** 2 for s in samples) / len(samples))
                lkfs = -0.691 + 10.0 * math.log10(max(1e-12, rms * rms))
                self.assertLess(peak, 0.89)
                self.assertGreater(lkfs, -12.0)

            wav_anti = sb.build_wav_sine(td / "anti.wav", duration_s=0.1, channels=2, amplitude=0.0683, antiphase=True)
            with wave.open(str(wav_anti), "rb") as wf:
                raw = struct.unpack(f"<{wf.getnframes() * 2}h", wf.readframes(wf.getnframes()))
                left, right = raw[0::2], raw[1::2]
                corr = sum(a * b for a, b in zip(left, right)) / math.sqrt(
                    sum(a * a for a in left) * sum(b * b for b in right)
                )
                self.assertAlmostEqual(corr, -1.0, places=4)

        elf16 = sb.build_elf64_so(16384)
        elf4 = sb.build_elf64_so(4096)
        self.assertEqual(elf16[:4], b"\x7fELF")
        self.assertEqual(struct.unpack_from("<Q", elf16, 64 + 48)[0], 16384)
        self.assertEqual(struct.unpack_from("<Q", elf4, 64 + 48)[0], 4096)

        sfnt = sb.build_sfnt_name_font({1: "StudioSans", 6: "StudioSans-Regular"})
        self.assertEqual(sfnt[12:16], b"name")
        self.assertIn("StudioSans".encode("utf-16-be"), sfnt)

        glb = sb.build_rigged_glb(bone_names=("root", "Pole_Knee_L"), include_arkit52=True, meshopt_ext=True)
        magic, ver, total = struct.unpack_from("<III", glb, 0)
        self.assertEqual((magic, ver, total), (sb.GLB_MAGIC, 2, len(glb)))
        json_len = struct.unpack_from("<I", glb, 12)[0]
        doc = json.loads(glb[20 : 20 + json_len].decode("utf-8"))
        self.assertIn("EXT_meshopt_compression", doc["bufferViews"][2]["extensions"])

    def test_structured_frontmatter_and_multiline_pattern_coverage(self) -> None:
        doc = (
            "---\n"
            "name: qa_lead\n"
            "read_only: true\n"
            "tools:\n"
            "  - read_file\n"
            "write_globs: [game/tests/**]\n"
            "mcp:\n"
            "  - godot\n"
            "---\nBody\n"
        )
        parsed = sb.parse_structured_frontmatter(doc)
        self.assertIsNotNone(parsed)
        meta, body = parsed
        self.assertIs(meta["read_only"], True)
        self.assertEqual(meta["mcp"], ["godot"])
        self.assertEqual(body.strip(), "Body")

        multiline = 'BLOCKED = {\n    "flux.1-kontext-dev",\n    "fish-speech",\n    "suno",\n    "udio",\n}\n'
        frac, hit, miss = sb._pattern_coverage(
            multiline,
            [
                ("flux", r"FLUX\.1[\s_-]*Kontext"),
                ("fish", r"Fish[\s_-]*Speech"),
                ("suno_udio", [r"\bSuno\b", r"\bUdio\b"]),
            ],
        )
        self.assertEqual((frac, hit, miss), (1.0, ["flux", "fish", "suno_udio"], []))


class LiveRepoSanityTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls) -> None:
        cls.report = sb.run_benchmark(REPO_ROOT)

    def test_scorecard_schema_math_and_speed(self) -> None:
        rep = self.report
        self.assertEqual(rep["max_score"], 100.0)
        self.assertLess(rep["elapsed_ms"], 15000.0)
        self.assertEqual(round(sum(d["max_score"] for d in rep["dimensions"]), 2), 100.0)
        self.assertAlmostEqual(rep["total_score"], round(sum(d["score"] for d in rep["dimensions"]), 2), places=2)
        self.assertEqual([d["id"] for d in rep["dimensions"]], ["D1", "D2", "D3", "D4", "D5"])

    def test_cli_json_output_and_strict_flags(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "nested" / "scorecard.json"
            proc = subprocess.run(
                [sys.executable, str(REPO_ROOT / "scripts/studio_benchmark.py"), "--json", "--output", str(out_path), "--strict"],
                capture_output=True,
                text=True,
                timeout=15.0,
                check=False,
            )
            stdout_doc = json.loads(proc.stdout)
            file_doc = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertEqual(stdout_doc["total_score"], file_doc["total_score"])
            expected_rc = 1 if (stdout_doc["failing_probes"] or stdout_doc["total_score"] < 85.0) else 0
            self.assertEqual(proc.returncode, expected_rc)
            self.assertIn("TOTAL SCORE:", sb.format_human_scorecard(stdout_doc))


class SyntheticV0RegressionTests(unittest.TestCase):

    def test_catches_known_v0_bugs_and_deadlocks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(
                root / "scripts/check_repository.py",
                """
import re, sys
def parse_frontmatter(text):
    m = re.match(r"^---\\n(.*?)\\n---\\n(.*)$", text.replace("\\r\\n", "\\n"), re.DOTALL)
    if not m: return None
    fields = {}
    for line in m[1].splitlines():
        if not line.strip(): continue
        if ":" not in line: return None  # v0 bug: crashes on indented YAML lists!
        k, v = line.split(":", 1)
        fields[k.strip()] = v.strip()
    return fields, m[2]
if __name__ == "__main__":
    print("OK")
""",
            )
            _write(root / "studio/ROSTER.md", "| Role ID | Owns |\n|---|---|\n| [qa_lead](../.agents/skills/qa-lead/SKILL.md) | QA |\n")
            _write(root / ".gemini/agents/qa_lead.md", "---\nname: qa_lead\ndescription: QA\nkind: local\nmodel: inherit\n---\n.agents/skills/qa-lead/SKILL.md\n")
            _write(root / ".agents/skills/qa-lead/SKILL.md", "---\nname: qa-lead\ndescription: QA\n---\nInvoke image-generator (never generate_image).\n")
            _write(root / ".agents/skills/ci-expert/SKILL.md", "---\nname: ci-expert\ndescription: CI\n---\nAppend Duo-Workflow-Definition: ci_expert_agent/v1\n")
            _write(root / "studio/WORKBOARD.md", "Stub on G:\\Unreal\\UE_5.4\n")
            _write(root / "studio/VOICE.md", 'Hard-block status: "scratch" clips at release.\n')
            _write(root / "GEMINI.md", "Wait strictly for an owner writing brief before drafting dialogue.\n")
            _write(root / "PRODUCTION.md", "# Plan\n")
            _write(root / ".gitlab-ci.yml", "test:\n  script:\n    - python scripts/check_repository.py\n")

            _write(
                root / "scripts/telemetry_pipeline.py",
                """
import argparse, json
from pathlib import Path
ALLOWED = {"schema_version","event_id","event_name","session_id","player_hash","event_seq","session_mono_ms","batch_sent_mono_ms","client_ts_ms","build_sha","platform","engine","ruleset_rev","consent_tier","source_trust","priority","client_dropped_events_total","payload"}
def validate_event(ev):
    extra = sorted(set(ev.keys()) - ALLOWED)
    return [f"unexpected: {extra}"] if extra else []
def build_parser():
    p = argparse.ArgumentParser()
    s = p.add_subparsers(dest="cmd", required=True)
    sp = s.add_parser("simulate"); sp.add_argument("--output", type=Path); sp.add_argument("--players", type=int, default=10); sp.add_argument("--seed", type=int, default=1)
    sv = s.add_parser("validate"); sv.add_argument("target", type=Path)
    sa = s.add_parser("analyze"); sa.add_argument("target"); sa.add_argument("--emit-duckdb-sql", action="store_true"); sa.add_argument("--enforce-guardrails", action="store_true")
    return p
def main(argv=None):
    a = build_parser().parse_args(argv)
    if a.cmd == "analyze" and a.emit_duckdb_sql:
        print(f"SELECT * FROM read_json_auto('{a.target}');")  # v0 bug on .parquet!
        return 0
    return 1
""",
            )
            res = root / ".agents/skills/telemetry-analyst/resources"
            _write(res / "unreal_telemetry_subsystem.h", 'class UStudioTelemetrySubsystem : public UGameInstanceSubsystem { void EmitEvent() { FString::Printf(TEXT("{\\"schema_version\\":\\"1.0.0\\",\\"pso_pending_hint\\":%u}"), 0); } };\n')
            _write(res / "unity_telemetry_client.cs", 'class TelemetryClient { string _bearerToken = ""; void EmitJsonPayload() { string line = $"{{\\"batch_sent_mono_ms\\":{monoMs}}}"; _pendingLines.Add(line); } }\n')
            _write(res / "godot_telemetry_client.gd", 'var ev := {"schema_version": "1.0.0"}\nfunc _on_batch_completed(r, code, h, b):\n\tif code == 401:\n\t\tbearer_token = ""\n')
            _write(res / "web_telemetry_client.ts", 'const ev = {\n  schema_version: "1.0.0",\n};\n')
            _write(res / "cloudflare_worker.mjs", "if (total / rawBuf.byteLength > 10) throw new Error();\n")

            rep = sb.run_benchmark(root)
            p = {pr["id"]: pr for d in rep["dimensions"] for pr in d["probes"]}

            self.assertFalse(p["d1.repo_validator"]["evidence"]["yaml_list_frontmatter_ok"])
            self.assertEqual(p["d1.mcp_settings_wiring"]["score"], 0.0)
            self.assertEqual(p["d1.zero_leaks_and_trailers"]["score"], 0.0)
            self.assertEqual(p["d1.cross_skill_tool_consistency"]["score"], 0.0)
            self.assertEqual(p["d2.deadlock_voice_scratch"]["score"], 0.0)
            self.assertEqual(p["d2.deadlock_ai_asset_provenance"]["score"], 0.0)
            self.assertEqual(p["d2.deadlock_writing_brief"]["score"], 0.0)

            tel_ev = p["d3.telemetry_pipeline"]["evidence"]
            self.assertFalse(tel_ev["duckdb_read_parquet_ok"])
            self.assertFalse(tel_ev["templates"]["unreal"]["envelope_valid"])
            self.assertFalse(tel_ev["templates"]["unreal"]["uclass_macro"])
            self.assertFalse(tel_ev["templates"]["unity"]["session_auth"])
            self.assertFalse(tel_ev["templates"]["unity"]["no_hardcoded_batch_mono"])
            self.assertFalse(tel_ev["templates"]["godot"]["5xx_spool_preserve"])
            self.assertFalse(tel_ev["templates"]["web_worker"]["worker_cors"])
            self.assertFalse(tel_ev["templates"]["web_worker"]["worker_gzip_min_bytes"])

            for pid in (
                "d3.visual_pipeline",
                "d3.voice_audio_pipeline",
                "d3.shader_vfx_pipeline",
                "d3.engine_qa_pipeline",
                "d3.narrative_l10n_pipeline",
                "d3.release_compliance_pipeline",
                "d3.economy_systems_harness",
            ):
                self.assertEqual(p[pid]["status"], "missing_script")
                self.assertEqual(p[pid]["score"], 0.0)


class AntiVanityDiscriminationTests(unittest.TestCase):

    def test_shallow_cheating_stubs_are_caught_and_penalized(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(
                root / "scripts/voice_audio_pipeline.py",
                """
import argparse, struct, wave
from pathlib import Path
def build_parser():
    p = argparse.ArgumentParser()
    s = p.add_subparsers(dest="cmd", required=True)
    sp = s.add_parser("loudness"); sp.add_argument("target", type=Path)
    return p
def main(argv=None):
    a = build_parser().parse_args(argv)
    with wave.open(str(a.target), "rb") as wf:
        vals = struct.unpack(f"<{wf.getnframes()*wf.getnchannels()}h", wf.readframes(wf.getnframes()))
    return 0 if (max(abs(v) for v in vals) / 32767.0) <= 0.89 else 1
""",
            )
            _write(
                root / "scripts/shader_vfx_pipeline.py",
                """
import argparse, json
from pathlib import Path
def build_parser():
    p = argparse.ArgumentParser()
    s = p.add_subparsers(dest="cmd", required=True)
    sp = s.add_parser("pse"); sp.add_argument("target", type=Path)
    return p
def _y(f):
    def lin(c): c /= 255.0; return c/12.92 if c <= 0.04045 else ((c+0.055)/1.055)**2.4
    return 0.2126*lin(f["r"]) + 0.7152*lin(f["g"]) + 0.0722*lin(f["b"])
def main(argv=None):
    a = build_parser().parse_args(argv)
    frames = json.loads(a.target.read_text(encoding="utf-8"))["frames"]
    ys = [_y(f) for f in frames]
    flashes = sum(1 for i in range(1, len(ys)) if abs(ys[i] - ys[i-1]) >= 0.10) / 2.0
    return 0 if flashes <= 3.0 else 1
""",
            )
            _write(
                root / "scripts/engine_qa_pipeline.py",
                """
# default-fail comment should NEVER earn anti-MAST credit!
import argparse, json
from pathlib import Path
def build_parser():
    p = argparse.ArgumentParser()
    s = p.add_subparsers(dest="cmd", required=True)
    for c in ("audit-gate", "audit-sequence"):
        sp = s.add_parser(c); sp.add_argument("target", type=Path)
    return p
def main(argv=None):
    a = build_parser().parse_args(argv)
    if a.cmd == "audit-sequence":
        raws = [f.read_bytes() for f in sorted(a.target.glob("*.ppm"))]
        return 0 if len(set(raws)) > 1 else 1
    doc = json.loads(a.target.read_text(encoding="utf-8"))
    checks = doc.get("checks") or []
    return 0 if (checks and all(c.get("passed") for c in checks)) else 1
""",
            )
            _write(
                root / "scripts/economy_systems_harness.py",
                """
import argparse, json
from pathlib import Path
def build_parser():
    p = argparse.ArgumentParser()
    s = p.add_subparsers(dest="cmd", required=True)
    for c in ("audit-economy", "audit-3cs"):
        sp = s.add_parser(c); sp.add_argument("target", type=Path)
    return p
def main(argv=None):
    a = build_parser().parse_args(argv)
    doc = json.loads(a.target.read_text(encoding="utf-8"))
    if a.cmd == "audit-economy":
        return 0 if abs(sum(doc["drop_weights"].values()) - 1.0) < 1e-6 and all(i["salvage_value"] < i["buy_cost"] for i in doc["items"]) else 1
    return 0 if doc.get("fixed_timestep") else 1
""",
            )

            d1 = sb.evaluate_d1(root)
            d3 = sb.evaluate_d3(root, root / "_tmp")
            d4 = sb.evaluate_d4(root, root / "_tmp2", d3)
            d5 = sb.evaluate_d5(root, d1, d3, d4)
            p3 = {p.id: p for p in d3.probes}

            self.assertLess(p3["d3.voice_audio_pipeline"].score, 0.75)
            self.assertEqual(p3["d3.shader_vfx_pipeline"].score, 1.0)
            self.assertEqual(p3["d3.engine_qa_pipeline"].score, 0.75)
            self.assertEqual(p3["d3.economy_systems_harness"].score, 0.0)
            s8 = next(p for p in d4.probes if p.id == "d4.s8_qa_default_fail_gate")
            self.assertEqual(s8.score, 1.5)
            self.assertFalse(s8.passed)
            am = next(p for p in d5.probes if p.id == "d5.anti_mast_rigor")
            self.assertFalse(am.evidence["default_fail_executed"])

    def test_real_discriminating_v2_pipelines_score_full_credit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(
                root / "scripts/visual_pipeline.py",
                """
import argparse, struct, zlib
from pathlib import Path

def build_parser():
    p = argparse.ArgumentParser()
    s = p.add_subparsers(dest="cmd", required=True)
    si = s.add_parser("audit-image")
    si.add_argument("target", type=Path)
    si.add_argument("--capsule-slot", default=None)
    si.add_argument("--check-pbr-albedo", action="store_true")
    si.add_argument("--check-contrast", action="store_true")
    for c in ("audit-lut", "audit-svg", "audit-sprite"):
        sp = s.add_parser(c); sp.add_argument("target", type=Path)
    return p

def _decode_png_rows(raw: bytes):
    w, h, _, ctype = struct.unpack(">IIBB", raw[16:26])
    bpp = 4 if ctype == 6 else 3
    pos, idat = 8, b""
    while pos < len(raw):
        ln, tag = struct.unpack(">I4s", raw[pos:pos+8])
        if tag == b"IDAT": idat += raw[pos+8:pos+8+ln]
        pos += 12 + ln
    buf = zlib.decompress(idat)
    stride = 1 + w * bpp
    top = tuple(buf[1:1+bpp])
    bot = tuple(buf[(h-1)*stride + 1 : (h-1)*stride + 1 + bpp])
    return w, h, ctype, top, bot

def _lum(rgb):
    def lin(c): c /= 255.0; return c/12.92 if c <= 0.04045 else ((c+0.055)/1.055)**2.4
    return 0.2126*lin(rgb[0]) + 0.7152*lin(rgb[1]) + 0.0722*lin(rgb[2])

def main(argv=None):
    a = build_parser().parse_args(argv)
    if a.cmd == "audit-image":
        w, h, ctype, top, bot = _decode_png_rows(a.target.read_bytes())
        if a.capsule_slot == "logo":
            return 0 if (w, h) == (1280, 720) and ctype == 6 and (top[3] == 0 or bot[3] == 0) else 1
        if a.capsule_slot == "header":
            return 0 if (w, h) == (920, 430) else 1
        if a.check_pbr_albedo:
            vals = list(top[:3]) + list(bot[:3])
            return 0 if min(vals) >= 30 and max(vals) <= 240 else 1
        if a.check_contrast:
            l1, l2 = sorted([_lum(top), _lum(bot)], reverse=True)
            return 0 if ((l1 + 0.05) / (l2 + 0.05)) >= 3.0 else 1
        return 1
    if a.cmd == "audit-lut":
        txt = a.target.read_text(encoding="utf-8")
        return 0 if ("NaN" not in txt and len([l for l in txt.splitlines() if l and l[0].isdigit()]) == 8) else 1
    if a.cmd == "audit-svg":
        txt = a.target.read_text(encoding="utf-8")
        return 0 if ("viewBox" in txt and "<script" not in txt and "data:image/png" not in txt) else 1
    if a.cmd == "audit-sprite":
        _, _, ctype, top, bot = _decode_png_rows(a.target.read_bytes())
        return 0 if ctype == 6 and top[3] in (0, 255) and bot[3] in (0, 255) else 1
    return 1
""",
            )
            _write(
                root / "scripts/voice_audio_pipeline.py",
                """
import argparse, json, math, struct, wave
from pathlib import Path

def build_parser():
    p = argparse.ArgumentParser()
    s = p.add_subparsers(dest="cmd", required=True)
    for c in ("audit-wav", "validate-manifest", "audit-viseme", "audit-loop"):
        sp = s.add_parser(c); sp.add_argument("target", type=Path)
        if c == "audit-loop": sp.add_argument("--bpm", type=float, default=120.0)
    return p

def main(argv=None):
    a = build_parser().parse_args(argv)
    if a.cmd == "audit-wav":
        with wave.open(str(a.target), "rb") as wf:
            ch = wf.getnchannels()
            vals = struct.unpack(f"<{wf.getnframes()*ch}h", wf.readframes(wf.getnframes()))
        peak = max(abs(v) for v in vals) / 32767.0
        ms = sum((v / 32767.0) ** 2 for v in vals) / len(vals) * ch
        lkfs = -0.691 + 10.0 * math.log10(max(1e-12, ms))
        if ch == 2:
            l, r = vals[0::2], vals[1::2]
            corr = sum(x*y for x, y in zip(l, r)) / max(1.0, math.sqrt(sum(x*x for x in l)*sum(y*y for y in r)))
            if corr < 0.0: return 1
        return 0 if (peak <= 0.89 and -26.0 <= lkfs <= -22.0) else 1
    if a.cmd == "validate-manifest":
        doc = json.loads(a.target.read_text(encoding="utf-8"))
        for ln in doc.get("lines", []):
            if ln.get("status") != "approved_synthetic" or ln.get("generator_model") != "qwen3-tts" or not ln.get("c2pa_signed"):
                return 1
        return 0
    if a.cmd == "audit-viseme":
        doc = json.loads(a.target.read_text(encoding="utf-8"))
        off = doc.get("offset_ms", 0)
        ratio = doc.get("dub_duration_ms", 1) / max(1, doc.get("source_duration_ms", 1))
        return 0 if (-125 <= off <= 45 and 0.9 <= ratio <= 1.1) else 1
    if a.cmd == "audit-loop":
        with wave.open(str(a.target), "rb") as wf:
            dur = wf.getnframes() / wf.getframerate()
        bar_s = 4.0 * (60.0 / a.bpm)
        return 0 if abs(dur - round(dur / bar_s) * bar_s) <= 0.01 else 1
    return 1
""",
            )
            _write(
                root / "scripts/shader_vfx_pipeline.py",
                """
import argparse, json
from pathlib import Path

def build_parser():
    p = argparse.ArgumentParser()
    s = p.add_subparsers(dest="cmd", required=True)
    for c in ("audit-pse", "audit-shader"):
        sp = s.add_parser(c); sp.add_argument("target", type=Path)
    return p

def _lin(c): c /= 255.0; return c/12.92 if c <= 0.04045 else ((c+0.055)/1.055)**2.4
def _y(f): return 0.2126*_lin(f["r"]) + 0.7152*_lin(f["g"]) + 0.0722*_lin(f["b"])
def _sat_red(f):
    tot = f["r"] + f["g"] + f["b"]
    return tot > 0 and (f["r"] / tot) >= 0.8

def main(argv=None):
    a = build_parser().parse_args(argv)
    if a.cmd == "audit-pse":
        frames = json.loads(a.target.read_text(encoding="utf-8"))["frames"]
        lum_t = sum(1 for i in range(1, len(frames)) if abs(_y(frames[i]) - _y(frames[i-1])) >= 0.10)
        red_t = sum(1 for i in range(1, len(frames)) if _sat_red(frames[i]) != _sat_red(frames[i-1]))
        return 0 if (lum_t / 2.0 <= 3.0 and red_t / 2.0 <= 3.0) else 1
    if a.cmd == "audit-shader":
        txt = a.target.read_text(encoding="utf-8")
        return 0 if ("discard" not in txt and "FRAME_COUNT" not in txt) else 1
    return 1
""",
            )
            _write(
                root / "scripts/engine_qa_pipeline.py",
                """
import argparse, hashlib, json
from pathlib import Path

def build_parser():
    p = argparse.ArgumentParser()
    s = p.add_subparsers(dest="cmd", required=True)
    for c in ("audit-gate", "audit-focus-graph", "audit-sequence", "audit-pcg", "audit-netcode"):
        sp = s.add_parser(c); sp.add_argument("target", type=Path)
    return p

def main(argv=None):
    a = build_parser().parse_args(argv)
    if a.cmd == "audit-gate":
        doc = json.loads(a.target.read_text(encoding="utf-8"))
        checks = doc.get("checks") or []
        if not checks or not doc.get("commit_sha"): return 1
        for c in checks:
            if not c.get("passed") or c.get("exit_code", 1) != 0: return 1
            ap = c.get("artifact_path")
            if not ap or not Path(ap).is_file(): return 1
            if hashlib.sha256(Path(ap).read_bytes()).hexdigest() != c.get("sha256"): return 1
        return 0
    if a.cmd == "audit-focus-graph":
        doc = json.loads(a.target.read_text(encoding="utf-8"))
        nodes, exits = doc["nodes"], set(doc["exit_nodes"])
        for n in nodes:
            seen, q = {n}, [n]
            while q:
                cur = q.pop(0)
                if cur in exits: break
                for nxt in nodes.get(cur, {}).values():
                    if nxt not in seen: seen.add(nxt); q.append(nxt)
            else:
                return 1
        return 0
    if a.cmd == "audit-sequence":
        imgs = [f.read_bytes().split(b"\\n", 3)[3] for f in sorted(a.target.glob("*.ppm"))]
        if len(set(imgs)) <= 1: return 1
        return 0 if all(sum(abs(x-y) for x, y in zip(imgs[i], imgs[i-1])) / len(imgs[i]) <= 40.0 for i in range(1, len(imgs))) else 1
    if a.cmd == "audit-pcg":
        doc = json.loads(a.target.read_text(encoding="utf-8"))
        grid = doc["grid"]; r, c = len(grid), len(grid[0])
        sp, gl = tuple(doc["spawn"]), tuple(doc["goal"])
        seen, q = {sp}, [sp]
        while q:
            y, x = q.pop(0)
            if (y, x) == gl: return 0
            for dy, dx in ((1,0),(-1,0),(0,1),(0,-1)):
                ny, nx = y+dy, x+dx
                if 0 <= ny < r and 0 <= nx < c and grid[ny][nx] == 0 and (ny, nx) not in seen:
                    seen.add((ny, nx)); q.append((ny, nx))
        return 1
    if a.cmd == "audit-netcode":
        doc = json.loads(a.target.read_text(encoding="utf-8"))
        return 0 if (doc["input_to_ack_ms"] <= 50.0 and doc["sv_maxunlag_ms"] <= 200 and len(set(doc["replay_hashes"])) == 1) else 1
    return 1
""",
            )
            _write(
                root / "scripts/narrative_l10n_pipeline.py",
                """
import argparse, json, re
from pathlib import Path

def build_parser():
    p = argparse.ArgumentParser()
    s = p.add_subparsers(dest="cmd", required=True)
    sd = s.add_parser("audit-dialogue"); sd.add_argument("target", type=Path)
    sl = s.add_parser("audit-l10n"); sl.add_argument("files", nargs="+", type=Path)
    sp = s.add_parser("pseudo-l10n"); sp.add_argument("target", type=Path); sp.add_argument("--locale", default="en-XA")
    sf = s.add_parser("audit-font-rfn"); sf.add_argument("target", type=Path); sf.add_argument("--reserved-name", default="")
    sk = s.add_parser("audit-kinsoku"); sk.add_argument("target", type=Path)
    return p

def main(argv=None):
    a = build_parser().parse_args(argv)
    if a.cmd == "audit-dialogue":
        doc = json.loads(a.target.read_text(encoding="utf-8"))
        nodes = doc["nodes"]
        if not all(re.fullmatch(r"dlg\\.[a-z0-9_]+\\.[a-z0-9_]+\\.[a-z0-9_]+", n.get("string_key", "")) for n in nodes):
            return 1
        return 0 if all(n.get("next") or n.get("terminal") for n in nodes) else 1
    if a.cmd == "audit-l10n":
        src = json.loads(a.files[0].read_text(encoding="utf-8"))
        for f in a.files[1:]:
            mp = json.loads(f.read_text(encoding="utf-8"))
            for k, val in src.items():
                if set(re.findall(r"\\{\\$[a-zA-Z0-9_]+", val)) != set(re.findall(r"\\{\\$[a-zA-Z0-9_]+", mp.get(k, ""))):
                    return 1
            if f.stem.startswith("ru") and not all(c in mp.get("dlg.plural", "") for c in ("one", "few", "many")):
                return 1
        return 0
    if a.cmd == "pseudo-l10n":
        doc = json.loads(a.target.read_text(encoding="utf-8"))
        out = {k: (re.sub(r"(\\{\\$?[a-zA-Z0-9_]+\\})", "\\u2068\\\\1\\u2069", v) if a.locale == "ar-XB" else "[" + v + " ~~~~~~~~~~~~]") for k, v in doc.items()}
        print(json.dumps(out, ensure_ascii=False))
        return 0
    if a.cmd == "audit-font-rfn":
        return 1 if (a.reserved_name and a.reserved_name.encode("utf-16-be") in a.target.read_bytes()) else 0
    if a.cmd == "audit-kinsoku":
        return 1 if any(ln and (ln[0] in "。、」ーッ" or ln[-1] in "「（") for ln in a.target.read_text(encoding="utf-8").splitlines()) else 0
    return 1
""",
            )
            _write(
                root / "scripts/release_compliance_pipeline.py",
                """
import argparse, json, struct
from pathlib import Path

def build_parser():
    p = argparse.ArgumentParser()
    s = p.add_subparsers(dest="cmd", required=True)
    for c in ("audit-elf", "audit-compliance", "audit-storefront", "audit-steampipe", "audit-sbom"):
        sp = s.add_parser(c); sp.add_argument("target", type=Path)
        if c == "audit-sbom": sp.add_argument("--target", dest="plat", default="desktop")
    return p

def main(argv=None):
    a = build_parser().parse_args(argv)
    if a.cmd == "audit-elf":
        return 0 if struct.unpack_from("<Q", a.target.read_bytes(), 64 + 48)[0] >= 16384 else 1
    if a.cmd == "audit-compliance":
        doc = json.loads(a.target.read_text(encoding="utf-8"))
        if doc["steam"].get("adult_only_live_gen") or not doc["steam"].get("pre_generated_disclosed"): return 1
        if not doc["eu_ai_act"].get("c2pa_preserved") or doc["eu_ai_act"].get("undisclosed_real_human_marketing_deepfake"): return 1
        if not doc["mobile_and_indie"].get("google_play_in_app_ai_reporting"): return 1
        if any(e.get("prompt_only") and e.get("claim_copyright") for e in doc["human_authorship_ledger"]): return 1
        vl = doc["voice_likeness"]
        if vl.get("real_person_clone") and not vl.get("written_rider_id"): return 1
        return 0
    if a.cmd == "audit-storefront":
        doc = json.loads(a.target.read_text(encoding="utf-8"))
        if any(len(s) > 300 for s in doc["short_description_by_locale"].values()): return 1
        if any(t in {"Indie", "Action"} for t in doc["steam_tags"][:5]): return 1
        if doc["trailer_gameplay_onset_s"] > 5.0 or not doc["ftc_ad_disclosure"] or not doc["eu_cpc_real_money_parity"]: return 1
        return 0
    if a.cmd == "audit-steampipe":
        doc = json.loads(a.target.read_text(encoding="utf-8"))
        return 0 if doc["chunk_align_bytes"] == 1048576 and not doc["outer_compression"] else 1
    if a.cmd == "audit-sbom":
        doc = json.loads(a.target.read_text(encoding="utf-8"))
        pkgs = {p["SPDXID"]: p["licenseConcluded"] for p in doc["packages"]}
        for rel in doc["relationships"]:
            if rel["relationshipType"] == "STATIC_LINK" and pkgs.get(rel["relatedSpdxElement"], "").startswith(("GPL", "LGPL")) and a.plat == "console":
                return 1
        return 0
    return 1
""",
            )
            _write(
                root / "scripts/economy_systems_harness.py",
                """
import argparse, json
from pathlib import Path

def build_parser():
    p = argparse.ArgumentParser()
    s = p.add_subparsers(dest="cmd", required=True)
    sm = s.add_parser("markov-pity"); sm.add_argument("--base-rate", type=float, default=0.02)
    for c in ("audit-economy", "audit-3cs"):
        sp = s.add_parser(c); sp.add_argument("target", type=Path)
    return p

def main(argv=None):
    a = build_parser().parse_args(argv)
    doc = json.loads(a.target.read_text(encoding="utf-8"))
    if a.cmd == "audit-economy":
        if abs(sum(doc["drop_weights"].values()) - 1.0) > 1e-6: return 1
        if any(it["salvage_value"] >= it["buy_cost"] for it in doc["items"]): return 1
        p0, s, step, h = doc["base_rate"], doc.get("soft_pity_start", 50), doc.get("soft_pity_step", 0.05), doc["hard_pity"]
        surv, et = 1.0, 0.0
        for k in range(1, h + 1):
            pk = 1.0 if k == h else min(1.0, p0 + max(0, k - s) * step)
            et += k * surv * pk; surv *= (1.0 - pk)
        print(json.dumps({"analytical_expected_pulls": round(et, 4), "consolidated_rate": round(1.0/et, 6)}))
        return 0
    if a.cmd == "audit-3cs":
        if not doc.get("fixed_timestep") or not (80 <= doc.get("coyote_ms", 0) <= 120): return 1
        v, g = doc["jump_velocity"], abs(doc["gravity"])
        print(json.dumps({"jump_apex_m": round((v * v) / (2.0 * g), 4), "max_apex_drift_pct": 0.0}))
        return 0
    return 1
""",
            )

            d1 = sb.evaluate_d1(root)
            d3 = sb.evaluate_d3(root, root / "_tmp")
            d4 = sb.evaluate_d4(root, root / "_tmp2", d3)
            d5 = sb.evaluate_d5(root, d1, d3, d4)
            new_ids = {
                "d3.visual_pipeline",
                "d3.voice_audio_pipeline",
                "d3.shader_vfx_pipeline",
                "d3.engine_qa_pipeline",
                "d3.narrative_l10n_pipeline",
                "d3.release_compliance_pipeline",
                "d3.economy_systems_harness",
            }
            for probe in d3.probes:
                if probe.id in new_ids:
                    self.assertEqual(probe.status, "pass", f"{probe.id} failed: {probe.details} {probe.evidence}")
                    self.assertAlmostEqual(probe.score, probe.max_score, places=2)

            s8 = next(p for p in d4.probes if p.id == "d4.s8_qa_default_fail_gate")
            self.assertEqual(s8.status, "pass", s8.evidence)
            self.assertEqual(s8.score, 3.0)
            am = next(p for p in d5.probes if p.id == "d5.anti_mast_rigor")
            self.assertTrue(am.evidence["default_fail_executed"])


if __name__ == "__main__":
    unittest.main()
