from __future__ import annotations

import io
import json
import plistlib
import struct
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import game_bootstrap as gb
from scripts import mobile_audit_helpers as mah
from scripts import mobile_release_pipeline as mrp
from scripts import pipeline_mobile_soak as pms
from scripts import studio_orchestrator as so


def _make_elf64(p_align: int, p_offset: int = 0x4000, p_vaddr: int = 0x4000, extra: bytes = b"") -> bytes:
    buf = bytearray(0x4000 + 64)
    buf[0:4], buf[4], buf[5], buf[6] = b"\x7fELF", 2, 1, 1
    struct.pack_into("<HHIQQQIHHHHHH", buf, 16, 3, 183, 1, 0, 64, 0, 0, 64, 56, 1, 0, 0, 0)
    struct.pack_into("<IIQQQQQQ", buf, 64, 1, 5, p_offset, p_vaddr, p_vaddr, 64, 64, p_align)
    return bytes(buf) + extra


def _run_cli(argv: list[str]) -> tuple[int, dict]:
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = mrp.main(argv)
    return rc, json.loads(buf.getvalue())


def _write_aligned_aab(aab_path: Path, elf_bytes: bytes, manifest_xml: str, *, include_symbols: bool = True, raw_so_unaligned: bool = False) -> None:
    with zipfile.ZipFile(aab_path, "w") as zf:
        zf.writestr("base/manifest/AndroidManifest.xml", manifest_xml.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        if include_symbols:
            zf.writestr("BUNDLE-METADATA/com.android.tools.build.debugsymbols/arm64-v8a/libgame.so.sym", b"sym", compress_type=zipfile.ZIP_DEFLATED)
        ctype = zipfile.ZIP_STORED if raw_so_unaligned else zipfile.ZIP_DEFLATED
        zf.writestr("base/lib/arm64-v8a/libgame.so", elf_bytes, compress_type=ctype)


VALID_MANIFEST_XML = (
    '<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="com.studio.mobile">'
    '<uses-sdk android:minSdkVersion="25" android:targetSdkVersion="36"/>'
    '<application android:debuggable="false" android:usesCleartextTraffic="false"/></manifest>\n'
)


def _valid_storefront() -> dict:
    return {
        "platforms": ["ios", "android"],
        "app_store": {"name": "Pocket Quest", "subtitle": "Tactical Arena", "keywords": "rpg,tactics,arena", "age_rating": "9+"},
        "google_play": {"title": "Pocket Quest", "short_description": "Turn-based pocket tactics.", "full_description": "Full tactical RPG built for mobile."},
        "xcode_major": 26, "privacy_manifest_verified": True, "third_party_login": True, "sign_in_with_apple": True,
        "account_creation": True, "in_app_account_deletion": True, "external_account_deletion_url": "https://example.invalid/account/delete",
        "has_non_consumables_or_subscriptions": True, "restore_purchases_button": True, "auto_sync_on_launch": False,
        "external_purchase_links": True, "external_purchase_geo_gated": True, "target_api_level": 36, "elf_16kb_verified": True,
        "uses_iap": True, "play_billing_library_major": 8, "purchase_ack_within_3_days": True,
        "developer_account_type": "personal", "closed_testing_testers": 12, "closed_testing_days": 14,
        "vitals": {"crash_rate_pct": 0.42, "anr_rate_pct": 0.19, "per_device_crash_pct": 1.2, "per_device_anr_pct": 0.5, "excessive_wakelock_pct": 0.8, "lmk_rate_pct": 0.3},
        "has_loot_boxes": True, "pre_purchase_odds_disclosed": True, "uses_paid_virtual_currency": True,
        "eu_cpc_real_money_equivalent_displayed": True, "uses_ads": True, "cmp_ump_consent_before_ads": True,
        "tracks_users": True, "att_prompt_configured": True,
    }


def _write_device_trace(path: Path, header: dict | str, rows: list[str]) -> Path:
    hdr = header if isinstance(header, str) else json.dumps(header, separators=(",", ":"))
    path.write_bytes((hdr + "\n" + "\n".join(rows) + "\n").encode("utf-8"))
    return path


class MobileReleasePipelineTests(unittest.TestCase):
    def test_doctor_exits_zero(self) -> None:
        rc, res = _run_cli(["doctor", "--timeout", "1.0"])
        self.assertEqual(rc, 0)
        self.assertTrue(res["valid"])
        self.assertIn("adb", res["tools"])
        self.assertIn("xcodebuild", res["tools"])

    def test_audit_android_bundle_elf_zip_manifest_size_and_jni_entry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            good_aab = root / "good.aab"
            _write_aligned_aab(good_aab, _make_elf64(16384), VALID_MANIFEST_XML)
            rc, res = _run_cli(["audit-android-bundle", str(good_aab)])
            self.assertEqual(rc, 0, res)
            self.assertEqual(res["warnings"], [])

            bad_elf = root / "bad4k.aab"
            _write_aligned_aab(bad_elf, _make_elf64(4096, 0x1000, 0x1000), VALID_MANIFEST_XML)
            rc_4k, res_4k = _run_cli(["audit-android-bundle", str(bad_elf)])
            self.assertEqual(rc_4k, 1)
            self.assertIn("fails 16 KB alignment", "\n".join(res_4k["errors"]))

            bad_zip = root / "bad_zip.aab"
            _write_aligned_aab(bad_zip, _make_elf64(16384), VALID_MANIFEST_XML, raw_so_unaligned=True)
            self.assertIn("ZIP data offset", "\n".join(_run_cli(["audit-android-bundle", str(bad_zip)])[1]["errors"]))

            no_arm64 = root / "x86_only.aab"
            with zipfile.ZipFile(no_arm64, "w") as zf:
                zf.writestr("base/lib/x86_64/libgame.so", _make_elf64(16384), compress_type=zipfile.ZIP_DEFLATED)
            self.assertIn("arm64-v8a", "\n".join(_run_cli(["audit-android-bundle", str(no_arm64)])[1]["errors"]))

            bad_man = '<manifest xmlns:android="http://schemas.android.com/apk/res/android"><uses-sdk android:targetSdkVersion="34"/><application android:debuggable="true" android:usesCleartextTraffic="true"/></manifest>\n'
            bad_man_aab = root / "bad_man.aab"
            _write_aligned_aab(bad_man_aab, _make_elf64(16384), bad_man, include_symbols=False)
            rc_m, res_m = _run_cli(["audit-android-bundle", str(bad_man_aab), "--max-base-mb", "0.0001"])
            self.assertEqual(rc_m, 1)
            joined = "\n".join(res_m["errors"])
            for tok in ("debuggable='true'", "usesCleartextTraffic='true'", "targetSdkVersion=34", "exceeds 0.00 MB cap"):
                self.assertIn(tok, joined)
            self.assertTrue(res_m["warnings"])

            jni_sym = b"\x00Java_com_studio_MainActivity_n_1onCreate\x00"
            good_apk = root / "good_jni.apk"
            with zipfile.ZipFile(good_apk, "w") as zf:
                zf.writestr("AndroidManifest.xml", VALID_MANIFEST_XML.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
                zf.writestr("lib/arm64-v8a/libapp.so", _make_elf64(16384, extra=jni_sym), compress_type=zipfile.ZIP_DEFLATED)
                zf.writestr("lib/x86_64/libapp.so", _make_elf64(16384, extra=jni_sym), compress_type=zipfile.ZIP_DEFLATED)
            rc_j, res_j = _run_cli(["audit-android-bundle", str(good_apk), "--check-jni-entry"])
            self.assertEqual(rc_j, 0, res_j)
            self.assertEqual(res_j["summary"]["jni_entry"]["abis_verified"], ["arm64-v8a", "x86_64"])

            bad_apk = root / "missing_x86_jni.apk"
            with zipfile.ZipFile(bad_apk, "w") as zf:
                zf.writestr("AndroidManifest.xml", VALID_MANIFEST_XML.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
                zf.writestr("lib/arm64-v8a/libapp.so", _make_elf64(16384, extra=jni_sym), compress_type=zipfile.ZIP_DEFLATED)
                zf.writestr("lib/x86_64/libapp.so", _make_elf64(16384, extra=b"\x00Java_com_studio_MainActivity_n_1onStart\x00"), compress_type=zipfile.ZIP_DEFLATED)
            rc_jb, res_jb = _run_cli(["audit-android-bundle", str(bad_apk), "--check-jni-entry"])
            self.assertEqual(rc_jb, 1)
            self.assertIn("x86_64", "\n".join(res_jb["errors"]))

    def test_audit_ios_privacy_valid_and_invalid(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            xc, ip = root / "PrivacyInfo.xcprivacy", root / "Info.plist"
            xc.write_bytes(plistlib.dumps({
                "NSPrivacyTracking": True, "NSPrivacyTrackingDomains": ["ads.example.invalid"], "NSPrivacyCollectedDataTypes": [],
                "NSPrivacyAccessedAPITypes": [
                    {"NSPrivacyAccessedAPIType": "NSPrivacyAccessedAPICategoryUserDefaults", "NSPrivacyAccessedAPITypeReasons": ["CA92.1"]},
                    {"NSPrivacyAccessedAPIType": "NSPrivacyAccessedAPICategoryFileTimestamp", "NSPrivacyAccessedAPITypeReasons": ["DDA9.1"]},
                ],
            }))
            ip.write_bytes(plistlib.dumps({
                "CFBundleShortVersionString": "1.0.0", "CFBundleVersion": "10",
                "NSUserTrackingUsageDescription": "Measure campaign attribution without selling data.",
                "ITSAppUsesNonExemptEncryption": False,
            }))
            rc, res = _run_cli(["audit-ios-privacy", str(root)])
            self.assertEqual(rc, 0, res)
            self.assertTrue(res["summary"]["info_plist_checked"])

            xc.write_bytes(plistlib.dumps({
                "NSPrivacyTracking": True, "NSPrivacyTrackingDomains": [], "NSPrivacyCollectedDataTypes": [],
                "NSPrivacyAccessedAPITypes": [{"NSPrivacyAccessedAPIType": "NSPrivacyAccessedAPICategoryUserDefaults", "NSPrivacyAccessedAPITypeReasons": ["BAD.1"]}],
            }))
            ip.write_bytes(plistlib.dumps({"CFBundleShortVersionString": "1.0.0"}))
            rc_bad, res_bad = _run_cli(["audit-ios-privacy", str(xc), "--info-plist", str(ip)])
            self.assertEqual(rc_bad, 1)
            joined = "\n".join(res_bad["errors"])
            for tok in ("NSPrivacyTrackingDomains", "invalid reason 'BAD.1'", "NSUserTrackingUsageDescription", "CFBundleVersion"):
                self.assertIn(tok, joined)

    def test_audit_mobile_project_all_five_engines(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            gd = root / "godot"
            gd.mkdir()
            (gd / "project.godot").write_text("[rendering]\ntextures/vram_compression/import_etc2_astc=true\n", encoding="utf-8")
            (gd / "export_presets.cfg").write_text('[preset.0]\nplatform="Android"\narchitectures/arm64-v8a=true\nexport_format=1\nkeystore/release_password=""\n', encoding="utf-8")
            self.assertEqual(_run_cli(["audit-mobile-project", str(gd), "--engine", "godot"])[0], 0)
            (gd / "project.godot").write_text("[application]\n", encoding="utf-8")
            (gd / "export_presets.cfg").write_text('[preset.0]\nplatform="Android"\nkeystore/release_password="leaked"\n', encoding="utf-8")
            rc_gd, res_gd = _run_cli(["audit-mobile-project", str(gd), "--engine", "godot"])
            self.assertEqual(rc_gd, 1)
            self.assertIn("import_etc2_astc=true", "\n".join(res_gd["errors"]))
            self.assertIn("hardcoded keystore", "\n".join(res_gd["errors"]))

            un = root / "unity"
            (un / "ProjectSettings").mkdir(parents=True)
            (un / "Packages").mkdir()
            (un / "ProjectSettings/ProjectSettings.asset").write_text("AndroidTargetSdkVersion: 36\nkeystorePass: \n", encoding="utf-8")
            (un / "Packages/manifest.json").write_text(json.dumps({"dependencies": {"com.unity.purchasing": "5.4.3"}}), encoding="utf-8")
            self.assertEqual(_run_cli(["audit-mobile-project", str(un), "--engine", "unity"])[0], 0)
            (un / "ProjectSettings/ProjectSettings.asset").write_text("AndroidTargetSdkVersion: 34\nkeystorePass: hunter2\n", encoding="utf-8")
            rc_un, res_un = _run_cli(["audit-mobile-project", str(un), "--engine", "unity"])
            self.assertEqual(rc_un, 1)
            self.assertIn("AndroidTargetSdkVersion=34", "\n".join(res_un["errors"]))

            ue = root / "unreal"
            (ue / "Config/Android").mkdir(parents=True)
            (ue / "Config/DefaultEngine.ini").write_text("[/Script/AndroidRuntimeSettings.AndroidRuntimeSettings]\nTargetSDKVersion=36\n", encoding="utf-8")
            (ue / "Config/Android/AndroidEngine.ini").write_text("[/Script/Engine.RendererSettings]\nr.Vulkan.AllowPSOPrecaching=1\n", encoding="utf-8")
            self.assertEqual(_run_cli(["audit-mobile-project", str(ue), "--engine", "unreal"])[0], 0)
            (ue / "Config/DefaultEngine.ini").write_text("TargetSDKVersion=34\nKeyStorePassword=secretpass\n", encoding="utf-8")
            self.assertEqual(_run_cli(["audit-mobile-project", str(ue), "--engine", "unreal"])[0], 1)

            wb = root / "web"
            wb.mkdir()
            (wb / "index.html").write_text('<meta name="viewport" content="width=device-width, viewport-fit=cover"><style>body{padding:env(safe-area-inset-top)}</style>', encoding="utf-8")
            (wb / "capacitor.config.json").write_text('{"server":{"cleartext":false}}', encoding="utf-8")
            self.assertEqual(_run_cli(["audit-mobile-project", str(wb), "--engine", "web"])[0], 0)
            (wb / "index.html").write_text("<html></html>", encoding="utf-8")
            (wb / "capacitor.config.json").write_text('{"server":{"cleartext":true}}', encoding="utf-8")
            self.assertEqual(_run_cli(["audit-mobile-project", str(wb), "--engine", "web"])[0], 1)

            cu = root / "custom"
            cu.mkdir()
            (cu / "engine_manifest.json").write_text(json.dumps({"mobile_targets": ["android", "ios"]}), encoding="utf-8")
            self.assertEqual(_run_cli(["audit-mobile-project", str(cu), "--engine", "custom"])[0], 0)

    def test_audit_mobile_storefront_rules_and_vitals(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mf = Path(tmp) / "storefront.json"
            sf = {**_valid_storefront(), "setup_prerequisites": list(mah.MOBILE_SETUP_PREREQUISITES)}
            mf.write_text(json.dumps(sf), encoding="utf-8")
            self.assertEqual(_run_cli(["audit-mobile-storefront", str(mf)])[0], 0)

            bad = _valid_storefront()
            bad.update(xcode_major=16, target_api_level=35, play_billing_library_major=7, sign_in_with_apple=False,
                       external_account_deletion_url="", auto_sync_on_launch=True, pre_purchase_odds_disclosed=False, closed_testing_testers=8)
            bad["vitals"].update(crash_rate_pct=1.25, anr_rate_pct=0.52, excessive_wakelock_pct=6.0)
            mf.write_text(json.dumps(bad), encoding="utf-8")
            rc_bad, res_bad = _run_cli(["audit-mobile-storefront", str(mf)])
            self.assertEqual(rc_bad, 1)
            joined = "\n".join(res_bad["errors"])
            for token in ("Xcode 26", "API 36", "Billing 8", "Guideline 4.8", "external_account_deletion_url", "auto_sync_on_launch", "pre_purchase_odds_disclosed", "12 testers", "crash_rate_pct", "anr_rate_pct", "excessive_wakelock_pct"):
                self.assertIn(token, joined)

    def test_audit_mobile_soak_sustained_budget_and_thermals(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            good_csv = root / "good_soak.csv"
            rows = ["timestamp_s,frame_ms,thermal_state,ram_mb"] + [f"{i * 12},{9.2 if i < 90 else 10.2},nominal,950" for i in range(100)]
            good_csv.write_text("\n".join(rows) + "\n", encoding="utf-8")
            self.assertEqual(_run_cli(["audit-mobile-soak", str(good_csv), "--target-fps", "60", "--max-ram-mb", "1500"])[0], 0)

            bad_json = root / "bad_soak.json"
            bad_json.write_text(json.dumps({"frames_ms": [13.5] * 20, "duration_minutes": 5.0, "thermal_states": ["nominal", "critical"], "peak_ram_mb": 2200.0}), encoding="utf-8")
            rc_bad, res_bad = _run_cli(["audit-mobile-soak", str(bad_json), "--target-fps", "60", "--max-ram-mb", "1800"])
            self.assertEqual(rc_bad, 1)
            for tok in ("Sustained budget breach", "thermal plateau window", "critical", "Peak RAM"):
                self.assertIn(tok, "\n".join(res_bad["errors"]))

    def test_audit_device_soak_origin_verified_work_drift_sha_pii_and_budgets(self) -> None:
        sha_a, sha_b = "a" * 40, "b" * 40
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ios_h = {"source": "physical", "platform": "ios", "commit": sha_a, "build_id": "ios-101", "model": "iPhone15,2", "os": "iOS 19.0", "driver": "Apple Metal", "soc": "A17", "ram_gb": 6, "scene_loads_ms": {"hub": 1800}, "thin_shell_mb": 950}
            and_h = {"source": "physical", "platform": "android", "commit": sha_a, "build_id": "and-101", "model": "Pixel 9", "os": "Android 16", "driver": "Mali-G715", "soc": "Tensor", "gpu": "Mali-G715", "ram_gb": 8, "scene_loads_ms": {"hub": 2100}, "thin_shell_mb": 1024}
            ios_rows = [f"{i + 1},16667,9200,980,nominal,0,0" for i in range(60)]
            and_rows = [f"{i + 1},16667,9500,1100,none,0,0" for i in range(60)]
            ios_p = _write_device_trace(root / "ios.trace", ios_h, ios_rows)
            and_p = _write_device_trace(root / "android.trace", and_h, and_rows)

            rc, res = _run_cli(["audit-device-soak", str(ios_p), str(and_p), "--target-fps", "60", "--min-minutes", "0.01"])
            self.assertEqual(rc, 0, res)
            self.assertFalse(res["origin_verified"])
            self.assertAlmostEqual(res["traces"]["ios"]["metrics"]["fps_1pct_low"], 1000.0 / 16.667, delta=0.2)

            and_drift = _write_device_trace(root / "drift.trace", and_h, [f"{i + 1},16667,{8000 if i < 30 else 10600},1100,none,0,0" for i in range(60)])
            rc_d, res_d = _run_cli(["audit-device-soak", str(and_drift), "--min-minutes", "0.01"])
            self.assertEqual(rc_d, 1)
            self.assertFalse(res_d["origin_verified"])
            self.assertIn("work_us 1st-vs-5th fifth drift", "\n".join(res_d["errors"]))

            dup_p = _write_device_trace(root / "dup.trace", '{"source":"physical","source":"physical"}', ios_rows[:5])
            self.assertIn("duplicate JSON key", "\n".join(_run_cli(["audit-device-soak", str(dup_p), "--min-minutes", "0.001"])[1]["errors"]))

            bad_meta = {**and_h, "commit": sha_b, "model": "Android Emulator", "serial_number": "SN-1234", "scene_loads_ms": {"main": 3694}, "thin_shell_mb": 2400}
            bad_p = _write_device_trace(root / "bad.trace", bad_meta, and_rows)
            rc_b, res_b = _run_cli(["audit-device-soak", str(ios_p), str(bad_p), "--min-minutes", "0.01"])
            self.assertEqual(rc_b, 1)
            joined = "\n".join(res_b["errors"])
            for tok in ("synthetic/placeholder", "serial_number", "3694.0 ms exceeds 2500.0 ms", "2400.0 MB exceeds 2048.0 MB", "commit SHA mismatch"):
                self.assertIn(tok, joined)

    def test_software_gl_classifier_and_severe_gpu_stall_guard(self) -> None:
        for sw in ("SwiftShader", "llvmpipe (LLVM 17)", "softpipe", "lavapipe", "Mesa swrast", "Android PixelFlinger", "Software Rasterizer", "Microsoft Basic Render Driver"):
            rep = pms.classify_gpu_renderer(sw, "Google")
            self.assertFalse(rep["valid"], sw)
            self.assertTrue(rep["is_software_renderer"], sw)
        for hw_r, hw_v in (
            ("Adreno (TM) 750", "Qualcomm"), ("Mali-G720", "ARM"), ("Immortalis-G720", "ARM"),
            ("PowerVR BXM-8-256", "Imagination"), ("Samsung Xclipse 940", "Samsung"),
            ("NVIDIA GeForce RTX 5080", "NVIDIA"), ("Intel Iris Xe Graphics", "Intel"), ("virgl (Mesa)", "Mesa"),
        ):
            rep = pms.classify_gpu_renderer(hw_r, hw_v, command_issue_ns=0, gpu_ns=-1)
            self.assertTrue(rep["valid"], (hw_r, rep))
            self.assertFalse(rep["is_software_renderer"])
            self.assertFalse(rep["severe_gpu_stall"])

        rc_st, res_st = _run_cli(["check-gpu-renderer", "--renderer", "Adreno 750", "--vendor", "Qualcomm", "--gpu-ns", "2000000000"])
        self.assertEqual(rc_st, 1)
        self.assertTrue(res_st["severe_gpu_stall"])
        self.assertFalse(res_st["is_software_renderer"])

    def test_bootstrap_orchestrator_and_gradle_directory_integration(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            gd_root = root / "gd_mobile"
            gd_res = gb.init_game(gd_root, title="Pocket Arena", mode="ai_first_autonomous", engine="godot", seed="Clockwork spire", mobile=True)
            self.assertTrue(gd_res["mobile"])
            prereqs = gd_res["mobile_setup_prerequisites"]
            self.assertTrue(isinstance(prereqs, list) and len(prereqs) >= 4)
            ledger = json.loads((gd_root / "game/feature_ledger.json").read_text(encoding="utf-8"))
            self.assertEqual(ledger["targets"], ["ios", "android"])
            self.assertIn("import_etc2_astc=true", (gd_root / "game/project.godot").read_text(encoding="utf-8"))
            self.assertEqual(json.loads((gd_root / "game/compliance/mobile_storefront.json").read_text(encoding="utf-8"))["setup_prerequisites"], prereqs)

            web_root = root / "web_mobile"
            gb.init_game(web_root, title="Pocket Web", mode="ai_first_autonomous", engine="web", seed="Neon grid", mobile=True)
            self.assertEqual(_run_cli(["audit-mobile-project", str(web_root / "game"), "--engine", "web"])[0], 0)

            android_dir = root / "android_proj"
            (android_dir / "lib/arm64-v8a").mkdir(parents=True)
            (android_dir / "lib/arm64-v8a/libgame.so").write_bytes(_make_elf64(16384))
            (android_dir / "AndroidManifest.xml").write_text(VALID_MANIFEST_XML, encoding="utf-8")
            (android_dir / "build.gradle").write_text('signingConfigs { release { storePassword "leakedpass" } }\n', encoding="utf-8")
            self.assertIn("hardcoded keystore", "\n".join(_run_cli(["audit-android-bundle", str(android_dir)])[1]["errors"]))

        dag = so.route_pipeline(REPO_ROOT, "mobile-game")
        self.assertEqual(dag["stage_count"], 4)
        self.assertIn("mobile-game-production", dag["stages"][0]["primary_skills"])


if __name__ == "__main__":
    unittest.main()
