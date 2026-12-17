# Godot 4.4–4.7+ Mobile Production Reference

## Renderers & Shader Hitches
- **`Forward Mobile` (`rendering_method.mobile="mobile"`)**: Uses `RenderingDevice` (Vulkan on Android; **native Metal + MetalFX** on iOS since Godot 4.4, with Godot 4.5.2 tightening default Metal iOS exports to A12+). Ships **ubershaders + background pipeline compilation** (4.4+) and dynamic UBO reductions.
  - **Critical caveat:** Godot's Mobile renderer **lacks auto-instancing** (`2,500` identical mesh nodes = `2,500` draw calls). Batch repeated props via **`MultiMeshInstance3D`** (`MultiMesh.buffer`) and shared materials.
  - **Shader Baker:** Enable Shader Baker in export options where supported to ship pre-compiled pipelines and avoid first-area compilation spikes.
- **`Compatibility` (`gl_compatibility`, GLES3 / ANGLE-Metal on Apple)**: Widest reach for budget Arm Mali / Qualcomm Adreno GPUs whose Vulkan drivers crash or stall under `Forward Mobile`. Because `fallback_to_opengl3` is true by default and changes lighting/color look, capture and QA both renderers explicitly if fallback is enabled.
- **Low-Tier Presets:** Set `rendering/scaling_3d/scale` to `0.67–0.8`, `Engine.max_fps = 30`, and `physics/common/physics_ticks_per_second = 30` with **Physics Interpolation** enabled (`2D` 4.3+ / `3D` 4.4+) to halve CPU physics load smoothly.

## Textures & Audio Import
- **VRAM Compression (`project.godot`)**: Hand-authored `project.godot` files leave ASTC off; explicitly set `rendering/textures/vram_compression/import_etc2_astc=true` (ASTC on modern Android/iOS, ETC2 fallback on GLES3). Keep max mobile texture edges `<= 1024–2048 px`.
- **Audio:** Import mono `22050 Hz` WAV SFX with `IMA ADPCM` compression under `200 KB`; stream BGM (`OGG Vorbis`) over `~400 KB`. Pause/duck audio cleanly on `NOTIFICATION_APPLICATION_PAUSED` / `NOTIFICATION_APPLICATION_FOCUS_OUT`.

## Safe Areas & Multi-Touch Input
- **Safe Area Inset Mapping:** `DisplayServer.get_display_safe_area()` returns a `Rect2i` in **physical screen pixels**. Under `canvas_items` stretch mode, convert physical coordinates via viewport transform / `get_window().size` scaling before applying margin offsets to HUD `Control` containers (required for Android 15/16 edge-to-edge and iOS Dynamic Island/Home Indicator).
- **Multi-Touch Rule:** Set `input_devices/pointing/emulate_mouse_from_touch=false` for multi-touch games so touch events do not synthesize duplicate mouse clicks, break pinch/two-thumb gestures, or leave sticky hover states. Track active fingers strictly by `event.index` across `InputEventScreenTouch` and `InputEventScreenDrag`.

## Android Export, 16 KB ELF & Plugins v2
- **Presets (`export_presets.cfg`):** Set `gradle_build/use_gradle_build=true`, `gradle_build/export_format=1` (`.aab` for Google Play), and `architectures/arm64-v8a=true` (drop 32-bit `armeabi-v7a` unless targeting legacy sub-2016 devices).
- **16 KB Page Alignment:** Godot 4.5/4.6+ integrates NDK `r28b` and 16 KB ELF alignment (PR `#106358`). Pre-4.5 templates fail Google Play's 16 KB gate unless rebuilt with NDK `r27+` (`-Wl,-z,max-page-size=16384`). Verify exported `.aab` with `python scripts/mobile_release_pipeline.py audit-android-bundle <game.aab>`.
- **Plugins v2:** Place Android billing, Play Integrity, and UMP consent plugins in `res://android/plugins/` as `.aar` + `.gdap` (Godot Android Plugin v2). Note: `--install-android-build-template` must be combined with an export command; with `--quit` alone it writes nothing.
- **Credentials & Export CLI:** Never commit keystore passwords to `export_presets.cfg` (keep `.godot/export_credentials.cfg` gitignored). Export in CI via environment variables:

```bash
export GODOT_ANDROID_KEYSTORE_RELEASE_PATH="/run/secrets/release.keystore"
export GODOT_ANDROID_KEYSTORE_RELEASE_USER="release"
export GODOT_ANDROID_KEYSTORE_RELEASE_PASSWORD="$KEYSTORE_PASSWORD"
godot --headless --path game --export-release "Android" build/android/game.aab
```

## iOS Export & Xcode Archive
- Godot exports an Xcode `.xcodeproj` with `.xcframework` plugins (`.gdip`), Metal/MoltenVK libraries, and provisioning metadata (`application/app_store_team_id`). On CI builders without signing teams, export with `application/export_project_only=true`, inject merged `PrivacyInfo.xcprivacy` + `NSUserTrackingUsageDescription`, then run `xcodebuild archive` and `xcodebuild -exportArchive` (requires Xcode 26 / iOS 26 SDK+ since April 28, 2026).
- **Unresolved 4.7 Mobile Deltas:** Verify exact Godot 4.7.x Android template NDK revision and Shader Baker iOS Metal behavior directly on target hardware before M4 lock.
