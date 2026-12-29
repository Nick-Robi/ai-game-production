from __future__ import annotations

from html import escape as html_escape
import json
from pathlib import Path
import plistlib
import re
import struct
from typing import Any
import xml.etree.ElementTree as ET
import zipfile

SCHEMA_VERSION = "1.0.0"
PAGE_SIZE_16KB = 16384
MIN_ANDROID_TARGET_SDK = 36
MIN_PLAY_BILLING_MAJOR = 8
MIN_XCODE_MAJOR = 26
VALID_APPLE_AGE_RATINGS = frozenset({"4+", "9+", "13+", "16+", "18+"})
ANDROID_VITALS_MAX_CRASH_PCT, ANDROID_VITALS_MAX_ANR_PCT = 1.09, 0.47
ANDROID_VITALS_MAX_DEVICE_PCT, ANDROID_VITALS_MAX_WAKELOCK_PCT, ANDROID_VITALS_MAX_LMK_PCT = 8.0, 5.0, 1.0
ANDROID_NS = "{http://schemas.android.com/apk/res/android}"

APPLE_REQUIRED_REASON_APIS: dict[str, frozenset[str]] = {
    "NSPrivacyAccessedAPICategoryFileTimestamp": frozenset({"DDA9.1", "C617.1", "3B52.1", "0A2A.1"}),
    "NSPrivacyAccessedAPICategorySystemBootTime": frozenset({"35F9.1", "8FFB.1", "3D61.1"}),
    "NSPrivacyAccessedAPICategoryDiskSpace": frozenset({"85F4.1", "E174.1", "7D9E.1", "B728.1"}),
    "NSPrivacyAccessedAPICategoryActiveKeyboards": frozenset({"3EC4.1", "54BD.1"}),
    "NSPrivacyAccessedAPICategoryUserDefaults": frozenset({"CA92.1", "1C8F.1", "C56D.1", "AC6B.1"}),
}

HARDCODED_SECRET_RE = re.compile(
    r"(?:^|[; \t{])(?:keystore/release_password|keystorePass|keyaliasPass|storePassword|keyPassword|KeyStorePassword)[ \t]*(?:=|:|[ \t])[ \t]*([^;}\r\n]+)"
)
_ENV_PREFIXES = ("$", "<", "system.getenv", "system.getproperty", "providers.", "project.findproperty", "os.environ", "env.")
_SO_ABI_RE = re.compile(r"(?:^|/)lib/([^/]+)/[^/]+\.so$", re.IGNORECASE)
_EMPTY_SECRETS = frozenset({"", "null", "none", "true", "false"})
_BAD_CLEARTEXT_RE = re.compile(r"""(?:"cleartext"\s*:\s*true|\bcleartext\s*:\s*true|\ballowMixedContent\s*:\s*true|"allowMixedContent"\s*:\s*true)""")


def _result(errors: list[str], warnings: list[str], summary: dict[str, Any]) -> dict[str, Any]:
    return {"schema_version": SCHEMA_VERSION, "valid": not errors, "errors": errors, "warnings": warnings, "summary": summary}


def _find_hardcoded_secrets(text: str, rel_label: str) -> list[str]:
    findings: list[str] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        if not (match := HARDCODED_SECRET_RE.search(line)):
            continue
        raw = match.group(1).strip().rstrip(",;").strip()
        if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ('"', "'"):
            raw = raw[1:-1].strip()
        low = raw.lower()
        if low not in _EMPTY_SECRETS and not low.startswith(_ENV_PREFIXES):
            findings.append(f"{rel_label}:{lineno}: hardcoded keystore/signing password detected (use CI env vars instead)")
    return findings


def _xml_attr(elem: ET.Element, name: str) -> str | None:
    return next((elem.attrib[k] for k in (f"{ANDROID_NS}{name}", f"android:{name}", name) if k in elem.attrib), None)


def check_elf_bytes_16kb(data: bytes, label: str) -> tuple[bool, list[str], list[dict[str, Any]]]:
    if len(data) < 64 or data[:4] != b"\x7fELF":
        return False, [f"{label}: not a valid ELF binary"], []
    ei_class, ei_data = data[4], data[5]
    if ei_class != 2 or ei_data not in (1, 2):
        return False, [f"{label}: expected 64-bit ELF with valid endianness (class={ei_class}, data={ei_data})"], []
    endian = "<" if ei_data == 1 else ">"
    e_phoff = struct.unpack_from(f"{endian}Q", data, 32)[0]
    e_phentsize, e_phnum = struct.unpack_from(f"{endian}HH", data, 54)
    if e_phentsize < 56 or e_phoff + e_phentsize * e_phnum > len(data):
        return False, [f"{label}: invalid ELF64 program header table"], []
    errors, segments = [], []
    for i in range(e_phnum):
        p_type, _pf, p_offset, p_vaddr, _pp, _pfs, _pms, p_align = struct.unpack_from(f"{endian}IIQQQQQQ", data, e_phoff + i * e_phentsize)
        if p_type != 1:
            continue
        aligned = p_align > 0 and (p_align & (p_align - 1)) == 0 and p_align >= PAGE_SIZE_16KB and (p_offset % PAGE_SIZE_16KB) == (p_vaddr % PAGE_SIZE_16KB)
        segments.append({"index": i, "p_align": p_align, "p_offset": p_offset, "p_vaddr": p_vaddr, "aligned_16kb": aligned})
        if not aligned:
            errors.append(f"{label}: PT_LOAD[{i}] fails 16 KB alignment (p_align={p_align}, offset%16K={p_offset % PAGE_SIZE_16KB}, vaddr%16K={p_vaddr % PAGE_SIZE_16KB})")
    if not segments:
        errors.append(f"{label}: zero PT_LOAD segments found")
    return not errors, errors, segments


def _zip_data_offset(raw_fp: Any, info: zipfile.ZipInfo) -> int | None:
    # WHY(platform): Android 15+ mmap requires uncompressed .so ZIP data offsets aligned to 16384 bytes.
    raw_fp.seek(info.header_offset)
    hdr = raw_fp.read(30)
    if len(hdr) < 30 or hdr[:4] != b"PK\x03\x04":
        return None
    fname_len, extra_len = struct.unpack("<HH", hdr[26:30])
    return info.header_offset + 30 + fname_len + extra_len


def _record_native_so(fname: str, raw_loader: Any, abis_found: set[str], so_checked: list[str], errors: list[str]) -> str | None:
    if not (m_abi := _SO_ABI_RE.search(fname)):
        return None
    abi = m_abi.group(1)
    abis_found.add(abi)
    so_checked.append(fname)
    if abi in ("arm64-v8a", "x86_64"):
        errors.extend(check_elf_bytes_16kb(raw_loader(), fname)[1])
    return abi


def _audit_manifest_xml(raw_xml: bytes, label: str, errors: list[str]) -> dict[str, Any]:
    info: dict[str, Any] = {"label": label, "format": "binary_or_proto"}
    if not raw_xml.strip():
        errors.append(f"{label}: empty Android manifest")
    if not raw_xml.lstrip().startswith(b"<"):
        return info
    info["format"] = "xml"
    try:
        root = ET.fromstring(raw_xml.decode("utf-8", errors="replace"))
    except ET.ParseError as exc:
        errors.append(f"{label}: invalid XML ({exc})")
        return info
    if root.tag != "manifest":
        errors.append(f"{label}: expected manifest root")
    app, uses_sdk = root.find("application"), root.find("uses-sdk")
    if app is not None:
        if (_xml_attr(app, "debuggable") or "").strip().lower() == "true":
            errors.append(f"{label}: android:debuggable='true' is prohibited in release builds")
        if (_xml_attr(app, "usesCleartextTraffic") or "").strip().lower() == "true":
            errors.append(f"{label}: android:usesCleartextTraffic='true' is prohibited in release builds")
    if uses_sdk is not None and (raw_target := (_xml_attr(uses_sdk, "targetSdkVersion") or "").strip()):
        try:
            target_sdk = int(raw_target)
            info["target_sdk_version"] = target_sdk
            if target_sdk < MIN_ANDROID_TARGET_SDK:
                errors.append(f"{label}: targetSdkVersion={target_sdk} < required Android 16 API {MIN_ANDROID_TARGET_SDK}")
        except ValueError:
            errors.append(f"{label}: invalid targetSdkVersion '{raw_target}'")
    return info


def audit_android_bundle(artifact_path: Path, *, max_base_mb: float = 200.0, max_install_pack_mb: float = 500.0) -> dict[str, Any]:
    errors, warnings, abis_found, so_checked, manifests = [], [], set(), [], []
    base_bytes, pack_bytes, has_debug_symbols = 0, {}, False
    if not artifact_path.exists():
        return _result([f"Android artifact or directory not found: {artifact_path}"], [], {})

    if artifact_path.is_file():
        try:
            with zipfile.ZipFile(artifact_path, "r") as zf, artifact_path.open("rb") as raw_fp:
                infos = zf.infolist()
                is_aab = artifact_path.suffix.lower() == ".aab" or any(i.filename.startswith(("base/", "BUNDLE-METADATA/")) for i in infos)
                has_base_prefix = any(i.filename.startswith("base/") for i in infos)
                for info in (item for item in infos if not item.is_dir()):
                    fname = info.filename.replace("\\", "/")
                    if fname.startswith("BUNDLE-METADATA/com.android.tools.build.debugsymbols/"):
                        has_debug_symbols = True
                    if fname.startswith("base/"):
                        base_bytes += info.compress_size
                    elif "/" in fname and fname.split("/", 1)[0] not in ("BUNDLE-METADATA", "META-INF", "lib", "res", "assets", "kotlin"):
                        top = fname.split("/", 1)[0]
                        pack_bytes[top] = pack_bytes.get(top, 0) + info.compress_size
                    abi = _record_native_so(fname, lambda n=info.filename: zf.read(n), abis_found, so_checked, errors)
                    if abi in ("arm64-v8a", "x86_64") and info.compress_type == zipfile.ZIP_STORED:
                        if (off := _zip_data_offset(raw_fp, info)) is None or off % PAGE_SIZE_16KB:
                            errors.append(f"{fname}: uncompressed ZIP data offset {off} is not 16 KB aligned")
                    if fname == "AndroidManifest.xml" or fname.endswith("/AndroidManifest.xml"):
                        manifests.append(_audit_manifest_xml(zf.read(info.filename), fname, errors))
                if not is_aab or not has_base_prefix:
                    base_bytes = artifact_path.stat().st_size
                if base_bytes / (1024 * 1024) > max_base_mb:
                    errors.append(f"Base module/APK size {base_bytes / (1024 * 1024):.2f} MB exceeds {max_base_mb:.2f} MB cap")
                for pack_name, pbytes in sorted(pack_bytes.items()):
                    if pbytes / (1024 * 1024) > max_install_pack_mb:
                        errors.append(f"Asset pack '{pack_name}' size {pbytes / (1024 * 1024):.2f} MB exceeds {max_install_pack_mb:.2f} MB cap")
                if is_aab and so_checked and not has_debug_symbols:
                    warnings.append("AAB contains native .so libraries without BUNDLE-METADATA/com.android.tools.build.debugsymbols/ symbols")
        except (OSError, zipfile.BadZipFile) as exc:
            errors.append(f"{artifact_path}: invalid APK/AAB archive ({exc})")
    elif artifact_path.is_dir():
        for fpath in sorted(path for path in artifact_path.rglob("*") if path.is_file()):
            rel = fpath.relative_to(artifact_path).as_posix()
            if _record_native_so(rel, fpath.read_bytes, abis_found, so_checked, errors) is not None:
                continue
            if fpath.name == "AndroidManifest.xml":
                manifests.append(_audit_manifest_xml(fpath.read_bytes(), rel, errors))
            elif fpath.name in ("build.gradle", "build.gradle.kts", "gradle.properties"):
                errors.extend(_find_hardcoded_secrets(fpath.read_text(encoding="utf-8", errors="replace"), rel))
    else:
        errors.append(f"Unsupported artifact path type: {artifact_path}")

    if not manifests:
        errors.append("Missing AndroidManifest.xml in Android artifact")
    for manifest in manifests:
        if manifest["format"] == "binary_or_proto":
            warnings.append(f"{manifest['label']}: binary manifest XML checks unverified")
    if so_checked and "arm64-v8a" not in abis_found:
        errors.append(f"Native .so libraries found ({sorted(abis_found)}) without required 64-bit arm64-v8a ABI")
    return _result(errors, warnings, {"abis_found": sorted(abis_found), "so_checked": len(so_checked), "base_mb": round(base_bytes / (1024 * 1024), 3), "manifests": manifests})


def _load_plist_dict(path: Path, errors: list[str]) -> dict[str, Any] | None:
    try:
        doc = plistlib.loads(path.read_bytes())
    except (OSError, plistlib.InvalidFileException, ValueError) as exc:
        errors.append(f"{path}: invalid plist ({exc})")
        return None
    if not isinstance(doc, dict):
        errors.append(f"{path.name}: root plist must be a dict")
        return None
    return doc


def audit_ios_privacy(privacy_path: Path, *, info_plist: Path | None = None) -> dict[str, Any]:
    xcprivacy = (privacy_path / "PrivacyInfo.xcprivacy") if privacy_path.is_dir() else privacy_path
    if not xcprivacy.is_file():
        return _result([f"PrivacyInfo.xcprivacy not found: {xcprivacy}"], [], {})
    errors, warnings = [], []
    if (doc := _load_plist_dict(xcprivacy, errors)) is None:
        return _result(errors, warnings, {})

    for key, typ in (("NSPrivacyTracking", bool), ("NSPrivacyTrackingDomains", list), ("NSPrivacyCollectedDataTypes", list), ("NSPrivacyAccessedAPITypes", list)):
        if key not in doc or not isinstance(doc[key], typ):
            errors.append(f"{xcprivacy.name}: missing or invalid {key} (expected {typ.__name__})")
    tracking = doc.get("NSPrivacyTracking") is True
    if tracking and not (doc.get("NSPrivacyTrackingDomains") or []):
        errors.append(f"{xcprivacy.name}: NSPrivacyTracking=true requires non-empty NSPrivacyTrackingDomains")

    checked_apis: list[str] = []
    for idx, item in enumerate(doc.get("NSPrivacyAccessedAPITypes") if isinstance(doc.get("NSPrivacyAccessedAPITypes"), list) else []):
        if not isinstance(item, dict):
            errors.append(f"{xcprivacy.name}: NSPrivacyAccessedAPITypes[{idx}] must be a dict")
            continue
        api_type = str(item.get("NSPrivacyAccessedAPIType") or "").strip()
        if api_type not in APPLE_REQUIRED_REASON_APIS:
            errors.append(f"{xcprivacy.name}: unknown Required Reason API '{api_type}'")
            continue
        checked_apis.append(api_type)
        reasons = item.get("NSPrivacyAccessedAPITypeReasons")
        if not isinstance(reasons, list) or not reasons:
            errors.append(f"{xcprivacy.name}: {api_type} missing non-empty NSPrivacyAccessedAPITypeReasons")
            continue
        for code in reasons:
            if str(code).strip() not in APPLE_REQUIRED_REASON_APIS[api_type]:
                errors.append(f"{xcprivacy.name}: invalid reason '{code}' for {api_type} (allowed: {sorted(APPLE_REQUIRED_REASON_APIS[api_type])})")

    plist_target = info_plist if info_plist is not None else (xcprivacy.parent / "Info.plist" if (xcprivacy.parent / "Info.plist").is_file() else None)
    plist_checked = False
    if plist_target is not None:
        if not plist_target.is_file():
            errors.append(f"Info.plist not found: {plist_target}")
        elif (pdoc := _load_plist_dict(plist_target, errors)) is not None:
            plist_checked = True
            if tracking and not str(pdoc.get("NSUserTrackingUsageDescription") or "").strip():
                errors.append(f"{plist_target.name}: NSPrivacyTracking=true requires non-empty NSUserTrackingUsageDescription")
            for req_key in ("CFBundleShortVersionString", "CFBundleVersion"):
                if not str(pdoc.get(req_key) or "").strip():
                    errors.append(f"{plist_target.name}: missing required non-empty {req_key}")
            if "ITSAppUsesNonExemptEncryption" not in pdoc:
                warnings.append(f"{plist_target.name}: missing ITSAppUsesNonExemptEncryption key (prompts manual export compliance on every upload)")
    return _result(errors, warnings, {"tracking_enabled": tracking, "api_categories": checked_apis, "info_plist_checked": plist_checked})


def _first_existing(project_dir: Path, candidates: tuple[str, ...]) -> Path | None:
    return next((project_dir / rel for rel in candidates if (project_dir / rel).is_file()), None)


def audit_mobile_project(project_dir: Path, *, engine: str) -> dict[str, Any]:
    errors, warnings = [], []
    if not project_dir.is_dir():
        return _result([f"Project directory not found: {project_dir}"], [], {"engine": engine})
    if engine == "godot":
        pg, presets, has_mobile = project_dir / "project.godot", project_dir / "export_presets.cfg", False
        if not pg.is_file():
            errors.append("Missing project.godot")
        if presets.is_file():
            ptxt = presets.read_text(encoding="utf-8", errors="replace")
            errors.extend(_find_hardcoded_secrets(ptxt, "export_presets.cfg"))
            sections = re.split(r"(?m)^\s*\[([^\]]+)\]\s*$", ptxt)
            settings = {section: dict(re.findall(r'(?m)^[ \t]*([\w/-]+)[ \t]*=[ \t]*([^;\r\n]*?)[ \t]*(?:;.*)?$', body))
                        for section, body in zip(sections[1::2], sections[2::2])}
            has_ios = any(row.get("platform") == '"iOS"' for row in settings.values())
            android = [name for name, row in settings.items() if row.get("platform") == '"Android"']
            has_mobile = bool(android) or has_ios
            for name in android:
                options = settings[name] | settings.get(name + ".options", {})
                if options.get("architectures/arm64-v8a") != "true":
                    errors.append(f"export_presets.cfg: Android preset {name} missing arm64-v8a architecture")
                if options.get("export_format", options.get("gradle_build/export_format")) != "1":
                    warnings.append("export_presets.cfg: Android preset lacks export_format=1 (AAB required for Google Play)")
            if has_ios and not any(project_dir.rglob("PrivacyInfo.xcprivacy")):
                warnings.append("export_presets.cfg: iOS preset present without PrivacyInfo.xcprivacy in project")
        if pg.is_file() and has_mobile and "import_etc2_astc=true" not in pg.read_text(encoding="utf-8", errors="replace"):
            errors.append("project.godot: mobile preset requires textures/vram_compression/import_etc2_astc=true")
    elif engine == "unity":
        ps = _first_existing(project_dir, ("ProjectSettings/ProjectSettings.asset", "unity/ProjectSettings/ProjectSettings.asset"))
        if ps is None:
            errors.append("Missing ProjectSettings/ProjectSettings.asset")
        else:
            ptxt = ps.read_text(encoding="utf-8", errors="replace")
            errors.extend(_find_hardcoded_secrets(ptxt, ps.relative_to(project_dir).as_posix()))
            if m_sdk := re.search(r"AndroidTargetSdkVersion:\s*(\d+)", ptxt):
                sdk = int(m_sdk.group(1))
                if 0 < sdk < MIN_ANDROID_TARGET_SDK:
                    errors.append(f"{ps.name}: AndroidTargetSdkVersion={sdk} < required API {MIN_ANDROID_TARGET_SDK}")
                elif sdk == 0:
                    warnings.append(f"{ps.name}: AndroidTargetSdkVersion=0 (Automatic); verify CI builds target API {MIN_ANDROID_TARGET_SDK}+")
        if (man := _first_existing(project_dir, ("Packages/manifest.json", "unity/Packages/manifest.json"))) is not None:
            try:
                deps = (json.loads(man.read_text(encoding="utf-8"))).get("dependencies") or {}
                if "com.unity.ads" in deps:
                    warnings.append("Packages/manifest.json: com.unity.ads is legacy since 2026-01-31 (migrate to LevelPlay / UMP)")
                if (m_maj := re.match(r"(\d+)\.", str(deps.get("com.unity.purchasing") or ""))) and int(m_maj.group(1)) < 5:
                    warnings.append(f"Packages/manifest.json: com.unity.purchasing {deps.get('com.unity.purchasing')} < 5.x (pin IAP 5.x for StoreKit 2 + Billing 8)")
            except (OSError, json.JSONDecodeError) as exc:
                errors.append(f"{man.name}: invalid JSON ({exc})")
    elif engine == "unreal":
        de = _first_existing(project_dir, ("Config/DefaultEngine.ini", "unreal/Config/DefaultEngine.ini"))
        if de is None:
            errors.append("Missing Config/DefaultEngine.ini")
        else:
            for cfg in (de, _first_existing(project_dir, ("Config/Android/AndroidEngine.ini", "unreal/Config/Android/AndroidEngine.ini")), _first_existing(project_dir, ("Config/IOS/IOSEngine.ini", "unreal/Config/IOS/IOSEngine.ini"))):
                if cfg is None:
                    continue
                rel, ctxt = cfg.relative_to(project_dir).as_posix(), cfg.read_text(encoding="utf-8", errors="replace")
                errors.extend(_find_hardcoded_secrets(ctxt, rel))
                if (m_sdk := re.search(r"(?im)^\s*TargetSDKVersion\s*=\s*(\d+)", ctxt)) and int(m_sdk.group(1)) < MIN_ANDROID_TARGET_SDK:
                    errors.append(f"{rel}: TargetSDKVersion={m_sdk.group(1)} < required API {MIN_ANDROID_TARGET_SDK}")
                if cfg.name == "AndroidEngine.ini" and "r.Vulkan.AllowPSOPrecaching=1" not in ctxt:
                    warnings.append(f"{rel}: missing r.Vulkan.AllowPSOPrecaching=1 for mobile shader hitch prevention")
                if cfg.name in ("AndroidEngine.ini", "IOSEngine.ini") and ("r.Nanite=True" in ctxt or "r.DynamicGlobalIlluminationMethod=1" in ctxt):
                    warnings.append(f"{rel}: Nanite/Lumen enabled in mobile profile (unsuitable for low/mid mobile tiers)")
    elif engine == "web":
        idx = _first_existing(project_dir, ("index.html", "web/index.html"))
        if idx is None:
            errors.append("Missing index.html (or web/index.html)")
        else:
            itxt = idx.read_text(encoding="utf-8", errors="replace")
            if "viewport-fit=cover" not in itxt:
                errors.append(f"{idx.relative_to(project_dir).as_posix()}: missing viewport-fit=cover meta viewport for mobile safe areas")
            combined = "\n".join([itxt] + [p.read_text(encoding="utf-8", errors="replace") for p in project_dir.rglob("*.css") if "node_modules" not in p.parts])
            if "safe-area-inset-" not in combined and "touch-action" not in combined:
                warnings.append("Web project lacks env(safe-area-inset-*) or touch-action: none rules")
        if (cap := _first_existing(project_dir, ("capacitor.config.json", "capacitor.config.ts"))) is not None and _BAD_CLEARTEXT_RE.search(cap.read_text(encoding="utf-8", errors="replace")):
            errors.append(f"{cap.relative_to(project_dir).as_posix()}: cleartext/allowMixedContent=true prohibited in release builds")
    elif engine == "custom":
        if not (mf := project_dir / "engine_manifest.json").is_file():
            errors.append("Missing engine_manifest.json")
        else:
            try:
                targets = (json.loads(mf.read_text(encoding="utf-8"))).get("mobile_targets")
                if not isinstance(targets, list) or not targets or not all(str(t).lower() in ("android", "ios") for t in targets):
                    errors.append("engine_manifest.json: mobile_targets must be a non-empty list subset of ['android', 'ios']")
            except (OSError, json.JSONDecodeError, AttributeError) as exc:
                errors.append(f"engine_manifest.json: invalid JSON ({exc})")
    else:
        errors.append(f"Unsupported engine '{engine}'")
    return _result(errors, warnings, {"engine": engine})


def mobile_pipeline_stages(stage_builder: Any) -> list[dict[str, Any]]:
    return [
        stage_builder("stage_1_mobile_architecture_and_budgets", "game_programmer", ["game-programmer", "mobile-game-production"], ["technical-artist", "ui-designer"], [], [], ["python scripts/mobile_release_pipeline.py audit-mobile-project"], "technical_artist", "engineering_code", ["New mobile target tier, renderer switch, or safe-area/lifecycle architecture change"]),
        stage_builder("stage_2_engine_mobile_build_and_assets", "release_engineer", ["release-engineer", "mobile-game-production", "ci-expert"], ["engine-harness-engineer"], [], [], ["python scripts/mobile_release_pipeline.py doctor", "python scripts/mobile_release_pipeline.py audit-android-bundle", "python scripts/mobile_release_pipeline.py audit-ios-privacy"], "engine_harness_engineer", "engineering_code", ["Build toolchain SDK bump (Xcode 26/API 36), 16 KB ELF failure, or asset size breach"]),
        stage_builder("stage_3_store_compliance_and_monetization", "policy_analyst", ["policy-analyst", "mobile-game-production", "account-engineer", "publishing-strategist"], ["telemetry-analyst"], [], [], ["python scripts/mobile_release_pipeline.py audit-mobile-storefront", "python scripts/release_compliance_pipeline.py audit-compliance"], "security_engineer", "engineering_code", ["New App Store / Google Play billing, privacy manifest, or regional purchase policy"]),
        stage_builder("stage_4_device_soak_and_release", "qa_lead", ["qa-lead", "mobile-game-production"], ["autonomous-qa-engineer", "playtester-accessibility-ergonomist"], [], [], ["python scripts/mobile_release_pipeline.py audit-mobile-soak", "python scripts/grading_rubric.py evaluate <grade.json>"], "game_director", "engineering_code", ["Mandatory on <5.0/10 DISCARD or 15-min sustained thermal/Jetsam/Vitals failure"]),
    ]


MOBILE_SETUP_PREREQUISITES = (
    "Android SDK/CLI (host/CI): install JDK 17, Android SDK API 36+, NDK r28+, adb, apksigner, bundletool, apkanalyzer, llvm-readelf, gradle; keep release keystores in CI secrets only.",
    "Apple iOS SDK/CI (macOS): Xcode 26+ (iOS 26 SDK), xcodebuild, xcrun, Apple Developer account/provisioning, PrivacyInfo.xcprivacy, and Fastlane (match/gym/pilot/supply).",
    "Hybrid/E2E & host check: install Capacitor CLI (cap) for web-mobile and Maestro/Firebase Test Lab as needed; verify host readiness with `python scripts/mobile_release_pipeline.py doctor`.",
    "Physical device & live store gates: run 15-30 min thermal/frame soak on physical min-spec Android/iOS hardware, provision App Store Connect & Google Play Console accounts (sandbox IAP/restore), and confirm engine mobile hotfixes (Godot 4.7, UE 5.8, Capacitor 8 plugins) and regional fee tiers (EU DMA / Japan MSCA) at M0/M6.",
)


def apply_mobile_bootstrap(title: str, engine: str, ledger: dict[str, Any], files: dict[str, str]) -> list[str]:
    ledger["targets"] = ["ios", "android"]
    if isinstance(ledger.get("features"), list):
        ledger["features"].append({"id": "F004_mobile_safe_area_and_thermal", "title": "Mobile safe-area touch HUD, 16 KB ELF/PrivacyInfo, and 15-min sustained thermal budget", "passes": False, "evidence": []})
    files["game/feature_ledger.json"] = json.dumps(ledger, indent=2) + "\n"
    if engine == "godot" and "game/project.godot" in files:
        files["game/project.godot"] += "\n[rendering]\n\ntextures/vram_compression/import_etc2_astc=true\n"
    elif engine == "web" and "game/web/index.html" in files:
        files["game/web/index.html"] = (
            f'<!doctype html>\n<html lang="en">\n<head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
            f'<title>{html_escape(title)}</title>'
            f'<style>html,body,#metric-gym{{margin:0;width:100%;height:100%;touch-action:none}}'
            f'body{{padding:env(safe-area-inset-top) env(safe-area-inset-right) env(safe-area-inset-bottom) env(safe-area-inset-left)}}</style>'
            f'</head>\n<body>\n  <canvas id="metric-gym" width="640" height="360"></canvas>\n'
            f'  <pre id="metric-gym-status"></pre>\n  <script type="module" src="./main.js"></script>\n</body>\n</html>\n'
        )
    prereqs = list(MOBILE_SETUP_PREREQUISITES)
    files["game/compliance/mobile_storefront.json"] = json.dumps({
        "schema_version": SCHEMA_VERSION, "platforms": ["ios", "android"],
        "app_store": {"name": title[:30], "subtitle": "", "keywords": "", "age_rating": "9+"},
        "google_play": {"title": title[:30], "short_description": "", "full_description": ""},
        "xcode_major": 0, "privacy_manifest_verified": False, "target_api_level": 0, "elf_16kb_verified": False, "developer_account_type": "organization", "setup_prerequisites": prereqs,
    }, indent=2) + "\n"
    return prereqs
