# Unity 6 (6000.0–6000.3 LTS) Mobile Production Reference

Companion deep-dive playbooks already indexed in `gamedev-toolkit-router`: `scenario-unity-mobile` (concrete C# `AgentKit`/`Runtime` scripts & M1–M13 checklist) and `unity-build-size` (`build_report.py`, `check_unity_build_size.py`, Android/iOS size levers).

## URP Mobile & Render Graph (TBDR)
- **Render Graph & Native RenderPass:** Unity 6 (`6000.0`–`6000.3 LTS`) defaults to URP Render Graph, merging adjacent passes into Native RenderPasses so depth and intermediate color attachments stay in on-chip tile memory via `StoreAction.DontCare` and `RenderTargetMemoryless`.
- **Unity 6.3 (`6000.3`) Regression Trap:** Compatibility Mode is hidden behind `URP_COMPATIBILITY_MODE`; unrefactored legacy `ScriptableRenderPass` extensions add main-thread CPU overhead and cause TBDR RAM round-trips (`CopyColor`/`CopyDepth` mid-frame resolves). Inspect live mobile builds using **Remote Render Graph Viewer** (6000.3+).
- **Mandatory URP Mobile Settings:** Disable **Depth Priming** (unsupported on TBDR Android/iOS), enable **Native RenderPass**, turn off Depth/Opaque textures unless explicitly sampled, keep **HDR off** (or 32-bit R11G11B10 only if bloom requires it), disable soft shadows on Low tier, and exclude PC Quality levels from mobile builds (`QualitySettings.renderPipeline` changes take effect after the current frame—do not read `GraphicsSettings.currentRenderPipeline` in the same frame).

## Runtime, 16 KB Alignment & Startup
- **IL2CPP ARM64 + `link.xml`:** Mandatory on iOS and 64-bit Android; set Managed Stripping Level (`Minimal` -> `High`) and preserve reflection/JSON/store callbacks in `Assets/link.xml`.
- **`GameActivity` & ANR Budget:** Default entry point in Unity 6 (`libgame.so`, customizable via `UGAInput.cpp` / `IPostGenerateGradleAndroidProject` / `AndroidProjectFilesModifier` for custom modules). Keep `OnApplicationPause` light (checkpoint async before pause), stagger ad/analytics SDK initialization until after the first interactive frame + consent, call `CallReportFullyDrawn` from loader scenes, and report prior-exit state (`ApplicationExitInfo`) to diagnose LMK/ANR crashes.
- **16 KB Page Alignment:** Engine libraries (`libunity.so`, `libil2cpp.so`) comply from Unity `6000.0.38+` and `6000.3 LTS`, **but third-party `.so` plugins remain the #1 Play rejection trap**. Always run `python scripts/mobile_release_pipeline.py audit-android-bundle <build.aab>`.

## Assets, Addressables & Thermals
- **Textures (`AssetPostprocessor`):** Use **ASTC** (`4x4` UI/faces, `6x6` default, `8x8` large maps; Crunch does nothing on ASTC). Explicitly override HDR maps with `ASTC HDR` so Unity does not silently fall back to `ETC2_RGBA8`. Keep glTFast images extracted outside `.glb` so `TextureImporter` compresses them.
- **Audio Buckets:** Mono `<= 22050 Hz` WAV sources; `ADPCM` + `DecompressOnLoad` or `CompressedInMemory` `< 200 KB`; `Streaming` (Vorbis) only `> 350–400 KB`.
- **Play Asset Delivery (PAD):** Pair `com.unity.addressables` with `com.google.play.assetdelivery` (`install-time`, `fast-follow`, `on-demand`) whenever the base `.aab` approaches `150–200 MB`. Delete stale `Assets/StreamingAssets/aa` directories before release builds.
- **Thermals:** Integrate `UnityEngine.AdaptivePerformance` + Android ADPF provider; test policy using synthetic thermal events (`lodBias` first, render scale **only** when GPU-bound—resolution cuts do not fix CPU-bound frames).

## Input, Safe Area & Monetization
- **Input & Safe Area:** Use `UnityEngine.InputSystem.EnhancedTouch` (not `Touchscreen.current` polling). Because on-screen sticks register a virtual `Gamepad`, filter out `OnScreen` usages before auto-hiding touch controls when a physical controller connects. Render full-bleed outside the safe area while confining HUD panels inside a normalized `Screen.safeArea` `SafeAreaFitter` (UI Toolkit top offset = `Screen.height - Screen.safeArea.yMax`).
- **IAP 5.x & Ads:** Pin **Unity IAP 5.x** (superseding 4.x) for StoreKit 2 JWS (`jwsRepresentation`) and Google Play Billing 8 (`ConfirmPurchase`, `OnPurchasesFetched` pending-order retry without double-granting, never revoke on empty fetch). Replace legacy `com.unity.ads` (deprecated Jan 2026) with LevelPlay 9.x + UMP (`LevelPlayPrivacySettings`); grant rewards in `OnAdRewarded` regardless of callback ordering.

## Headless Build, Xcode Post-Process & CI
- Use `UnityEditor.iOS.Xcode.PBXProject` in `[PostProcessBuild]` to merge `PrivacyInfo.xcprivacy` union reasons (avoid dropping Unity's `0A2A.1` category), add `StoreKit.framework`, `AuthenticationServices.framework`, and optional `increased-memory-limit` entitlement.
- Supply keystore paths/passwords via CI env vars read inside your C# `BuildPlayer` script (`PlayerSettings.Android.keystorePass = Environment.GetEnvironmentVariable(...)`), set `EditorUserBuildSettings.buildAppBundle = true`, ship release symbols in `BUNDLE-METADATA`, and automate CI via `game-ci/unity-builder` + Fastlane.
