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
from scripts import studio_orchestrator as so


def _make_elf64(p_align: int, p_offset: int = 0x4000, p_vaddr: int = 0x4000) -> bytes:
    buf = bytearray(0x4000 + 64)
    buf[0:4] = b"\x7fELF"
    buf[4] = 2
    buf[5] = 1
    buf[6] = 1
    struct.pack_into("<HHIQQQIHHHHHH", buf, 16, 3, 183, 1, 0, 64, 0, 0, 64, 56, 1, 0, 0, 0)
    struct.pack_into("<IIQQQQQQ", buf, 64, 1, 5, p_offset, p_vaddr, p_vaddr, 64, 64, p_align)
    return bytes(buf)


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
        if raw_so_unaligned:
            zf.writestr("base/lib/arm64-v8a/libgame.so", elf_bytes, compress_type=zipfile.ZIP_STORED)
        else:
            zf.writestr("base/lib/arm64-v8a/libgame.so", elf_bytes, compress_type=zipfile.ZIP_DEFLATED)


VALID_MANIFEST_XML = (
    '<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="com.studio.mobile">'
    '<uses-sdk android:minSdkVersion="25" android:targetSdkVersion="36"/>'
    '<application android:debuggable="false" android:usesCleartextTraffic="false"/>'
    "</manifest>\n"
)


def _valid_storefront() -> dict:
    return {
        "platforms": ["ios", "android"],
        "app_store": {"name": "Pocket Quest", "subtitle": "Tactical Arena", "keywords": "rpg,tactics,arena", "age_rating": "9+"},
        "google_play": {"title": "Pocket Quest", "short_description": "Turn-based pocket tactics.", "full_description": "Full tactical RPG built for mobile."},
        "xcode_major": 26,
        "privacy_manifest_verified": True,
        "third_party_login": True,
        "sign_in_with_apple": True,
        "account_creation": True,
        "in_app_account_deletion": True,
        "external_account_deletion_url": "https://example.invalid/account/delete",
        "has_non_consumables_or_subscriptions": True,
        "restore_purchases_button": True,
        "auto_sync_on_launch": False,
        "external_purchase_links": True,
        "external_purchase_geo_gated": True,
        "target_api_level": 36,
        "elf_16kb_verified": True,
        "uses_iap": True,
        "play_billing_library_major": 8,
        "purchase_ack_within_3_days": True,
        "developer_account_type": "personal",
        "closed_testing_testers": 12,
        "closed_testing_days": 14,
        "vitals": {"crash_rate_pct": 0.42, "anr_rate_pct": 0.19, "per_device_crash_pct": 1.2, "per_device_anr_pct": 0.5, "excessive_wakelock_pct": 0.8, "lmk_rate_pct": 0.3},
        "has_loot_boxes": True,
        "pre_purchase_odds_disclosed": True,
        "uses_paid_virtual_currency": True,
        "eu_cpc_real_money_equivalent_displayed": True,
        "uses_ads": True,
        "cmp_ump_consent_before_ads": True,
        "tracks_users": True,
        "att_prompt_configured": True,
    }


class MobileReleasePipelineTests(unittest.TestCase):
    def test_doctor_exits_zero(self) -> None:
        rc, res = _run_cli(["doctor", "--timeout", "1.0"])
        self.assertEqual(rc, 0)
        self.assertTrue(res["valid"])
        self.assertIn("adb", res["tools"])
        self.assertIn("xcodebuild", res["tools"])

    def test_audit_android_bundle_elf_zip_manifest_and_size(self) -> None:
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

            bad_zip_off = root / "bad_zip.aab"
            _write_aligned_aab(bad_zip_off, _make_elf64(16384), VALID_MANIFEST_XML, raw_so_unaligned=True)
            rc_zip, res_zip = _run_cli(["audit-android-bundle", str(bad_zip_off)])
            self.assertEqual(rc_zip, 1)
            self.assertIn("ZIP data offset", "\n".join(res_zip["errors"]))

            no_arm64 = root / "x86_only.aab"
            with zipfile.ZipFile(no_arm64, "w") as zf:
                zf.writestr("base/lib/x86_64/libgame.so", _make_elf64(16384), compress_type=zipfile.ZIP_DEFLATED)
            rc_abi, res_abi = _run_cli(["audit-android-bundle", str(no_arm64)])
            self.assertEqual(rc_abi, 1)
            self.assertIn("arm64-v8a", "\n".join(res_abi["errors"]))

            bad_manifest = (
                '<manifest xmlns:android="http://schemas.android.com/apk/res/android">'
                '<uses-sdk android:targetSdkVersion="34"/>'
                '<application android:debuggable="true" android:usesCleartextTraffic="true"/>'
                "</manifest>\n"
            )
            bad_man_aab = root / "bad_man.aab"
            _write_aligned_aab(bad_man_aab, _make_elf64(16384), bad_manifest, include_symbols=False)
            rc_m, res_m = _run_cli(["audit-android-bundle", str(bad_man_aab), "--max-base-mb", "0.0001"])
            self.assertEqual(rc_m, 1)
            joined = "\n".join(res_m["errors"])
            self.assertIn("debuggable='true'", joined)
            self.assertIn("usesCleartextTraffic='true'", joined)
            self.assertIn("targetSdkVersion=34", joined)
            self.assertIn("exceeds 0.00 MB cap", joined)
            self.assertTrue(res_m["warnings"])

    def test_audit_ios_privacy_valid_and_invalid(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            xc = root / "PrivacyInfo.xcprivacy"
            ip = root / "Info.plist"
            xc.write_bytes(plistlib.dumps({
                "NSPrivacyTracking": True,
                "NSPrivacyTrackingDomains": ["ads.example.invalid"],
                "NSPrivacyCollectedDataTypes": [],
                "NSPrivacyAccessedAPITypes": [
                    {"NSPrivacyAccessedAPIType": "NSPrivacyAccessedAPICategoryUserDefaults", "NSPrivacyAccessedAPITypeReasons": ["CA92.1"]},
                    {"NSPrivacyAccessedAPIType": "NSPrivacyAccessedAPICategoryFileTimestamp", "NSPrivacyAccessedAPITypeReasons": ["DDA9.1"]},
                ],
            }))
            ip.write_bytes(plistlib.dumps({
                "CFBundleShortVersionString": "1.0.0",
                "CFBundleVersion": "10",
                "NSUserTrackingUsageDescription": "Measure campaign attribution without selling data.",
                "ITSAppUsesNonExemptEncryption": False,
            }))
            rc, res = _run_cli(["audit-ios-privacy", str(root)])
            self.assertEqual(rc, 0, res)
            self.assertTrue(res["summary"]["info_plist_checked"])

            xc.write_bytes(plistlib.dumps({
                "NSPrivacyTracking": True,
                "NSPrivacyTrackingDomains": [],
                "NSPrivacyCollectedDataTypes": [],
                "NSPrivacyAccessedAPITypes": [
                    {"NSPrivacyAccessedAPIType": "NSPrivacyAccessedAPICategoryUserDefaults", "NSPrivacyAccessedAPITypeReasons": ["BAD.1"]},
                ],
            }))
            ip.write_bytes(plistlib.dumps({"CFBundleShortVersionString": "1.0.0"}))
            rc_bad, res_bad = _run_cli(["audit-ios-privacy", str(xc), "--info-plist", str(ip)])
            self.assertEqual(rc_bad, 1)
            joined = "\n".join(res_bad["errors"])
            self.assertIn("NSPrivacyTrackingDomains", joined)
            self.assertIn("invalid reason 'BAD.1'", joined)
            self.assertIn("NSUserTrackingUsageDescription", joined)
            self.assertIn("CFBundleVersion", joined)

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
            self.assertIn("hardcoded keystore", "\n".join(res_un["errors"]))

            ue = root / "unreal"
            (ue / "Config/Android").mkdir(parents=True)
            (ue / "Config/DefaultEngine.ini").write_text("[/Script/AndroidRuntimeSettings.AndroidRuntimeSettings]\nTargetSDKVersion=36\n", encoding="utf-8")
            (ue / "Config/Android/AndroidEngine.ini").write_text("[/Script/Engine.RendererSettings]\nr.Vulkan.AllowPSOPrecaching=1\n", encoding="utf-8")
            self.assertEqual(_run_cli(["audit-mobile-project", str(ue), "--engine", "unreal"])[0], 0)
            (ue / "Config/DefaultEngine.ini").write_text("TargetSDKVersion=34\nKeyStorePassword=secretpass\n", encoding="utf-8")
            rc_ue, res_ue = _run_cli(["audit-mobile-project", str(ue), "--engine", "unreal"])
            self.assertEqual(rc_ue, 1)
            self.assertIn("TargetSDKVersion=34", "\n".join(res_ue["errors"]))

            wb = root / "web"
            wb.mkdir()
            (wb / "index.html").write_text('<meta name="viewport" content="width=device-width, viewport-fit=cover"><style>body{padding:env(safe-area-inset-top)}</style>', encoding="utf-8")
            (wb / "capacitor.config.json").write_text('{"server":{"cleartext":false}}', encoding="utf-8")
            self.assertEqual(_run_cli(["audit-mobile-project", str(wb), "--engine", "web"])[0], 0)
            (wb / "index.html").write_text("<html></html>", encoding="utf-8")
            (wb / "capacitor.config.json").write_text('{"server":{"cleartext":true}}', encoding="utf-8")
            rc_wb, res_wb = _run_cli(["audit-mobile-project", str(wb), "--engine", "web"])
            self.assertEqual(rc_wb, 1)
            self.assertIn("viewport-fit=cover", "\n".join(res_wb["errors"]))
            self.assertIn("cleartext", "\n".join(res_wb["errors"]))

            cu = root / "custom"
            cu.mkdir()
            (cu / "engine_manifest.json").write_text(json.dumps({"mobile_targets": ["android", "ios"]}), encoding="utf-8")
            self.assertEqual(_run_cli(["audit-mobile-project", str(cu), "--engine", "custom"])[0], 0)

    def test_audit_mobile_storefront_rules_and_vitals(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mf = Path(tmp) / "storefront.json"
            sf_with_notes = _valid_storefront()
            sf_with_notes["setup_prerequisites"] = list(mah.MOBILE_SETUP_PREREQUISITES)
            mf.write_text(json.dumps(sf_with_notes), encoding="utf-8")
            rc, res = _run_cli(["audit-mobile-storefront", str(mf)])
            self.assertEqual(rc, 0, res)

            bad = _valid_storefront()
            bad["xcode_major"] = 16
            bad["target_api_level"] = 35
            bad["play_billing_library_major"] = 7
            bad["sign_in_with_apple"] = False
            bad["external_account_deletion_url"] = ""
            bad["auto_sync_on_launch"] = True
            bad["pre_purchase_odds_disclosed"] = False
            bad["closed_testing_testers"] = 8
            bad["vitals"]["crash_rate_pct"] = 1.25
            bad["vitals"]["anr_rate_pct"] = 0.52
            bad["vitals"]["excessive_wakelock_pct"] = 6.0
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
            rows = ["timestamp_s,frame_ms,thermal_state,ram_mb"]
            for i in range(100):
                rows.append(f"{i * 12},{9.2 if i < 90 else 10.2},nominal,950")
            good_csv.write_text("\n".join(rows) + "\n", encoding="utf-8")
            rc, res = _run_cli(["audit-mobile-soak", str(good_csv), "--target-fps", "60", "--max-ram-mb", "1500"])
            self.assertEqual(rc, 0, res)

            bad_json = root / "bad_soak.json"
            bad_json.write_text(json.dumps({
                "frames_ms": [13.5] * 20,
                "duration_minutes": 5.0,
                "thermal_states": ["nominal", "critical"],
                "peak_ram_mb": 2200.0,
            }), encoding="utf-8")
            rc_bad, res_bad = _run_cli(["audit-mobile-soak", str(bad_json), "--target-fps", "60", "--max-ram-mb", "1800"])
            self.assertEqual(rc_bad, 1)
            joined = "\n".join(res_bad["errors"])
            self.assertIn("Sustained budget breach", joined)
            self.assertIn("thermal plateau window", joined)
            self.assertIn("critical", joined)
            self.assertIn("Peak RAM", joined)

    def test_bootstrap_orchestrator_and_gradle_directory_integration(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            gd_root = root / "gd_mobile"
            gd_res = gb.init_game(gd_root, title="Pocket Arena", mode="ai_first_autonomous", engine="godot", seed="Clockwork spire", mobile=True)
            self.assertTrue(gd_res["mobile"])
            prereqs = gd_res["mobile_setup_prerequisites"]
            self.assertTrue(isinstance(prereqs, list) and len(prereqs) >= 4)
            prereq_text = "\n".join(prereqs).lower()
            for token in ("api 36", "adb", "bundletool", "xcode 26", "xcodebuild", "fastlane", "mobile_release_pipeline.py doctor", "15-30 min", "app store connect", "google play console", "godot 4.7", "ue 5.8", "eu dma"):
                self.assertIn(token, prereq_text)
            ledger = json.loads((gd_root / "game/feature_ledger.json").read_text(encoding="utf-8"))
            self.assertEqual(ledger["targets"], ["ios", "android"])
            self.assertIn("F004_mobile_safe_area_and_thermal", [f["id"] for f in ledger["features"]])
            self.assertIn("import_etc2_astc=true", (gd_root / "game/project.godot").read_text(encoding="utf-8"))
            sf_disk = json.loads((gd_root / "game/compliance/mobile_storefront.json").read_text(encoding="utf-8"))
            self.assertEqual(sf_disk["setup_prerequisites"], prereqs)

            dry_mob = gb.init_game(root / "gd_dry", title="Dry", mode="ai_first_autonomous", engine="godot", seed="Seed", mobile=True, dry_run=True)
            self.assertEqual(dry_mob["mobile_setup_prerequisites"], prereqs)
            desk_res = gb.init_game(root / "gd_desktop", title="Desk", mode="ai_first_autonomous", engine="godot", seed="Seed", mobile=False, dry_run=True)
            self.assertNotIn("mobile_setup_prerequisites", desk_res)

            web_root = root / "web_mobile"
            gb.init_game(web_root, title="Pocket Web", mode="ai_first_autonomous", engine="web", seed="Neon grid", mobile=True)
            self.assertIn("viewport-fit=cover", (web_root / "game/web/index.html").read_text(encoding="utf-8"))
            rc_web, res_web = _run_cli(["audit-mobile-project", str(web_root / "game"), "--engine", "web"])
            self.assertEqual(rc_web, 0, res_web)

            android_dir = root / "android_proj"
            (android_dir / "lib/arm64-v8a").mkdir(parents=True)
            (android_dir / "lib/arm64-v8a/libgame.so").write_bytes(_make_elf64(16384))
            (android_dir / "AndroidManifest.xml").write_text(VALID_MANIFEST_XML, encoding="utf-8")
            (android_dir / "build.gradle").write_text('signingConfigs { release { storePassword "leakedpass" } }\n', encoding="utf-8")
            rc_dir, res_dir = _run_cli(["audit-android-bundle", str(android_dir)])
            self.assertEqual(rc_dir, 1)
            self.assertIn("hardcoded keystore", "\n".join(res_dir["errors"]))

        dag = so.route_pipeline(REPO_ROOT, "mobile-game")
        self.assertEqual(dag["stage_count"], 4)
        self.assertIn("mobile-game-production", dag["stages"][0]["primary_skills"])

        routed = so.route_prompt(REPO_ROOT, "Ship our Unity Android AAB and iOS TestFlight build with StoreKit 2 and Play Billing", engine="unity")
        assigned = [a["role_id"] for a in routed["assignments"]]
        self.assertIn("release_engineer", assigned)
        rel_asgn = next(a for a in routed["assignments"] if a["role_id"] == "release_engineer")
        ref_names = [r["name"] for r in rel_asgn["toolkit_on_demand"]["engine_references"]]
        self.assertIn("unity-mobile", ref_names)


if __name__ == "__main__":
    unittest.main()
