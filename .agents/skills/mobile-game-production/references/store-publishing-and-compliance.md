# App Store & Google Play Publishing, 2026 Compliance & CI Reference

## Apple iOS / App Store Connect (2025–2026 Rules)
- **Toolchain Floor:** Starting **April 28, 2026**, all new apps and updates require **Xcode 26+ / iOS 26 SDK+** (backward deployment targets remain allowed).
- **`PrivacyInfo.xcprivacy` (`ITMS-91053` / `ITMS-91061`):** Bundle app and all third-party SDK Required Reason API manifests (`FileTimestamp`, `SystemBootTime`, `DiskSpace`, `ActiveKeyboards`, `UserDefaults`) with exact Apple reason codes. Audit via `python scripts/mobile_release_pipeline.py audit-ios-privacy <dir>`.
- **StoreKit 2 & Restore Purchases:** Use **StoreKit 2** + cryptographic JWS verification with **App Store Server API** & **Server Notifications V2** (legacy `/verifyReceipt` is deprecated). Provide a visible Restore Purchases button calling `AppStore.sync()`—**never** auto-call `AppStore.sync()` at launch (triggers Apple Account login prompts and rejection).
- **Guideline 3.1.1 / 3.1.3 & Loot Boxes:** Disclose exact randomized item probabilities **prior to purchase**. External checkout links/processors in **US**, **EU (DMA, 5% Core Technology Commission)**, **Japan (MSCA, iOS 26.2+)**, or **South Korea** must be strictly geo-gated with required entitlements—verify current regional fee schedules with `policy_analyst` and legal counsel.
- **Identity, Deletion, ATT & Age Rating:**
  - **Guideline 4.8:** Any third-party social login (Google, Discord, Facebook, Play Games, Epic) requires **Sign in with Apple** with equivalent prominence.
  - **Guideline 5.1.1(v):** Permanent account and data deletion must be initiable **in-app** (soft deactivation fails).
  - **ATT & AdAttributionKit:** Present ATT (`NSUserTrackingUsageDescription`) before tracking; prefer **AdAttributionKit** over legacy SKAdNetwork.
  - **Age Ratings & `DeclaredAgeRange`:** Answer expanded App Store Connect questionnaires (`4+`, `9+`, `13+`, `16+`, `18+`) and use `com.apple.developer.declared-age-range` where age-gated features require Family Sharing signals.
- **Size & Delivery:** **4 GB** thinned bundle cap (iOS 18+ deployment target); use **Background Assets** for dynamic content (Apple is deprecating On-Demand Resources starting in iOS 27). Note: default 200 MB cellular prompt behavior in iOS 26 should be verified on device.

## Google Play / Android (2025–2026 Rules)
- **Target API & 16 KB ELF:** Target **Android 16 (API 36)** (required **August 31, 2026**; extension to Nov 1, 2026). Every native `.so` must support **16 KB page alignment** (`0x4000` `PT_LOAD` and uncompressed ZIP data offset; enforced May 1, 2026 for all updates). Verify via `python scripts/mobile_release_pipeline.py audit-android-bundle <app.aab>`.
- **Play Billing 8 & 3-Day Ack:** Minimum **Billing Library 8.0.0+** (`Aug 31, 2026`; removes legacy `queryPurchaseHistory`/`querySkuDetailsAsync`). Verify backend via **`purchases.productsv2`** / **`purchases.subscriptionsv2`** + RTDN Pub/Sub, acknowledge/consume within **3 days** (else auto-refunded), and reconcile via `queryPurchasesAsync()` on startup.
- **Play Integrity & Play Asset Delivery (PAD):** Replace legacy SafetyNet (shut down Jan 2025) with **Play Integrity Standard** requests. Enforce PAD caps: **200 MB** base AAB, **500 MB** per install-time pack (`4 GB` total), **1.5 GB** per fast-follow/on-demand pack (`30 GB` total).
- **Android Vitals Bad-Behavior Thresholds (28-day rolling):** Crash rate `< 1.09%` overall (`< 8.0%` per-device), ANR rate `< 0.47%` overall (`< 8.0%` per-device), excessive partial wake locks `< 5%` sessions (`>= 2h/24h`), foreground LMK `<= 1.0%`.
- **Consent, Families, Closed Testing & Edge-to-Edge:** Initialize **Google UMP SDK** (IAB TCF) before ads; use **Families-certified SDKs** + **Play Age Signals API** for child/mixed audiences; declare Data Safety + **both** in-app and HTTPS external web account deletion; personal accounts need **>= 12 real testers opted in for >= 14 days**; Android 16 removes edge-to-edge opt-outs (`windowOptOutEdgeToEdgeEnforcement` deprecated).

## Storefront Metadata Limits & Fastlane Lanes
- **App Store:** Name `<= 30`, Subtitle `<= 30`, Keywords `<= 100`, 6.9"/6.5"/iPad screenshots, App Preview (15–30s).
- **Google Play:** Title `<= 30`, Short description `<= 80`, Full description `<= 4000`, `512x512` icon, `1024x500` feature graphic.
- **Fastlane:** Use `match` (readonly CI certs/profiles), `gym` (Xcode archive/IPA), `pilot` (TestFlight internal/external), and `supply` (`track: "internal"` -> `"alpha"` -> `"production"` with staged `rollout`).

## Mobile CI Workflow Pattern (GitHub Actions)
Keep CI secrets (`ANDROID_KEYSTORE_BASE64`, `APP_STORE_CONNECT_API_KEY_JSON`, `MATCH_PASSWORD`) in encrypted environment secrets, pin third-party actions to 40-char SHAs, cancel superseded branch runs, and gate macOS jobs behind `vars.CI_MACOS_RUNNER` or release tags:

```yaml
concurrency:
  group: mobile-release-${{ github.ref }}
  cancel-in-progress: true

jobs:
  android-validate:
    runs-on: ${{ fromJSON(vars.CI_LINUX_RUNNER || '"ubuntu-latest"') }}
    steps:
      - uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683 # v4.2.2
      - run: python scripts/mobile_release_pipeline.py audit-mobile-storefront game/compliance/mobile_storefront.json
      - run: python scripts/mobile_release_pipeline.py audit-android-bundle build/android/app-release.aab
      - uses: actions/upload-artifact@ea165f8d65b6e75b54b03dc85df30e025f889791 # v4.6.2
        with:
          name: android-aab-report
          path: build/android/*.aab
          retention-days: 3
```
