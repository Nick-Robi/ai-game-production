#!/usr/bin/env python3

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
import statistics
import sys
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import engine_smoke_runner as esr
from scripts.pipeline_mobile_soak import (
    DEFAULT_SCENE_LOAD_MAX_MS,
    DEFAULT_THIN_SHELL_MAX_MB,
    audit_device_soak,
    check_android_jni_entry,
    classify_gpu_renderer,
)
from scripts.mobile_audit_helpers import (
    ANDROID_VITALS_MAX_ANR_PCT,
    ANDROID_VITALS_MAX_CRASH_PCT,
    ANDROID_VITALS_MAX_DEVICE_PCT,
    ANDROID_VITALS_MAX_LMK_PCT,
    ANDROID_VITALS_MAX_WAKELOCK_PCT,
    MIN_ANDROID_TARGET_SDK,
    MIN_PLAY_BILLING_MAJOR,
    MIN_XCODE_MAJOR,
    SCHEMA_VERSION,
    VALID_APPLE_AGE_RATINGS,
    audit_android_bundle,
    audit_ios_privacy,
    audit_mobile_project,
)

MOBILE_DOCTOR_BINARIES = (
    "adb", "apksigner", "bundletool", "apkanalyzer", "java", "gradle",
    "llvm-readelf", "xcodebuild", "xcrun", "fastlane", "maestro", "cap",
)
CRITICAL_THERMAL_STATES = frozenset({"critical", "emergency", "shutdown"})


def probe_mobile_doctor(timeout: float = 5.0) -> dict[str, Any]:
    bounded = min(max(0.5, float(timeout)), 5.0)
    tools = {name: esr._probe_binary(name, bounded) for name in MOBILE_DOCTOR_BINARIES}
    return {"schema_version": SCHEMA_VERSION, "valid": True, "command": "doctor", "timeout_s": bounded, "tools": tools, "available_tools": [k for k, v in tools.items() if v["available"]], "missing_tools": [k for k, v in tools.items() if not v["available"]]}


def _as_int(val: Any) -> int | None:
    return None if isinstance(val, bool) or not isinstance(val, int) else val


def _as_float(val: Any) -> float | None:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    f = float(val)
    return f if math.isfinite(f) else None


def _check_len(label: str, val: Any, lo: int, hi: int, errors: list[str]) -> None:
    text = str(val or "").strip() if isinstance(val, str) else ""
    if len(text) < lo or len(text) > hi:
        errors.append(f"{label}: length {len(text)} outside [{lo}, {hi}]")


def audit_mobile_storefront(manifest_path: Path) -> dict[str, Any]:
    if not manifest_path.is_file():
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": [f"Storefront manifest not found: {manifest_path}"], "summary": {}}
    try:
        doc = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": [f"Invalid mobile storefront JSON: {exc}"], "summary": {}}
    if not isinstance(doc, dict):
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": ["Mobile storefront manifest root must be a JSON object"], "summary": {}}

    errors: list[str] = []
    for key in (
        "third_party_login", "account_creation", "has_non_consumables_or_subscriptions",
        "auto_sync_on_launch", "external_purchase_links", "tracks_users", "uses_iap",
        "has_loot_boxes", "uses_paid_virtual_currency", "uses_ads",
    ):
        if key in doc and not isinstance(doc[key], bool):
            errors.append(f"{key} must be a boolean")
    raw_plats = doc.get("platforms")
    platforms = {str(p).strip().lower() for p in raw_plats} if isinstance(raw_plats, list) else set()
    if not (platforms & {"ios", "android"}):
        errors.append("platforms must include at least one of ['ios', 'android']")

    if "ios" in platforms:
        app_store = doc.get("app_store") if isinstance(doc.get("app_store"), dict) else {}
        _check_len("app_store.name", app_store.get("name"), 1, 30, errors)
        _check_len("app_store.subtitle", app_store.get("subtitle", ""), 0, 30, errors)
        _check_len("app_store.keywords", app_store.get("keywords", ""), 0, 100, errors)
        age = str(app_store.get("age_rating") or "").strip()
        if age not in VALID_APPLE_AGE_RATINGS:
            errors.append(f"app_store.age_rating '{age}' must be one of {sorted(VALID_APPLE_AGE_RATINGS)}")
        xcode = _as_int(doc.get("xcode_major"))
        if xcode is None or xcode < MIN_XCODE_MAJOR:
            errors.append(f"xcode_major={doc.get('xcode_major')!r} < required Xcode {MIN_XCODE_MAJOR} / iOS {MIN_XCODE_MAJOR} SDK")
        if doc.get("privacy_manifest_verified") is not True:
            errors.append("iOS App Store requires privacy_manifest_verified=true (PrivacyInfo.xcprivacy)")
        if doc.get("third_party_login") is True and doc.get("sign_in_with_apple") is not True:
            errors.append("Apple Guideline 4.8: third_party_login=true requires sign_in_with_apple=true")
        if doc.get("account_creation") is True and doc.get("in_app_account_deletion") is not True:
            errors.append("Apple Guideline 5.1.1(v): account_creation=true requires in_app_account_deletion=true")
        if doc.get("has_non_consumables_or_subscriptions") is True:
            if doc.get("restore_purchases_button") is not True:
                errors.append("Apple Guideline 3.1.1: non-consumables/subscriptions require restore_purchases_button=true")
            if doc.get("auto_sync_on_launch") is True:
                errors.append("Apple Guideline 3.1.1: auto_sync_on_launch=true triggers Apple Account prompts (use explicit user button)")
        if doc.get("external_purchase_links") is True and doc.get("external_purchase_geo_gated") is not True:
            errors.append("Apple Guideline 3.1.1/3.1.3: external_purchase_links=true requires external_purchase_geo_gated=true")
        if doc.get("tracks_users") is True and doc.get("att_prompt_configured") is not True:
            errors.append("Apple Guideline 5.1.2(i): tracks_users=true requires att_prompt_configured=true")

    if "android" in platforms:
        gp = doc.get("google_play") if isinstance(doc.get("google_play"), dict) else {}
        _check_len("google_play.title", gp.get("title"), 1, 30, errors)
        _check_len("google_play.short_description", gp.get("short_description"), 1, 80, errors)
        _check_len("google_play.full_description", gp.get("full_description"), 1, 4000, errors)
        api = _as_int(doc.get("target_api_level"))
        if api is None or api < MIN_ANDROID_TARGET_SDK:
            errors.append(f"target_api_level={doc.get('target_api_level')!r} < required Android 16 API {MIN_ANDROID_TARGET_SDK}")
        if doc.get("elf_16kb_verified") is not True:
            errors.append("Google Play requires elf_16kb_verified=true (16 KB ELF page alignment)")
        if doc.get("uses_iap") is True:
            bill = _as_int(doc.get("play_billing_library_major"))
            if bill is None or bill < MIN_PLAY_BILLING_MAJOR:
                errors.append(f"play_billing_library_major={doc.get('play_billing_library_major')!r} < required Billing {MIN_PLAY_BILLING_MAJOR}")
            if doc.get("purchase_ack_within_3_days") is not True:
                errors.append("Google Play Billing: uses_iap=true requires purchase_ack_within_3_days=true")
        if doc.get("account_creation") is True:
            if doc.get("in_app_account_deletion") is not True:
                errors.append("Google Play Data Safety: account_creation=true requires in_app_account_deletion=true")
            if not str(doc.get("external_account_deletion_url") or "").strip().startswith("https://"):
                errors.append("Google Play Data Safety: account_creation=true requires https:// external_account_deletion_url")
        if str(doc.get("developer_account_type") or "").strip().lower() == "personal":
            testers, days = _as_int(doc.get("closed_testing_testers")) or 0, _as_int(doc.get("closed_testing_days")) or 0
            if testers < 12 or days < 14:
                errors.append(f"Google Play personal closed testing requires >= 12 testers for >= 14 days (got {testers} testers / {days} days)")
        vitals = doc.get("vitals")
        if isinstance(vitals, dict):
            limits = (
                ("crash_rate_pct", ANDROID_VITALS_MAX_CRASH_PCT, "<"),
                ("anr_rate_pct", ANDROID_VITALS_MAX_ANR_PCT, "<"),
                ("per_device_crash_pct", ANDROID_VITALS_MAX_DEVICE_PCT, "<"),
                ("per_device_anr_pct", ANDROID_VITALS_MAX_DEVICE_PCT, "<"),
                ("excessive_wakelock_pct", ANDROID_VITALS_MAX_WAKELOCK_PCT, "<"),
                ("lmk_rate_pct", ANDROID_VITALS_MAX_LMK_PCT, "<="),
            )
            for key, ceiling, op in limits:
                if key in vitals:
                    val = _as_float(vitals.get(key))
                    if val is None or (val >= ceiling if op == "<" else val > ceiling):
                        errors.append(f"Android Vitals {key}={vitals.get(key)!r} breaches threshold {op} {ceiling}%")

    if doc.get("has_loot_boxes") is True and doc.get("pre_purchase_odds_disclosed") is not True:
        errors.append("Store policy violation: has_loot_boxes=true requires pre_purchase_odds_disclosed=true")
    if doc.get("uses_paid_virtual_currency") is True and doc.get("eu_cpc_real_money_equivalent_displayed") is not True:
        errors.append("EU CPC 2025 violation: uses_paid_virtual_currency=true requires eu_cpc_real_money_equivalent_displayed=true")
    if doc.get("uses_ads") is True and doc.get("cmp_ump_consent_before_ads") is not True:
        errors.append("Ad privacy violation: uses_ads=true requires cmp_ump_consent_before_ads=true (UMP / IAB TCF)")

    return {"schema_version": SCHEMA_VERSION, "valid": len(errors) == 0, "errors": errors, "summary": {"platforms": sorted(platforms)}}


def _load_soak_trace(trace_path: Path) -> tuple[list[float], float, list[str], float | None, list[str]]:
    errors, frames, thermal_states, timestamps, ram_samples = [], [], [], [], []
    explicit_minutes, peak_ram = None, None
    if trace_path.suffix.lower() == ".json":
        doc = json.loads(trace_path.read_text(encoding="utf-8"))
        if not isinstance(doc, dict):
            return [], 0.0, [], None, ["Soak JSON root must be an object"]
        frames = [v for raw in (doc.get("frames_ms") or []) if (v := _as_float(raw)) is not None and v > 0]
        explicit_minutes = _as_float(doc.get("duration_minutes"))
        timestamps = [v for ts in (doc.get("timestamps_s") or []) if (v := _as_float(ts)) is not None]
        states = doc.get("thermal_states", [])
        if not isinstance(states, list) or not all(isinstance(st, str) and st.strip() for st in states):
            errors.append("thermal_states must be a list of nonblank strings")
        else:
            thermal_states = [st.strip().lower() for st in states]
        peak_ram = _as_float(doc.get("peak_ram_mb"))
        readings = doc.get("ram_mb_samples", [])
        if not isinstance(readings, list):
            errors.append("ram_mb_samples must be an array")
            readings = []
        ram_samples = [v for r in readings if (v := _as_float(r)) is not None]
    else:
        with trace_path.open("r", encoding="utf-8", errors="replace", newline="") as fh:
            for row in csv.DictReader(fh):
                if "frame_ms" not in row:
                    return [], 0.0, [], None, ["Soak CSV missing required 'frame_ms' column"]
                try:
                    fval = float(row["frame_ms"])
                    if math.isfinite(fval) and fval > 0:
                        frames.append(fval)
                except (TypeError, ValueError):
                    pass
                for col, dst in (("timestamp_s", timestamps), ("ram_mb", ram_samples)):
                    if row.get(col):
                        try:
                            value = float(row[col])
                            if math.isfinite(value):
                                dst.append(value)
                        except ValueError:
                            pass
                if row.get("thermal_state"):
                    thermal_states.append(str(row["thermal_state"]).strip().lower())
    duration_min = explicit_minutes if explicit_minutes is not None else (max(0.0, (max(timestamps) - min(timestamps)) / 60.0) if len(timestamps) >= 2 else sum(frames) / 60000.0)
    if peak_ram is not None:
        ram_samples.append(peak_ram)
    peak_ram = max((val for val in ram_samples if math.isfinite(val) and val >= 0), default=None)
    return frames, duration_min, thermal_states, peak_ram, errors


def audit_mobile_soak(
    trace_path: Path, *, target_fps: int = 60, sustained_ratio: float = 0.65,
    min_minutes: float = 15.0, max_thermal_drift_pct: float = 15.0, max_ram_mb: float = 0.0,
) -> dict[str, Any]:
    if not trace_path.is_file():
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": [f"Soak trace not found: {trace_path}"], "metrics": {}}
    if target_fps <= 0 or not (0.0 < sustained_ratio <= 1.0):
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": ["target_fps must be > 0 and sustained_ratio in (0, 1]"], "metrics": {}}
    try:
        frames, duration_min, thermal_states, peak_ram, errors = _load_soak_trace(trace_path)
    except (OSError, json.JSONDecodeError) as exc:
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": [f"Invalid soak trace: {exc}"], "metrics": {}}
    if not frames:
        errors.append("No valid positive frame_ms samples found")
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": errors, "metrics": {}}

    ordered = sorted(frames)
    n = len(ordered)
    p50_ms = statistics.median(ordered)
    p95_ms = ordered[min(n - 1, max(0, math.ceil(0.95 * n) - 1))]
    raw_budget = 1000.0 / float(target_fps)
    sustained_budget = raw_budget * sustained_ratio
    slice_len = max(1, n // 5)
    first_med, last_med = statistics.median(frames[:slice_len]), statistics.median(frames[-slice_len:])
    drift_pct = ((last_med - first_med) / first_med) * 100.0 if first_med > 0 else 0.0

    if p95_ms > sustained_budget:
        errors.append(f"Sustained budget breach: p95={p95_ms:.2f} ms > {sustained_ratio:.2f}x budget ({sustained_budget:.2f} ms @ {target_fps} fps)")
    if duration_min < min_minutes:
        errors.append(f"Soak duration {duration_min:.2f} min < required {min_minutes:.2f} min thermal plateau window")
    if drift_pct > max_thermal_drift_pct:
        errors.append(f"Thermal drift {drift_pct:.2f}% exceeds {max_thermal_drift_pct:.2f}% ceiling")
    bad_states = sorted(set(thermal_states) & CRITICAL_THERMAL_STATES)
    if bad_states:
        errors.append(f"Severe OS thermal throttling detected: {bad_states}")
    if _as_float(max_ram_mb) is None:
        errors.append("RAM ceiling must be finite")
    elif max_ram_mb > 0 and peak_ram is None:
        errors.append("RAM ceiling requires a finite peak or sample")
    elif max_ram_mb > 0 and peak_ram > max_ram_mb:
        errors.append(f"Peak RAM {peak_ram:.1f} MB exceeds {max_ram_mb:.1f} MB Jetsam/device ceiling")

    return {
        "schema_version": SCHEMA_VERSION, "valid": len(errors) == 0, "errors": errors,
        "metrics": {
            "samples": n, "duration_minutes": round(duration_min, 3), "target_fps": target_fps,
            "raw_budget_ms": round(raw_budget, 3), "sustained_budget_ms": round(sustained_budget, 3),
            "p50_ms": round(p50_ms, 3), "p95_ms": round(p95_ms, 3), "max_ms": round(ordered[-1], 3),
            "thermal_drift_pct": round(drift_pct, 2), "peak_ram_mb": peak_ram,
        },
    }


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="mobile_release_pipeline.py", description="Mobile build, 16 KB AAB/APK, PrivacyInfo.xcprivacy, storefront, and thermal soak audit CLI.")
    sub = p.add_subparsers(dest="command", required=True)
    doc = sub.add_parser("doctor", help="Probe local Android/iOS/Fastlane/Capacitor mobile toolchain availability.")
    doc.add_argument("--timeout", type=float, default=5.0)
    ab = sub.add_parser("audit-android-bundle", help="Audit .aab/.apk or extracted Android build for 16 KB ELF/ZIP alignment, ABIs, manifest, and PAD caps.")
    ab.add_argument("artifact_path", type=Path)
    ab.add_argument("--max-base-mb", type=float, default=200.0)
    ab.add_argument("--max-install-pack-mb", type=float, default=500.0)
    ab.add_argument("--check-jni-entry", action="store_true", help="Verify Java_*_MainActivity_n_1onCreate exists in both arm64-v8a and x86_64 .so entries.")
    ip = sub.add_parser("audit-ios-privacy", help="Audit Apple PrivacyInfo.xcprivacy Required Reason APIs and companion Info.plist ATT/version keys.")
    ip.add_argument("privacy_path", type=Path)
    ip.add_argument("--info-plist", type=Path, default=None)
    mp = sub.add_parser("audit-mobile-project", help="Preflight Godot, Unity, Unreal, Web/Capacitor, or Custom engine mobile configuration.")
    mp.add_argument("project_dir", type=Path)
    mp.add_argument("--engine", choices=("godot", "unity", "unreal", "web", "custom"), required=True)
    ms = sub.add_parser("audit-mobile-storefront", help="Audit 2026 App Store + Google Play storefront metadata, SDKs, billing, privacy, and Vitals JSON.")
    ms.add_argument("manifest_path", type=Path)
    sk = sub.add_parser("audit-mobile-soak", help="Audit 15+ min mobile thermal soak CSV/JSON against 65% sustained frame budget and RAM limits.")
    sk.add_argument("trace_path", type=Path)
    sk.add_argument("--target-fps", type=int, default=60)
    sk.add_argument("--sustained-ratio", type=float, default=0.65)
    sk.add_argument("--min-minutes", type=float, default=15.0)
    sk.add_argument("--max-thermal-drift-pct", type=float, default=15.0)
    sk.add_argument("--max-ram-mb", type=float, default=0.0)
    ds = sub.add_parser("audit-device-soak", help="Audit physical-device NDJSON+CSV soak traces for P95/P99, 1% low, frame/work drift, scene load, and thin-shell caps.")
    ds.add_argument("trace_paths", type=Path, nargs="+")
    ds.add_argument("--target-fps", type=int, default=60)
    ds.add_argument("--min-minutes", type=float, default=15.0)
    ds.add_argument("--max-thermal-drift-pct", type=float, default=15.0)
    ds.add_argument("--max-p95-ms", type=float, default=None)
    ds.add_argument("--max-p99-ms", type=float, default=None)
    ds.add_argument("--max-work-p95-ms", type=float, default=None)
    ds.add_argument("--min-1pct-low-fps", type=float, default=None)
    ds.add_argument("--max-ram-mb", type=float, default=2048.0)
    ds.add_argument("--scene-load-max-ms", type=float, default=DEFAULT_SCENE_LOAD_MAX_MS)
    ds.add_argument("--thin-shell-max-mb", type=float, default=DEFAULT_THIN_SHELL_MAX_MB)
    cg = sub.add_parser("check-gpu-renderer", help="Classify renderer/vendor for software-GL ANR risk and check >=2s GPU stalls.")
    cg.add_argument("--renderer", required=True)
    cg.add_argument("--vendor", default="")
    cg.add_argument("--command-issue-ns", type=int, default=None)
    cg.add_argument("--gpu-ns", type=int, default=None)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "doctor":
        res = probe_mobile_doctor(timeout=args.timeout)
    elif args.command == "audit-android-bundle":
        res = audit_android_bundle(args.artifact_path, max_base_mb=args.max_base_mb, max_install_pack_mb=args.max_install_pack_mb)
        if args.check_jni_entry:
            jni = check_android_jni_entry(args.artifact_path)
            res["summary"]["jni_entry"] = jni
            if not jni["valid"]:
                res["errors"].extend(jni["errors"])
                res["valid"] = False
    elif args.command == "audit-ios-privacy":
        res = audit_ios_privacy(args.privacy_path, info_plist=args.info_plist)
    elif args.command == "audit-mobile-project":
        res = audit_mobile_project(args.project_dir, engine=args.engine)
    elif args.command == "audit-mobile-storefront":
        res = audit_mobile_storefront(args.manifest_path)
    elif args.command == "audit-mobile-soak":
        res = audit_mobile_soak(args.trace_path, target_fps=args.target_fps, sustained_ratio=args.sustained_ratio, min_minutes=args.min_minutes, max_thermal_drift_pct=args.max_thermal_drift_pct, max_ram_mb=args.max_ram_mb)
    elif args.command == "audit-device-soak":
        res = audit_device_soak(
            args.trace_paths, target_fps=args.target_fps, min_minutes=args.min_minutes,
            max_thermal_drift_pct=args.max_thermal_drift_pct, max_p95_ms=args.max_p95_ms,
            max_p99_ms=args.max_p99_ms, max_work_p95_ms=args.max_work_p95_ms,
            min_1pct_low_fps=args.min_1pct_low_fps, max_ram_mb=args.max_ram_mb,
            scene_load_max_ms=args.scene_load_max_ms, thin_shell_max_mb=args.thin_shell_max_mb,
        )
    elif args.command == "check-gpu-renderer":
        res = classify_gpu_renderer(args.renderer, args.vendor, command_issue_ns=args.command_issue_ns, gpu_ns=args.gpu_ns)
    else:
        return 2
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res.get("valid") else 1


if __name__ == "__main__":
    raise SystemExit(main())
