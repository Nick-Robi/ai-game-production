---
name: mobile-game-production
description: "Full-stack iOS and Android mobile game production across Godot 4.7+, Unity 6.3 LTS, Unreal Engine 5.8, Web/Three.js + Capacitor, and Custom engines: TBDR 65% sustained budgets, safe-area touch HUDs, 16 KB ELF / API 36 / Xcode 26, StoreKit 2 / Play Billing 8, App Store & Google Play publishing, and deterministic preflight audits. Use for any mobile game architecture, build, optimization, monetization, compliance, or store submission task. Not for desktop Steam publishing (`steam-publish`) or desktop-only Web builds (`web-threejs-vite-game`)."
---

# Mobile Game Production (iOS & Android Full-Stack)

Author, optimize, test, package, and publish commercial mobile games across **Godot 4.7+**, **Unity 6.3 LTS**, **Unreal Engine 5.8**, **Web/Three.js + Capacitor**, and **Custom** engines without App Review rejections, Play Vitals suppression, thermal throttling, or monetization desyncs.

## Raw Starting Material

- Start from the locked `PRODUCTION.md` target hardware floor, fps tier (`30`/`60` fps), download budget, and monetization scope.
- Inspect real on-disk engine configurations (`project.godot`, `export_presets.cfg`, `ProjectSettings.asset`, `DefaultEngine.ini`, `AndroidEngine.ini`, `AndroidManifest.xml`, `PrivacyInfo.xcprivacy`, `Info.plist`, `capacitor.config.*`) and real `.aab`/`.apk`/soak trace artifacts.
- Run deterministic local probes (`python scripts/mobile_release_pipeline.py doctor`, `audit-mobile-project`, `audit-android-bundle --check-jni-entry`, `audit-ios-privacy`, `audit-mobile-storefront`, `audit-mobile-soak`, `audit-device-soak`, `check-gpu-renderer`) before claiming store readiness.

## Engine-Specific Mobile Playbooks (Progressive Disclosure)

Load **only** the reference matching the active engine or release phase (plus existing submodule specialists via `gamedev-toolkit-router`):

| Surface / Engine | Reference to Load | Companion Specialist Skills |
|---|---|---|
| Godot 4.4–4.7+ Mobile | [godot-mobile.md](references/godot-mobile.md) | `godot-export`, `scenario-godot-performance-export` |
| Unity 6 (6000.0–6000.3 LTS) Mobile | [unity-mobile.md](references/unity-mobile.md) | `unity-build-pipeline`, `scenario-unity-mobile`, `unity-build-size` |
| Unreal Engine 5 (5.5–5.8) Mobile | [unreal-mobile.md](references/unreal-mobile.md) | `unreal-packaging`, `unreal-cpp-gameplay` |
| Web / Three.js + Capacitor & Lightweight | [web-capacitor-mobile.md](references/web-capacitor-mobile.md) | `web-threejs-vite-game`, `unslop-anything` |
| App Store & Google Play Publishing + CI | [store-publishing-and-compliance.md](references/store-publishing-and-compliance.md) | `release-engineer`, `publishing-strategist`, `policy-analyst`, `account-engineer`, `ci-expert` |
| TBDR Hardware Budgets, QA & Profiling | [mobile-qa-and-profiling.md](references/mobile-qa-and-profiling.md) | `technical-artist`, `qa-lead`, `autonomous-qa-engineer`, `playtester-accessibility-ergonomist` |

## Universal Mobile Game Engineering Contract

1. **65% Sustained TBDR Frame Budget:** Budget `10.83 ms` (`60 fps`) or `21.67 ms` (`30 fps`) sustained p95 over a `15–30 min` thermal plateau on the min-spec phone—never judge from cold 10-second editor or flagship peaks. Keep transient targets memoryless in tile SRAM, use ASTC `4x4`/`6x6`/`8x8` + `half`/`mediump` math, avoid opaque `discard`, and cap alpha overdraw `<= 2x–3x`.
2. **Safe Areas, Edge-to-Edge & Touch Coexistence:** Android 16 (API 36) enforces edge-to-edge unconditionally; iOS requires inset margins for Dynamic Island, rounded corners, and the Home Indicator. Size thumb controls by physical inches (`>= 44 pt` iOS / `>= 48 dp` Android) and suppress touch HUD only on external physical controllers—not virtual touch-stick Gamepad devices.
3. **ANR, Software-GL, Jetsam & Wake-Lock Hygiene:** Keep main-thread startup and `OnApplicationPause` free of synchronous disk I/O, shader compiles, or ad SDK init (`< 0.47%` ANR, `< 1.09%` crash). Classify renderer/vendor strings against software GL (`swiftshader`, `llvmpipe`, `lavapipe`, `swrast`, `pixelflinger`) and flag `>= 2 s` GPU stalls (`check-gpu-renderer`), reveal Android WebViews inside `PostVisualStateCallback` over a native splash using RFC-2606 `https://*.invalid/` GET-only allowlisted virtual-origin hosting, track Jetsam OOM headroom (`os_proc_available_memory()`), and release background wake locks (`< 5%` sessions `>= 2h/24h`).
4. **Idempotent Money & Identity:** Wire StoreKit 2 JWS (`AppStore.sync()` strictly on explicit user tap) + App Store Server API v2 and Google Play Billing 8 (`productsv2`/`subscriptionsv2` + RTDN + `<= 3`-day acknowledge/consume + startup `queryPurchasesAsync`). Enforce Sign in with Apple parity (§4.8) and both in-app + HTTPS web account deletion.
5. **Secret & Provenance Isolation:** Supply Android keystores, Apple `.p8`/certificates, and Fastlane `match` credentials via CI secrets/env vars only—never commit secrets or release debuggable builds.

## Unprompted Expert Practices

- **Verify the Built Artifact, Not Editor Checkboxes:** Inspect the exported `.aab`/`.xcodeproj` with `audit-android-bundle`, `audit-ios-privacy`, `llvm-readelf`, and `bundletool`; outdated third-party `.so` ad/analytics SDKs and missing SDK privacy manifests are top 2026 store rejections.
- **Defer SDK & Permission Prompts:** Wait until after first interactive frame (`CallReportFullyDrawn` on Android) and CMP/UMP consent before initializing ad mediation, attribution, or ATT prompts; never monetize before the player finishes onboarding.
- **Geo-Gate External Purchases Strictly:** Never expose US, EU DMA, Japan MSCA, or Korea external checkout links/processors outside their authorized storefronts or without required Apple entitlements.

## Workflow

1. **M0 Lock & Bootstrap:** Lock target phones, fps tiers, and store monetization in `PRODUCTION.md`; run `python scripts/game_bootstrap.py init-game --mobile --title "<Title>" --mode <mode> --engine <engine> --seed "<Seed>" --env-root <space_free_off_c_root> --spannercg` when initializing a new mobile project to scaffold off-`C:` space-free `Environment.ps1` (`TEMP`, `ANDROID_HOME`, `ANDROID_AVD_HOME`, `GRADLE_USER_HOME`, `NUGET_PACKAGES`) and `spannercg.json` exclusions.
2. **M1/M2 Vertical Architecture:** Configure renderer (Mobile/URP Render Graph/Mobile Forward/WebGL2+WebGPU fallback), safe-area HUD panel, semantic multi-touch input, and staggered startup; gate via `python scripts/mobile_release_pipeline.py audit-mobile-project <dir> --engine <engine>`.
3. **M3 Assets & Thermals:** Enforce ASTC textures, mobile audio sample/load buckets, and `15–30 min` thermal soak p95 via `python scripts/mobile_release_pipeline.py audit-mobile-soak <trace>`.
4. **M5/M6 Signing, Privacy & Storefront:** Build signed `.aab` (`arm64-v8a`, API 36+, 16 KB ELF, debug symbols) and Xcode 26 archive (`PrivacyInfo.xcprivacy` union + `Info.plist`); verify with `audit-android-bundle`, `audit-ios-privacy`, `audit-mobile-storefront`, and `scripts/release_compliance_pipeline.py`.
5. **M7 Canary & Vitals:** Roll out `1% -> 5% -> 25% -> 50% -> 100%` gated by Android Vitals (`< 1.09%` crash, `< 0.47%` ANR, `< 5%` wake locks, `<= 1%` LMK), MetricKit diagnostics, and `N -> N-1` save compatibility.

## Verify

- **External Ground-Truth Oracles (Deterministic CLI + Physical Hardware):**
  - `python scripts/mobile_release_pipeline.py doctor` (local SDK/tool availability probe, exit `0`)
  - `python scripts/mobile_release_pipeline.py audit-mobile-project <project_dir> --engine <godot|unity|unreal|web|custom>` (exit `0`)
  - `python scripts/mobile_release_pipeline.py audit-android-bundle <build.aab|build.apk|dir> --check-jni-entry` (verifies 16 KB ELF + ZIP alignment, `arm64-v8a`, two-ABI `MainActivity_n_1onCreate` JNI export, manifest flags/API 36, base `<= 200 MB` / PAD packs, exit `0`)
  - `python scripts/mobile_release_pipeline.py audit-ios-privacy <PrivacyInfo.xcprivacy|dir> --info-plist <Info.plist>` (verifies Required Reason API codes, tracking domains, ATT/version keys, exit `0`)
  - `python scripts/mobile_release_pipeline.py audit-mobile-storefront <mobile_storefront.json>` (verifies 2026 Xcode 26, API 36, Billing 8, §4.8/§5.1.1(v), loot-box/EU CPC, Vitals, and closed testing gates, exit `0`)
  - `python scripts/mobile_release_pipeline.py audit-mobile-soak <soak.csv|soak.json> --target-fps <30|60> --min-minutes 15` (verifies 65% sustained p95, thermal drift, RAM cap, exit `0`)
  - `python scripts/mobile_release_pipeline.py audit-device-soak <ios.trace> <android.trace> --target-fps <30|60>` (verifies NDJSON+CSV physical soak headers, cross-platform 40-char SHA parity, P95/P99, `1% low = 1000/p99_ms`, 1st-vs-5th fifth `frame_us` & `work_us` drift, `scene_load_max_ms: 2500`, `thin_shell_max_mb: 2048`; always emits `origin_verified: false`, exit `0`)
  - `python scripts/mobile_release_pipeline.py check-gpu-renderer --renderer "<GPU>" --vendor "<Vendor>"` (rejects software-GL rasterizers and `>= 2 s` GPU stalls with `0` false positives on hardware GPUs, exit `0`)
  - `python scripts/release_compliance_pipeline.py audit-elf-alignment <lib.so>` and `audit-compliance <bundle.json>` (exit `0`)
  - **Explicitly Open Until Physical Run:** Real-device `15–30 min` thermal soak, TestFlight / Play Internal Track IAP sandbox + restore purchases, Apple App Review, and Android Vitals production telemetry.
