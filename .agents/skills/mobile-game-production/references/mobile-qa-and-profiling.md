# Mobile TBDR Hardware Budgets, QA & Profiling Oracles

## TBDR GPU Rules & Numeric Ceilings
Mobile GPUs (Apple A/M-series, Qualcomm Adreno, Arm Mali) execute **Tile-Based Deferred Rendering (TBDR)** where off-chip DRAM round-trips dominate heat and battery drain (`<= 2.5–4.0 W`, `~10–18%/hr` drain):
- **Tile Memory & Memoryless Targets:** Keep depth/stencil and transient color buffers on-chip (`MTLStorageMode.memoryless` in Metal; `VK_IMAGE_USAGE_TRANSIENT_ATTACHMENT_BIT` + `LOAD_OP_DONT_CARE`/`STORE_OP_DONT_CARE` in Vulkan). Mid-frame pass splits flush tiles to LPDDR RAM.
- **On-Chip 4x MSAA:** Resolves nearly free inside tile SRAM (`MTLStoreAction.multisampleResolve` / Vulkan `pResolveAttachments`) **only** when the multisample target stays memoryless.
- **Overdraw & Micro-Triangles:** Alpha-tested `discard` and heavy transparency defeat Early-Z / Hidden Surface Removal / Mali FPK / Adreno LRZ. Cap transparency overdraw `<= 2x–3x` and avoid triangles `< 16 px`.
- **ASTC & FP16:** Budget `4x4` (`8.0 bpp`, UI/hero/normals), `6x6` (`3.56 bpp`, albedo/ORM default), `8x8` (`2.0 bpp`, distant/lightmaps). Use `half`/`mediump` (`2x` ALU throughput on Mali/Adreno/Apple); reserve `highp` (`float`) for world positions, large-atlas UVs, depth, and timers.

| Tier | Sustained Budget (`65%`) | Draw Calls / Frame | Visible Triangles | Safe Working RAM (Jetsam Ceiling) |
|---|---|---:|---:|---:|
| Low / Mid (`30 fps`) | `21.67 ms` (`33.33 ms` raw) | `<= 100–250` | `100k–300k` | `<= 1.0–1.5 GB` (`~1.8–2.1 GB` on 4 GB iOS) |
| High / Flagship (`60 fps`) | `10.83 ms` (`16.67 ms` raw) | `<= 300–600` | `500k–1.5M` | `<= 2.5 GB` (`~3.0–5.5 GB` on 6–8 GB iOS) |

*Note: Exact draw-call and triangle ceilings are workload-dependent (`Contested` across shader complexity and SoCs)—verify on the min-spec device over a 15–30 min plateau.*

## Sustained Thermal Soak & Memory Telemetry
- **Soak Protocol:** Warm the lowest target phone **15–30 minutes** in the heaviest gameplay/VFX loop (peak clocks drop `30–50%` near `40–43°C` skin temp). Gate on minutes `15–30` with `python scripts/mobile_release_pipeline.py audit-mobile-soak <trace.csv|json> --target-fps <30|60> --min-minutes 15`.
- **Runtime Hooks:**
  - **iOS:** Query `ProcessInfo.processInfo.thermalState` (`.nominal`/`.fair`/`.serious`/`.critical`), `os_proc_available_memory()`, and `MetricKit` (`MXDiagnosticPayload`); request `com.apple.developer.kernel.increased-memory-limit` if large scenes approach Jetsam limits.
  - **Android:** Query `PowerManager.getCurrentThermalStatus()` / `getThermalHeadroom(forecastSeconds)` (`>= 1.0` predicts severe throttling) and `ActivityManager.setProcessStateSummary` (`128 B` LMK breadcrumb).

## Deterministic CLI & GPU Profiler Oracles
- **Android CLI:**
  - `adb shell dumpsys gfxinfo <package> framestats` (p95/p99 frame times), `dumpsys meminfo <package>`, `dumpsys thermalservice`, and **Perfetto** system traces.
  - `bundletool build-apks` + `bundletool get-size total` (true Play download/install size—never trust editor totals).
  - `apkanalyzer`, `apksigner verify --verbose`, `llvm-readelf -l <lib.so>` (`p_align 0x4000` check).
- **Apple CLI (macOS):** `xcodebuild`, `xcrun simctl` (no Vulkan/Metal parity for final GPU perf), `xcrun devicectl` (replaces legacy `ios-deploy`), and `xcrun xctrace` (headless Instruments Metal/Memory/Thermal recording).
- **GPU Profilers:** **Xcode Metal Frame Capture & System Trace** (iOS), **Arm Performance Studio** (Streamline + `malioc` offline shader register/cycle analyzer), **Qualcomm Snapdragon Profiler**, **Android GPU Inspector (AGI)**, **RenderDoc**.
- **Automated Device Farms:** **Maestro** (YAML cross-platform E2E UI flows), **Firebase Test Lab** (physical device matrix + Game Loops), **AltTester** (Unity/Unreal scene-tree E2E—strictly guard Lite `GPL-3.0` behind `#if ALT_TESTER && DEVELOPMENT_BUILD` and verify Release stripping).

## Mobile Interrupt, Accessibility & Rejection QA Checklist
1. **OS Lifecycle & Interrupts:** Incoming phone call, screen lock/unlock, Control Center / notification shade pull-down, Bluetooth headphone connect/disconnect (`AVAudioSession` / `AudioFocus` mute switch respected), airplane mode toggle mid-network request, and OS background -> LMK cold resume.
2. **Edge-to-Edge, Gesture & Assistive Tech:** Dynamic Island / notch / rounded corner HUD clearance across portrait, landscape-left, landscape-right, and foldables (`sw >= 600dp`); no conflict with iOS Home Indicator swipe or Android predictive back; test iOS **VoiceOver / Dynamic Type / Reduce Motion** and Android **TalkBack / Font Scale / Switch Access**.
3. **Money & Account Flows (Sandbox Hardware):** Purchase, cancel mid-sheet, airplane-mode interrupt before `acknowledgePurchase`/`ConfirmPurchase`, relaunch recovery, explicit **Restore Purchases** button (`AppStore.sync()` only on tap), pre-purchase loot-box odds visibility, Sign in with Apple parity, and full in-app + HTTPS web account deletion.
