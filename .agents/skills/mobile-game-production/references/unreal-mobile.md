# Unreal Engine 5 (5.5–5.8) Mobile Production Reference

## Renderers, Features & DeviceProfiles
- **Mobile Forward (`r.Mobile.ShadingPath=0`) vs. Mobile Deferred (`r.Mobile.ShadingPath=1`):**
  - Use **Mobile Forward** for tight RAM/bandwidth budgets and predominantly baked lighting (`LightmapGI`), keeping material shader permutations minimal.
  - Use **Mobile Deferred** on Vulkan/Metal TBDR GPUs when projects rely on multiple dynamic lights, decals, or cleaner material compilation via on-chip tile GBuffer subpasses.
- **Nanite & Lumen Warning:** Nanite and Lumen remain unsuitable for low/mid-tier mobile hardware (`2–4 GB` RAM, budget Mali/Adreno GPUs). Author clean static LOD chains, hierarchical LODs (HLODs), and baked/mobile skylights instead.
- **`Config/DeviceProfiles.ini`:** Map SoC/GPU regexes (`Adreno.*`, `Mali.*`, `Apple A1[2-9]`, `iPhone1[4-8]`) to `r.MobileContentScaleFactor`, `r.MobileMSAA`, `sg.*` scalability tiers, and `r.Mobile.ShadingPath`.

## PSO Precaching & Shader Stutter Mitigation
- Synchronous shader compilation causes multi-hundred-ms hitches on mobile Vulkan/Metal. Enable async PSO precaching in `Config/Android/AndroidEngine.ini` and `Config/IOS/IOSEngine.ini`:

```ini
[/Script/Engine.RendererSettings]
r.Vulkan.AllowPSOPrecaching=1
r.Vulkan.UseChunkedPSOCache=1
```

- Pair async precaching with a **bundled PSO cache** (`.rec.upipelinecache` captured via `-logPSO` soak runs across every level/VFX variant and Unreal Insights validation). Note the trade-off: aggressive startup precaching extends initial boot time on low-end phones, so run pre-warm behind an interactive or animated loading screen.

## Android SDK/NDK, 16 KB ELF & Packaging Size
- **NDK & 16 KB Compliance:** Target **Android API 36+**, enable **ARM64 only** (`bBuildForArm64=True`, `bBuildForArmV7=False`), and build with **NDK `r28+`** (or `r27c` with `-Wl,-z,max-page-size=16384 -Wl,-z,common-page-size=16384`). UE 5.7/5.8 align engine binaries and `libplaycore_static.a` cleanly; verify every `.so` inside the final `.aab` with `python scripts/mobile_release_pipeline.py audit-android-bundle <Game.aab>`.
- **Size Reduction & Content Delivery:** Uncheck unused Engine plugins (`ChaosVehicles`, desktop telemetry, film/VFX plugins) and cook **single-flavor `ASTC`** (`-cookflavor=ASTC`) with `bEnableAdvancedBinaryCompression` so base modules stay under the **200 MB** Google Play cellular/AAB base threshold.
- **GooglePAD & ChunkDownloader:** Replace legacy `.obb` packaging by unchecking *Package Data inside APK* and enabling **Google Play Asset Delivery (`GooglePAD`)** (`install-time` <= 500 MB, `fast-follow`/`on-demand` <= 1.5 GB/pack) for Android, and **`ChunkDownloader`** (`FPlatformChunkInstall` + CDN `.pak`/`.ucas`/`.utoc`) for cross-platform iOS/Android asset streaming.

## Input, Safe Areas & Headless UAT Packaging
- Wire core controls in C++ Enhanced Input (`SetupPlayerInputComponent` + `"EnhancedInput"` in `*.Build.cs`) paired with `UTouchInterface` / `CommonUI` safe-area margin panels (`FMargin` queried from `FSlateApplication::Get().GetSafeZoneSize`).
- Keep signing keystores (`KeyStorePassword` / `KeyPassword`) and Apple certificates strictly out of `DefaultEngine.ini`—inject via CI flags/env vars or Xcode `exportOptions.plist` only.
- **Headless Packaging (`RunUAT.bat` on Windows / `RunUAT.sh` on macOS):**

```bash
RunUAT BuildCookRun -project="MyGame.uproject" -noP4 -platform=Android \
  -clientconfig=Shipping -cookflavor=ASTC -build -cook -stage -package -archive \
  -archivedirectory="Builds/Android" -utf8output
```

- Swap `-platform=IOS` on macOS (Xcode 26 / iOS 26 SDK+, `PrivacyInfo.xcprivacy` bundled via `AdditionalNonUFSFiles` / staging plist hooks). Verify exact UE 5.8.x mobile hotfix delta notes against Epic release notes before shipping.
