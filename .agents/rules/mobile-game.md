---
trigger: glob
globs: "**/AndroidManifest.xml, **/PrivacyInfo.xcprivacy, **/export_presets.cfg, **/Fastfile, **/capacitor.config.*, **/build.gradle*, **/Info.plist, game/mobile/**, game/android/**, game/ios/**"
---

# Mobile Game Production & Storefront Safety Rules

- **Android 16 & 16 KB Alignment**: Target Android 16 (`targetSdkVersion >= 36`); ship `arm64-v8a` in AAB (`<= 200 MB` base module) with NDK `r28+` (`-Wl,-z,max-page-size=16384`) so every `.so` `PT_LOAD` segment and uncompressed ZIP offset aligns to `16384` bytes; enforce edge-to-edge safe-area insets.
- **Apple Xcode 26 & Privacy Manifest**: Build with Xcode 26 / iOS 26 SDK+; ship merged `PrivacyInfo.xcprivacy` covering app and all third-party SDK Required Reason APIs (`ITMS-91053`/`91061`); gate cross-app tracking behind ATT (`NSUserTrackingUsageDescription`).
- **Money & Account Parity**: Use StoreKit 2 JWS + App Store Server API v2 and Google Play Billing 8 (`purchases.productsv2`/`subscriptionsv2` + RTDN + `<= 3`-day ack); provide user-triggered `AppStore.sync()` Restore Purchases (never auto-call at launch); disclose loot box odds pre-purchase and EU CPC prices; pair third-party login with Sign in with Apple (§4.8) and provide both in-app (§5.1.1(v)) and HTTPS web account deletion.
- **TBDR Budgets, Secrets & Startup**: Budget `65%` sustained frames (`10.83 ms` @ 60 fps / `21.67 ms` @ 30 fps) over `15–30 min` thermal soaks; prefer ASTC `4x4`/`6x6`/`8x8`, memoryless transient targets, and `half`/`mediump` shaders with zero opaque `discard`; never commit keystores, `.p8` keys, or passwords; stagger SDK/ad init after first interactive frame and consent (`< 0.47%` ANR / `< 1.09%` crash).
- **Deterministic Preflight**: Validate builds and manifests via `python scripts/mobile_release_pipeline.py` (`doctor`, `audit-mobile-project`, `audit-android-bundle`, `audit-ios-privacy`, `audit-mobile-storefront`, `audit-mobile-soak`).
